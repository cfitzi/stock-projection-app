"""Writes a projection to an Excel workbook."""

from collections.abc import Sequence
from datetime import date
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from app.features.projection.schemas import ExportQuery, ItemRef, Projection
from app.features.projection.verdict import day_label

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

Block = tuple[ItemRef, str, Projection]
"""An item, which case the rows are ("Live data" or "What-if"), and its projection."""

_BOLD = Font(bold=True)
_CHANGED = PatternFill("solid", fgColor="BFFFFF")
# Key figure label -> the cell attribute it shows.
_KEY_FIGURES = (
    ("Demand used", "demand"),
    ("Supply counted", "supply"),
    ("Purchase requisitions", "purchase_reqs"),
    ("Not counted", "not_counted"),
    ("Closing stock, projected", "closing"),
    ("Days on hand", "doh"),
    ("Minimum days", "min_doh"),
    ("Maximum days", "max_doh"),
    ("Alert", "status"),
)
_LEAD_COLUMNS = ("Country", "Material", "Description", "Case", "Key figure")
_FIRST_WEEK_COLUMN = len(_LEAD_COLUMNS) + 1
LIVE = "Live data"
WHAT_IF = "What-if"


def _settings_rows(query: ExportQuery) -> list[tuple[str, str]]:
    assumptions = query.assumptions
    rows = [
        ("Horizon (weeks)", str(query.scope.weeks)),
        ("Unit", assumptions.uom),
        ("Demand comes from", assumptions.demand_basis),
        ("Purchase requisitions", "counted" if assumptions.include_purchase_reqs else "left out"),
        ("Supply counted", ", ".join(assumptions.statuses or ["standard"])),
        ("Forecast version", assumptions.forecast_version or "latest"),
    ]
    rows += [(f"Filter: {dim}", ", ".join(values)) for dim, values in query.scope.filters.items()]
    scenario = query.scenario
    if scenario is not None:
        rows += [
            ("What-if: demand change %", f"{scenario.demand_pct:g}"),
            ("What-if: orders changed", str(len(scenario.orders))),
            ("What-if: weeks with supply changed", str(len(scenario.supply))),
            ("What-if: weeks with demand typed", str(len(scenario.demand))),
        ]
    return rows


def _values(projected: Projection, attribute: str) -> list[float | None]:
    return [
        None if (value := getattr(cell, attribute)) is None else round(value, 1)
        for cell in projected.cells
    ]


def _settings_sheet(book: Workbook, query: ExportQuery) -> None:
    del book["Sheet"]
    sheet = book.create_sheet("Settings")
    for label, value in _settings_rows(query):
        sheet.append([label, value])


def _highlight(
    sheet: Worksheet, before: Sequence[float | None], after: Sequence[float | None]
) -> None:
    """Mark the cells of the row just written whose what-if value differs from live data."""
    for offset, (old, new) in enumerate(zip(before, after, strict=True)):
        if old != new:
            sheet.cell(row=sheet.max_row, column=_FIRST_WEEK_COLUMN + offset).fill = _CHANGED


def _write_block(sheet: Worksheet, block: Block, live: Projection | None) -> None:
    ref, case, projected = block
    for label, attribute in _KEY_FIGURES:
        values = _values(projected, attribute)
        sheet.append([ref.country, ref.material_id, ref.material_text, case, label, *values])
        if case == WHAT_IF and live is not None:
            _highlight(sheet, _values(live, attribute), values)


def workbook(query: ExportQuery, weeks: Sequence[str], blocks: Sequence[Block]) -> bytes:
    """Return the workbook: a Settings sheet and a Projection sheet.

    The Projection sheet has one row per item, case and key figure, and one
    column per week. What-if values that differ from live data are highlighted.
    """
    book = Workbook()
    _settings_sheet(book, query)
    sheet = book.create_sheet("Projection")
    sheet.append([*_LEAD_COLUMNS, *weeks])
    for header in sheet[1]:
        header.font = _BOLD
    live = {(ref.country_id, ref.material_id): p for ref, case, p in blocks if case == LIVE}
    for block in blocks:
        _write_block(sheet, block, live.get((block[0].country_id, block[0].material_id)))
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def week_labels(weeks: Sequence[date]) -> list[str]:
    """Return the column headers of the weeks."""
    return [f"Week of {day_label(week)}" for week in weeks]
