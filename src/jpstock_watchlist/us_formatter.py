"""Markdown and Rich table formatter for US stock watchlist data."""

from pathlib import Path

from rich.table import Table

from .base_formatter import (
    ColumnDef,
    format_cell,
    render_markdown_table,
    render_rich_table,
    save_markdown_report,
)
from .models import USStockData

# NISA Growth Investment limit equivalent in USD (approx. 2.4M JPY at ~150 JPY/USD)
NISA_GROWTH_LIMIT_USD = 16_000.0


def format_market_cap_usd(value: float | str | None) -> str:
    """Format market capitalization in USD ($T, $B, $M)."""
    if value is None:
        return "-"
    if isinstance(value, str):
        raw_value = value
        try:
            value = float(value)
        except ValueError:
            return raw_value

    if value >= 1_000_000_000_000:
        return f"${value / 1_000_000_000_000:.2f}T"
    if value >= 1_000_000_000:
        return f"${value / 1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    return f"${value:,.2f}"


def _get_us_columns() -> list[ColumnDef]:
    """Return standard column definitions for US stock watchlist."""
    return [
        ColumnDef("ティッカー", lambda s: s.ticker, ":---", "left", "bold"),
        ColumnDef("会社名", lambda s: s.name, ":---", "left"),
        ColumnDef("市場", lambda s: s.market, ":---", "left"),
        ColumnDef(
            "S&P500",
            lambda s: "〇" if s.is_sp500 else "-",  # noqa: RUF001
            ":---",
            "center",
        ),
        ColumnDef("業種", lambda s: s.sector, ":---", "left"),
        ColumnDef(
            "直近終値",
            lambda s: format_cell(s.current_price, "usd_price"),
            "---:",
            "right",
        ),
        ColumnDef(
            "時価総額",
            lambda s: format_market_cap_usd(s.market_cap),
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
            lambda s: format_cell(s.shareholder_yield, "percent"),
            "---:",
            "right",
        ),
        ColumnDef(
            "BB利回り",
            lambda s: format_cell(s.buyback_yield, "percent"),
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
            "還元成長力",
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
            "EV/EBIT",
            lambda s: format_cell(s.ev_ebit, "times"),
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


def _get_us_rich_columns() -> list[ColumnDef]:
    """Return Rich-specific column definitions (with shorter header labels)."""
    cols = _get_us_columns()
    label_replacements = {
        "総還元利回り": "総還元%",
        "BB利回り": "BB%",
        "予想PEGレシオ": "予想PEG",
        "還元成長力": "還元成長",
        "52週株価相対水準": "52週水準",
        "ネットキャッシュ倍率": "NC倍率",
    }
    rich_cols = []
    for c in cols:
        new_header = label_replacements.get(c.header, c.header)
        rich_cols.append(
            ColumnDef(
                header=new_header,
                get_value=c.get_value,
                align=c.align,
                rich_justify=c.rich_justify,
                rich_style=c.rich_style,
            )
        )
    return rich_cols


def _calc_us_stock_cost(s: USStockData) -> float | None:
    return s.current_price * 1.0 if s.current_price is not None else None


def format_markdown_table_us(data: list[USStockData]) -> str:
    """Format US stock data as markdown table with a NISA growth limit boundary."""
    return render_markdown_table(
        data=data,
        columns=_get_us_columns(),
        boundary_limit=NISA_GROWTH_LIMIT_USD,
        cost_calculator=_calc_us_stock_cost,
        boundary_label_generator=lambda cum: (
            f"↑ 累計$16,000ライン / NISA成長投資枠240万円相当 "
            f"(ここまでの累計: ${cum:,.2f})"
        ),
    )


def save_us_report_to_markdown(
    data: list[USStockData],
    output_dir: Path = Path("output"),
) -> Path:
    """Save US stock analysis results to a markdown table file with JST timestamp."""
    table_content = format_markdown_table_us(data)
    return save_markdown_report(
        table_content=table_content,
        title="US Stock Analysis Watchlist",
        prefix="us",
        output_dir=output_dir,
    )


def create_rich_table_us(
    data: list[USStockData],
    title: str = "US Stock Watchlist (330 pts Max)",
) -> Table:
    """Create a Rich Table for terminal display with NISA line."""
    rich_columns = _get_us_rich_columns()
    for c in rich_columns:
        if c.header == "S&P500":
            c.get_value = (
                lambda s: "[bold green]〇[/]" if s.is_sp500 else "-"  # noqa: RUF001
            )

    return render_rich_table(
        data=data,
        columns=rich_columns,
        title=title,
        boundary_limit=NISA_GROWTH_LIMIT_USD,
        cost_calculator=_calc_us_stock_cost,
        boundary_rich_label_generator=lambda cum: (
            f"[bold yellow]↑ 累計$16,000ライン / NISA成長投資枠240万円相当 "
            f"(ここまでの累計: ${cum:,.2f})[/]"
        ),
    )
