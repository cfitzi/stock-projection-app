"""The projection's use cases: context, worklist, one item, explore, search."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal

from app.core.clock import Clock, today
from app.core.identity import Caller
from app.features.projection import export, rules, views
from app.features.projection.engine import (
    Cell,
    ItemInputs,
    RunOptions,
    SupplyLine,
    classify_orders,
    monthly_alerts,
    project,
    weekly_alerts,
)
from app.features.projection.errors import ItemNotFoundError, NoForecastError
from app.features.projection.loader import Base, ItemInfo, Loader, Series, item_infos
from app.features.projection.model import ForecastVersion, ItemKey
from app.features.projection.periods import horizon_end, period_list, weeks_ahead
from app.features.projection.scenario import scenario_lines, scenario_options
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
    Scope,
    SearchQuery,
)
from app.features.projection.source import DataSource

SourceKind = Literal["demo", "databricks"]


@dataclass(frozen=True, slots=True)
class Frame:
    """Everything one request projects from: the data, the horizon, the options."""

    opts: RunOptions
    statuses: tuple[str, ...]
    base: Base
    series: Series
    infos: dict[ItemKey, ItemInfo]

    def inputs(self, key: ItemKey, lines: Sequence[SupplyLine]) -> ItemInputs:
        """Return what the engine reads for one item, with the given order lines."""
        unrestricted = sum(
            row.qty for row in self.base.stock.get(key, ()) if row.stock_group == rules.UNRESTRICTED
        )
        return ItemInputs(
            unrestricted=unrestricted,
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

    def baseline(self, key: ItemKey) -> list[Cell]:
        """Project one item on live data."""
        return project(self.inputs(key, self.lines(key)), self.opts)

    def scoped(self, scope: Scope) -> list[ItemInfo]:
        """Return the items that pass every filter of the scope."""
        return [
            info
            for info in self.infos.values()
            if all(info.attr(dim) in values for dim, values in scope.filters.items() if values)
        ]


class ProjectionService:
    """Answers the projection API from a data source."""

    def __init__(self, source: DataSource, clock: Clock, kind: SourceKind) -> None:
        self._loader = Loader(source, clock)
        self._clock = clock
        self._kind = kind

    # ------------------------------------------------------------- context

    def context(self, caller: Caller) -> ProjectionContext:
        """Return what the app shell needs before the first projection."""
        access = self._loader.entitlements(caller)
        dims = self._loader.dims(caller)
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
            status_groups=views.status_groups(),
            versions=[views.version_option(v) for v in self._loader.versions(caller)],
            dimensions=views.dimension_options(dims, access.countries),
            standard=views.standard_view(),
            freshness=views.freshness(self._loader.refresh_times(caller), self._clock.now()),
        )

    def _querying_as(self, caller: Caller) -> Literal["user", "service principal", "demo"]:
        if self._kind == "demo":
            return "demo"
        return "user" if caller.signed_in else "service principal"

    def reload(self) -> None:
        """Drop cached data, so the next request re-reads gold."""
        self._loader.clear()

    # --------------------------------------------------------------- frames

    def _version(self, caller: Caller, assumptions: Assumptions) -> ForecastVersion:
        versions = self._loader.versions(caller)
        if not versions:
            raise NoForecastError
        wanted = (assumptions.forecast_version, assumptions.forecast_strategy)
        return next((v for v in versions if (v.version, v.strategy) == wanted), versions[0])

    def _frame(self, caller: Caller, query: ProjectionQuery, end: date | None = None) -> Frame:
        day = today(self._clock)
        assumptions = query.assumptions
        last = end or weeks_ahead(day, query.scope.weeks)
        base = self._loader.base(caller, assumptions.uom)
        version = self._version(caller, assumptions)
        series = self._loader.series(caller, assumptions.uom, version, last, "Week")
        return Frame(
            opts=RunOptions(
                gran="Week",
                today=day,
                end=last,
                include_pr=assumptions.include_purchase_reqs,
                demand_from_forecast=assumptions.demand_basis == "forecast",
            ),
            statuses=tuple(
                rules.DEFAULT_GROUPS if assumptions.statuses is None else assumptions.statuses
            ),
            base=base,
            series=series,
            infos=item_infos(base, series, self._loader.dims(caller)),
        )

    # ------------------------------------------------------------ use cases

    def overview(self, caller: Caller, query: ProjectionQuery) -> Overview:
        """Return the worklist: what needs attention in the scope, most urgent first."""
        frame = self._frame(caller, query)
        scoped = frame.scoped(query.scope)
        rows = []
        for info in scoped:
            cells = frame.baseline(info.key)
            rows.append((info, cells, weekly_alerts(cells)))
        return views.overview(frame, rows)

    def item(self, caller: Caller, query: ItemQuery) -> ItemView:
        """Return one item: live projection, what-if when asked for, and its orders."""
        frame = self._frame(caller, query)
        key = (query.country_id, query.material_id)
        info = frame.infos.get(key)
        if info is None:
            raise ItemNotFoundError
        live_lines = frame.lines(key)
        live = project(frame.inputs(key, live_lines), frame.opts)
        if query.scenario is None:
            return views.item_view(frame, info, (live_lines, live), None)
        lines = scenario_lines(
            frame.base.orders.get(key, ()),
            frame.base.stock.get(key, ()),
            frame.statuses,
            frame.opts.today,
            query.scenario,
        )
        cells = project(frame.inputs(key, lines), scenario_options(frame.opts, query.scenario))
        return views.item_view(frame, info, (live_lines, live), (lines, cells))

    def explore(self, caller: Caller, query: ExploreQuery) -> ExploreView:
        """Return every item in scope as a table, by week or by month."""
        if query.period == "week":
            frame = self._frame(caller, query)
            rows = []
            for info in frame.scoped(query.scope):
                cells = frame.baseline(info.key)
                rows.append((info, cells, weekly_alerts(cells)))
            return views.explore(query, [c.period for c in rows[0][1]] if rows else [], rows)
        return self._explore_months(caller, query)

    def _explore_months(self, caller: Caller, query: ExploreQuery) -> ExploreView:
        """Project by month; alerts are still worked out week by week."""
        day = today(self._clock)
        month_end = horizon_end(day, weeks_ahead(day, query.scope.weeks), "Month")
        weekly = self._frame(caller, query, end=horizon_end(day, month_end, "Week"))
        version = self._version(caller, query.assumptions)
        series = self._loader.series(caller, query.assumptions.uom, version, month_end, "Month")
        monthly = replace(
            weekly, series=series, opts=replace(weekly.opts, gran="Month", end=month_end)
        )
        months = period_list(day, month_end, "Month")
        rows = []
        for info in weekly.scoped(query.scope):
            week_cells = weekly.baseline(info.key)
            worst = monthly_alerts(
                [cell.period for cell in week_cells], weekly_alerts(week_cells), day
            )
            cells = monthly.baseline(info.key)
            rows.append((info, cells, [worst.get(cell.period, rules.ALERT_NONE) for cell in cells]))
        return views.explore(query, months, rows)

    def search(self, caller: Caller, query: SearchQuery) -> list[ItemRef]:
        """Find items by country name, material description or material number."""
        needle = query.text.strip().lower()
        frame = self._frame(caller, query)
        hits = [
            views.item_ref(info)
            for info in frame.infos.values()
            if needle in f"{info.country_name} {info.material_text} {info.key[1]}".lower()
        ]
        return hits[: rules.SEARCH_LIMIT]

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
            blocks = [
                (ItemRef(**item.header.model_dump(include=_REF_FIELDS)), export.LIVE, item.baseline)
            ]
            if item.what_if is not None:
                blocks.append((blocks[0][0], export.WHAT_IF, item.what_if))
            return export.workbook(query, export.week_labels(item.weeks), blocks)
        frame = self._frame(caller, query)
        blocks = []
        weeks: list[date] = []
        for info in frame.scoped(query.scope):
            cells = frame.baseline(info.key)
            weeks = [cell.period for cell in cells]
            blocks.append(
                (views.item_ref(info), export.LIVE, views.projection(cells, weekly_alerts(cells)))
            )
        return export.workbook(query, export.week_labels(weeks), blocks)


_REF_FIELDS = set(ItemRef.model_fields)
