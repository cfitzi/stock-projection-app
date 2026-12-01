"""The projection's use cases: context, worklist, one item, explore, search."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from itertools import islice
from typing import Literal

from app.core.clock import Clock, today
from app.core.concurrency import gather
from app.core.identity import Caller
from app.features.projection import export, rules, views
from app.features.projection.engine import (
    Cell,
    ItemInputs,
    Projected,
    RunOptions,
    SupplyLine,
    classify_orders,
    monthly_alerts,
    project,
    stock_by_group,
    weekly_alerts,
)
from app.features.projection.errors import ItemNotFoundError, NoForecastError
from app.features.projection.loader import Base, ItemInfo, Loader, Series, item_infos
from app.features.projection.model import ForecastVersion, Gran, ItemKey
from app.features.projection.periods import covering_end, period_list, weeks_ahead
from app.features.projection.scenario import edit_lines, scenario_lines, scenario_options
from app.features.projection.schemas import (
    Access,
    Assumptions,
    ExploreQuery,
    ExploreView,
    ExportQuery,
    ItemQuery,
    ItemRef,
    ItemView,
    Overview,
    ProjectionContext,
    ProjectionQuery,
    Scenario,
    Scope,
    SearchQuery,
)
from app.features.projection.source import DataSource
from app.features.projection.views import Row

SourceKind = Literal["demo", "databricks"]
Alerts = Callable[[list[Cell]], list[int]]
"""Works out the alert of each period of an item's projection."""


@dataclass(frozen=True, slots=True)
class Frame:
    """Everything one request projects from: the data, the horizon, the options.

    ``memo`` is shared by every request that asks the same question of the
    same data, so a projection is worked out once until the data is re-read.
    """

    opts: RunOptions
    statuses: tuple[str, ...]
    base: Base
    series: Series
    infos: dict[ItemKey, ItemInfo]
    memo: dict[ItemKey, Projected]

    def inputs(self, key: ItemKey, lines: Sequence[SupplyLine]) -> ItemInputs:
        """Return what the engine reads for one item, with the given order lines."""
        return ItemInputs(
            unrestricted=stock_by_group(self.base.stock.get(key, ())).get(rules.UNRESTRICTED, 0.0),
            lines=lines,
            prs=self.base.prs.get(key, ()),
            forecast=self.series.forecast.get(key, {}),
            policy=self.series.policy.get(key, {}),
        )

    def lines(self, key: ItemKey) -> list[SupplyLine]:
        """Return the item's orders as live data counts them."""
        return classify_orders(
            self.base.orders.get(key, ()),
            self.base.stock.get(key, ()),
            self.statuses,
            self.opts.today,
        )

    def projected(
        self,
        key: ItemKey,
        alerts: Alerts = weekly_alerts,
        lines: Sequence[SupplyLine] | None = None,
    ) -> Projected:
        """Project one item on live data, or return the projection worked out before.

        Args:
            key: The item.
            alerts: How the alerts of its periods are worked out.
            lines: The item's live order lines, when the caller already has them.
        """
        found = self.memo.get(key)
        if found is None:
            cells = project(
                self.inputs(key, self.lines(key) if lines is None else lines), self.opts
            )
            found = Projected(cells, alerts(cells))
            self.memo[key] = found
        return found

    def scoped(self, scope: Scope) -> list[ItemInfo]:
        """Return the items that pass every filter of the scope."""
        filters = {dim: set(values) for dim, values in scope.filters.items() if values}
        return [
            info
            for info in self.infos.values()
            if all(info.attr(dim) in values for dim, values in filters.items())
        ]

    def rows(self, scope: Scope, alerts: Alerts = weekly_alerts) -> list[Row]:
        """Return every item in the scope with its projection on live data."""
        return [(info, self.projected(info.key, alerts)) for info in self.scoped(scope)]


def _series_weeks(weeks: int) -> int:
    """Return how far ahead forecast and policy are read for a horizon of ``weeks``."""
    return rules.SERIES_WEEKS if weeks <= rules.SERIES_WEEKS else rules.MAX_WEEKS


class ProjectionService:
    """Answers the projection API from a data source."""

    def __init__(self, source: DataSource, clock: Clock, kind: SourceKind) -> None:
        self._loader = Loader(source, clock)
        self._clock = clock
        self._kind = kind

    # ------------------------------------------------------------- context

    def context(self, caller: Caller) -> ProjectionContext:
        """Return what the app shell needs before the first projection."""
        access, dims, versions, refreshed = gather(
            lambda: self._loader.entitlements(caller),
            lambda: self._loader.dims(caller),
            lambda: self._loader.versions(caller),
            lambda: self._loader.refresh_times(caller),
        )
        return ProjectionContext(
            data_source=self._kind,
            today=today(self._clock),
            rules=views.rule_set(),
            access=Access(
                email=caller.email,
                countries=len(access.countries),
                source=access.source,
                querying_as=self._querying_as(caller),
            ),
            alerts=views.alerts(),
            status_groups=views.status_groups(),
            versions=[views.version_option(v) for v in versions],
            dimensions=views.dimension_options(dims, access.countries),
            dimension_labels=views.dimension_labels(),
            standard=views.standard_view(),
            freshness=views.freshness(refreshed, self._clock.now()),
        )

    def _querying_as(self, caller: Caller) -> Literal["user", "service principal", "demo"]:
        if self._kind == "demo":
            return "demo"
        return "user" if caller.signed_in else "service principal"

    def reload(self, caller: Caller) -> datetime:
        """Drop the caller's cached data, so their next request re-reads gold.

        Returns:
            When the data was dropped.
        """
        self._loader.clear(caller)
        return self._clock.now()

    # --------------------------------------------------------------- frames

    def _version(self, caller: Caller, assumptions: Assumptions) -> ForecastVersion:
        versions = self._loader.versions(caller)
        if not versions:
            raise NoForecastError
        wanted = (assumptions.forecast_version, assumptions.forecast_strategy)
        return next((v for v in versions if (v.version, v.strategy) == wanted), versions[0])

    def _frame(
        self, caller: Caller, query: ProjectionQuery, gran: Gran = "Week", end: date | None = None
    ) -> Frame:
        day = today(self._clock)
        assumptions = query.assumptions
        last = end or weeks_ahead(day, query.scope.weeks)
        version = self._version(caller, assumptions)
        # Forecast and policy are read for the longest offered horizon, so a
        # change of horizon projects again without reading gold again.
        reach = covering_end(day, _series_weeks(query.scope.weeks), gran)
        base, series, dims = gather(
            lambda: self._loader.base(caller, assumptions.uom),
            lambda: self._loader.series(caller, assumptions.uom, version, reach, gran),
            lambda: self._loader.dims(caller),
        )
        opts = RunOptions(
            gran=gran,
            today=day,
            end=last,
            include_pr=assumptions.include_purchase_reqs,
            demand_from_forecast=assumptions.demand_basis == "forecast",
        )
        statuses = tuple(
            rules.DEFAULT_GROUPS if assumptions.statuses is None else assumptions.statuses
        )
        data = (assumptions.uom, version, gran, base.read_at, series.read_at)
        # The business date belongs in the question: the projection counts
        # demand from today and drops orders by how overdue they are today,
        # while the data and the horizon end can stay the same across midnight.
        question = (day, last, opts.include_pr, opts.demand_from_forecast, statuses)
        return Frame(
            opts=opts,
            statuses=statuses,
            base=base,
            series=series,
            infos=self._loader.remember(
                caller, ("infos", *data, last), lambda: item_infos(base, series, dims, last)
            ),
            memo=self._loader.remember(
                caller, ("projections", *data, *question), dict[ItemKey, Projected]
            ),
        )

    # ------------------------------------------------------------ use cases

    def overview(self, caller: Caller, query: ProjectionQuery) -> Overview:
        """Return the worklist: what needs attention in the scope, most urgent first."""
        frame = self._frame(caller, query)
        return views.overview(frame, frame.rows(query.scope))

    def _what_if(
        self, frame: Frame, key: ItemKey, live: list[SupplyLine], scenario: Scenario
    ) -> views.Lines:
        if scenario.statuses is None:
            lines = edit_lines(live, frame.opts.today, scenario)
        else:
            lines = scenario_lines(
                frame.base.orders.get(key, ()),
                frame.base.stock.get(key, ()),
                frame.statuses,
                frame.opts.today,
                scenario,
            )
        cells = project(frame.inputs(key, lines), scenario_options(frame.opts, scenario))
        return lines, Projected(cells, weekly_alerts(cells))

    def item(self, caller: Caller, query: ItemQuery) -> ItemView:
        """Return one item: live projection, what-if when asked for, and its orders."""
        frame = self._frame(caller, query)
        key = (query.country_id, query.material_id)
        info = frame.infos.get(key)
        if info is None:
            raise ItemNotFoundError
        live_lines = frame.lines(key)
        live = (live_lines, frame.projected(key, lines=live_lines))
        what_if = None
        if query.scenario is not None:
            what_if = self._what_if(frame, key, live_lines, query.scenario)
        return views.item_view(frame, info, live, what_if)

    def explore(self, caller: Caller, query: ExploreQuery) -> ExploreView:
        """Return every item in scope as a table, by week or by month."""
        if query.period == "week":
            frame = self._frame(caller, query)
            rows = frame.rows(query.scope)
            return views.explore(query, [c.period for c in rows[0][1].cells] if rows else [], rows)
        return self._explore_months(caller, query)

    def _explore_months(self, caller: Caller, query: ExploreQuery) -> ExploreView:
        """Project by month; alerts are still worked out week by week."""
        day = today(self._clock)
        weeks = query.scope.weeks
        weekly = self._frame(caller, query, "Week", covering_end(day, weeks, "Week"))
        monthly = self._frame(caller, query, "Month", covering_end(day, weeks, "Month"))
        rows = []
        for info in weekly.scoped(query.scope):

            def month_alerts(cells: list[Cell], key: ItemKey = info.key) -> list[int]:
                week = weekly.projected(key)
                worst = monthly_alerts([cell.period for cell in week.cells], week.alerts, day)
                return [worst.get(cell.period, rules.ALERT_NONE) for cell in cells]

            rows.append((info, monthly.projected(info.key, month_alerts)))
        return views.explore(query, period_list(day, monthly.opts.end, "Month"), rows)

    def search(self, caller: Caller, query: SearchQuery) -> list[ItemRef]:
        """Find items by country name, material description or material number."""
        needle = query.text.strip().lower()
        frame = self._frame(caller, query)
        hits = (views.item_ref(info) for info in frame.infos.values() if needle in info.search_text)
        return list(islice(hits, rules.SEARCH_LIMIT))

    def export(self, caller: Caller, query: ExportQuery) -> bytes:
        """Return an Excel workbook of the scope, or of one item with its what-if."""
        if query.country_id is not None and query.material_id is not None:
            item = self.item(
                caller,
                ItemQuery(
                    scope=query.scope,
                    assumptions=query.assumptions,
                    country_id=query.country_id,
                    material_id=query.material_id,
                    scenario=query.scenario,
                ),
            )
            blocks: list[export.Block] = [(item.header, export.LIVE, item.baseline)]
            if item.what_if is not None:
                blocks.append((item.header, export.WHAT_IF, item.what_if))
            return export.workbook(query, export.week_labels(item.weeks), blocks)
        frame = self._frame(caller, query)
        rows = frame.rows(query.scope)
        weeks = [cell.period for cell in rows[0][1].cells] if rows else []
        blocks = [
            (views.item_ref(info), export.LIVE, views.projection(projected))
            for info, projected in rows
        ]
        return export.workbook(query, export.week_labels(weeks), blocks)
