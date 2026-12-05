"""Shared table formatting utilities for Japanese and US stock watchlist data."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from rich import box
from rich.table import Table

JST = ZoneInfo("Asia/Tokyo")
JustifyType = Literal["default", "left", "center", "right", "full"]


@dataclass(slots=True)
class ColumnDef:
    """Table column definition for both Markdown and Rich rendering."""

    header: str
    get_value: Callable[[Any], str]
    align: str = ":---"  # Markdown: ":---", "---:", ":---:"
    rich_justify: JustifyType = "left"  # Rich: "left", "right", "center"
    rich_style: str | None = None


def format_cell(val: float | None, style_type: str) -> str:
    """Format metric value for consistent display."""
    if val is None:
        return "-"

    if style_type == "percent":
        return f"{val:.2f}%"
    elif style_type == "percent_1d":
        return f"{val:.1f}%"
    elif style_type == "percent_signed":
        return f"{val:+.1f}%"
    elif style_type == "sigma":
        return f"{val:+.2f}\u03c3"
    elif style_type == "times":
        return f"{val:.2f}"
    elif style_type == "usd_price":
        return f"${val:.2f}"

    return str(val)


def render_markdown_table(
    data: list[Any],
    columns: list[ColumnDef],
    boundary_limit: float | None = None,
    cost_calculator: Callable[[Any], float | None] | None = None,
    boundary_label_generator: Callable[[float], str] | None = None,
) -> str:
    """Render a generic markdown table with optional investment boundary separator."""
    headers = [col.header for col in columns]
    aligns = [col.align for col in columns]

    rows = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(aligns) + " |",
    ]

    cumulative_total = 0.0
    boundary_inserted = False
    cost_missing = False

    for item in data:
        if (
            boundary_limit is not None
            and cost_calculator is not None
            and boundary_label_generator is not None
        ):
            cost = cost_calculator(item)
            if cost is None:
                cost_missing = True
            else:
                if (
                    not boundary_inserted
                    and not cost_missing
                    and (cumulative_total + cost) > boundary_limit
                ):
                    label = boundary_label_generator(cumulative_total)
                    boundary_row = ["---", f"**{label}**"] + ["---"] * (
                        len(headers) - 2
                    )
                    rows.append("| " + " | ".join(boundary_row) + " |")
                    boundary_inserted = True
                if not cost_missing:
                    cumulative_total += cost

        cell_values = [col.get_value(item) for col in columns]
        rows.append("| " + " | ".join(cell_values) + " |")

    return "\n".join(rows)


def render_rich_table(
    data: list[Any],
    columns: list[ColumnDef],
    title: str,
    boundary_limit: float | None = None,
    cost_calculator: Callable[[Any], float | None] | None = None,
    boundary_rich_label_generator: Callable[[float], str] | None = None,
) -> Table:
    """Render a Rich Table for terminal display with optional investment boundary."""
    table = Table(title=title, box=box.SIMPLE_HEAVY)
    for col in columns:
        table.add_column(
            col.header, justify=col.rich_justify, style=col.rich_style or ""
        )

    cumulative_total = 0.0
    boundary_inserted = False
    cost_missing = False

    for item in data:
        if (
            boundary_limit is not None
            and cost_calculator is not None
            and boundary_rich_label_generator is not None
        ):
            cost = cost_calculator(item)
            if cost is None:
                cost_missing = True
            else:
                if (
                    not boundary_inserted
                    and not cost_missing
                    and (cumulative_total + cost) > boundary_limit
                ):
                    rich_label = boundary_rich_label_generator(cumulative_total)
                    boundary_row = ["---", rich_label] + ["---"] * (len(columns) - 2)
                    table.add_row(*boundary_row)
                    boundary_inserted = True
                if not cost_missing:
                    cumulative_total += cost

        cell_values = [col.get_value(item) for col in columns]
        table.add_row(*cell_values)

    return table


def save_markdown_report(
    table_content: str,
    title: str,
    prefix: str,
    output_dir: Path,
) -> Path:
    """Save markdown report with timestamped header to the output directory."""
    output_dir.mkdir(parents=True, exist_ok=True)
    today_str = datetime.now(JST).strftime("%Y%m%d")
    date_display = datetime.now(JST).strftime("%Y-%m-%d")
    output_file = output_dir / f"{prefix}_{today_str}.md"

    header_text = f"# {title} - {date_display}\n\n"
    output_file.write_text(header_text + table_content + "\n", encoding="utf-8")
    return output_file
