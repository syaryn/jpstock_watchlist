"""Markdown and Rich table formatter for Japanese stock watchlist data."""

from pathlib import Path

from rich.table import Table

from .base_formatter import (
    ColumnDef,
    format_cell,
    render_markdown_table,
    render_rich_table,
    save_markdown_report,
)
from .models import CSVStockData

NISA_GROWTH_LIMIT_JPY = 2_400_000


def format_market_cap(value: float | str | None) -> str:
    """Format market capitalization with Japanese units."""
    if value is None:
        return "-"
    if isinstance(value, str):
        raw_value = value
        try:
            value = float(value)
        except ValueError:
            return raw_value

    if value >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:.2f}兆円"
    if value >= 100_000_000:
        return f"{value / 100_000_000:.2f}億円"
    return f"{value:,.0f}円"


def _format_jpx_status(s: CSVStockData) -> str:
    """Format JPX index membership symbol (JPX400, Mid/Small, or neither)."""
    if s.is_jpx400:
        return "〇"  # noqa: RUF001
    if s.is_jpx_mid_small:
        return "△"
    return "-"


def _format_jpx_rich_status(s: CSVStockData) -> str:
    """Format JPX index membership with Rich markup."""
    if s.is_jpx400:
        return "[bold green]〇[/]"  # noqa: RUF001
    if s.is_jpx_mid_small:
        return "[bold yellow]△[/]"
    return "-"


def _get_jp_columns() -> list[ColumnDef]:
    """Return standard column definitions for Japanese stock watchlist."""
    return [
        ColumnDef("コード", lambda s: s.ticker, ":---", "left", "bold"),
        ColumnDef("会社名", lambda s: s.name, ":---", "left"),
        ColumnDef("市場", lambda s: s.market, ":---", "left"),
        ColumnDef(
            "JPX",
            _format_jpx_status,
            ":---",
            "center",
        ),
        ColumnDef("業種", lambda s: s.sector, ":---", "left"),
        ColumnDef(
            "直近終値",
            lambda s: format_cell(s.current_price, "times"),
            "---:",
            "right",
        ),
        ColumnDef(
            "時価総額",
            lambda s: format_market_cap(s.market_cap),
            "---:",
            "right",
        ),
        ColumnDef(
            "実績ROE",
            lambda s: format_cell(s.roe, "percent"),
            "---:",
            "right",
        ),
        ColumnDef(
            "ROIC",
            lambda s: format_cell(s.roic, "percent"),
            "---:",
            "right",
        ),
        ColumnDef(
            "総還元利回り",
            lambda s: format_cell(
                s.shareholder_yield
                if s.shareholder_yield is not None
                else s.dividend_yield,
                "percent",
            ),
            "---:",
            "right",
        ),
        ColumnDef(
            "予想PEGレシオ",
            lambda s: format_cell(s.peg_ratio, "times"),
            "---:",
            "right",
        ),
        ColumnDef(
            "3年配当成長率",
            lambda s: format_cell(s.div_growth_3y, "percent"),
            "---:",
            "right",
        ),
        ColumnDef(
            "予想PER",
            lambda s: format_cell(s.predicted_per, "times"),
            "---:",
            "right",
        ),
        ColumnDef(
            "EV/EBITDA",
            lambda s: format_cell(
                s.ev_ebitda if s.ev_ebitda is not None else s.pbr,
                "times",
            ),
            "---:",
            "right",
        ),
        ColumnDef(
            "52週株価相対水準",
            lambda s: format_cell(s.relative_52w, "percent_1d"),
            "---:",
            "right",
        ),
        ColumnDef(
            "総還元性向",
            lambda s: format_cell(s.payout_ratio_total, "percent_1d"),
            "---:",
            "right",
        ),
        ColumnDef(
            "ネットキャッシュ倍率",
            lambda s: format_cell(s.net_cash_multiple, "times"),
            "---:",
            "right",
        ),
        ColumnDef("スコア", lambda s: str(s.score), "---:", "right"),
    ]


def _get_jp_rich_columns() -> list[ColumnDef]:
    """Return Rich-specific column definitions (with shorter header labels)."""
    cols = _get_jp_columns()
    # Shorter headers for Rich terminal view
    label_replacements = {
        "総還元利回り": "総還元%",
        "予想PEGレシオ": "予想PEG",
        "3年配当成長率": "3年配当成長",
        "52週株価相対水準": "52週水準",
        "ネットキャッシュ倍率": "NC倍率",
    }
    rich_cols = []
    for c in cols:
        new_header = label_replacements.get(c.header, c.header)
        style = c.rich_style
        rich_cols.append(
            ColumnDef(
                header=new_header,
                get_value=c.get_value,
                align=c.align,
                rich_justify=c.rich_justify,
                rich_style=style,
            )
        )
    return rich_cols


def _calc_jp_stock_cost(s: CSVStockData) -> float | None:
    return s.current_price * 100 if s.current_price is not None else None


def format_markdown_table(data: list[CSVStockData]) -> str:
    """Format CSV stock data as markdown table with a 2.4 million JPY boundary."""
    return render_markdown_table(
        data=data,
        columns=_get_jp_columns(),
        boundary_limit=NISA_GROWTH_LIMIT_JPY,
        cost_calculator=_calc_jp_stock_cost,
        boundary_label_generator=lambda cum: (
            f"↑ 累計240万円ライン (ここまでの累計: {int(cum):,}円)"
        ),
    )


def save_csv_report_to_markdown(
    data: list[CSVStockData],
    output_dir: Path = Path("output"),
) -> Path:
    """Save stock analysis results to a markdown table file with JST timestamp."""
    table_content = format_markdown_table(data)
    return save_markdown_report(
        table_content=table_content,
        title="CSV Stock Analysis Watchlist",
        prefix="csv",
        output_dir=output_dir,
    )


def create_rich_table(
    data: list[CSVStockData],
    title: str = "CSV Stock Watchlist (330 pts Max)",
) -> Table:
    """Create a Rich Table for terminal display with 2.4M JPY line."""
    rich_columns = _get_jp_rich_columns()
    # Format JPX flag in Rich
    for c in rich_columns:
        if c.header == "JPX":
            c.get_value = _format_jpx_rich_status

    return render_rich_table(
        data=data,
        columns=rich_columns,
        title=title,
        boundary_limit=NISA_GROWTH_LIMIT_JPY,
        cost_calculator=_calc_jp_stock_cost,
        boundary_rich_label_generator=lambda cum: (
            f"[bold yellow]↑ 累計240万円ライン (ここまでの累計: {int(cum):,}円)[/]"
        ),
    )


# Backwards compatibility aliases
save_to_markdown = save_csv_report_to_markdown
