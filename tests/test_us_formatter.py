"""Unit tests for US stock formatter and report generation."""

from pathlib import Path

from jpstock_watchlist.models import USStockData
from jpstock_watchlist.us_formatter import (
    create_rich_table_us,
    format_cell,
    format_markdown_table_us,
    format_market_cap_usd,
    save_us_report_to_markdown,
)


def sample_us_stocks() -> list[USStockData]:
    """Generate sample US stock data for testing."""
    return [
        USStockData(
            ticker="AAPL",
            name="Apple Inc.",
            market="NASDAQ",
            sector="Technology",
            current_price=200.0,
            market_cap=3_100_000_000_000,
            roe=35.0,
            roic=25.0,
            dividend_yield=0.5,
            peg_ratio=1.5,
            div_growth_3y=15.0,
            predicted_per=28.0,
            pbr=35.0,
            relative_52w=60.0,
            payout_ratio_total=80.0,
            payout_ratio=15.0,
            shareholder_yield=3.5,
            buyback_yield=3.0,
            ev_ebit=22.0,
            score=250,
            is_sp500=True,
        ),
        USStockData(
            ticker="MSFT",
            name="Microsoft Corp.",
            market="NASDAQ",
            sector="Technology",
            current_price=420.0,
            market_cap=3_200_000_000_000,
            roe=38.0,
            roic=28.0,
            dividend_yield=0.8,
            peg_ratio=1.8,
            div_growth_3y=25.0,
            predicted_per=32.0,
            pbr=12.0,
            relative_52w=70.0,
            payout_ratio_total=60.0,
            payout_ratio=25.0,
            shareholder_yield=2.5,
            buyback_yield=1.7,
            ev_ebit=28.0,
            score=245,
            is_sp500=True,
        ),
    ]


def test_format_market_cap_usd() -> None:
    """Test market cap formatting in USD."""
    assert format_market_cap_usd(None) == "-"
    assert format_market_cap_usd(3_120_000_000_000) == "$3.12T"
    assert format_market_cap_usd(45_500_000_000) == "$45.50B"
    assert format_market_cap_usd(850_000_000) == "$850.00M"
    assert format_market_cap_usd(5000) == "$5,000.00"
    assert format_market_cap_usd("invalid") == "invalid"


def test_format_cell() -> None:
    """Test cell formatting styles."""
    assert format_cell(None, "percent") == "-"
    assert format_cell(12.3456, "percent") == "12.35%"
    assert format_cell(12.3456, "percent_1d") == "12.3%"
    assert format_cell(5.2, "percent_signed") == "+5.2%"
    assert format_cell(15.678, "times") == "15.68"
    assert format_cell(180.5, "usd_price") == "$180.50"


def test_format_markdown_table_us() -> None:
    """Test markdown table generation for US stocks."""
    stocks = sample_us_stocks()
    md = format_markdown_table_us(stocks)
    assert "| ティッカー | 会社名 |" in md
    assert "| S&P500 |" in md
    assert "AAPL" in md
    assert "$200.00" in md
    assert "$3.10T" in md
    assert "〇" in md  # noqa: RUF001


def test_nisa_boundary_insertion() -> None:
    """Test NISA boundary row insertion when cumulative price reaches $16,000."""
    stocks = [
        USStockData(
            ticker=f"STOCK_{i}",
            name=f"Stock {i}",
            market="NYSE",
            sector="Industrial",
            current_price=10_000.0,
            market_cap=50_000_000_000,
            roe=15.0,
            roic=10.0,
            dividend_yield=2.0,
            peg_ratio=1.0,
            div_growth_3y=10.0,
            predicted_per=15.0,
            pbr=2.0,
            relative_52w=50.0,
            payout_ratio_total=30.0,
            payout_ratio=30.0,
            shareholder_yield=3.0,
            buyback_yield=1.0,
            ev_ebit=15.0,
            score=200 - i,
            is_sp500=True,
        )
        for i in range(3)
    ]
    md = format_markdown_table_us(stocks)
    assert "↑ 累計$16,000ライン" in md


def test_save_us_report_to_markdown(tmp_path: Path) -> None:
    """Test saving markdown report to output directory."""
    stocks = sample_us_stocks()
    out_file = save_us_report_to_markdown(stocks, output_dir=tmp_path)
    assert out_file.exists()
    content = out_file.read_text(encoding="utf-8")
    assert "# US Stock Analysis Watchlist" in content
    assert "AAPL" in content


def test_create_rich_table_us() -> None:
    """Test rich table generation for US stocks."""
    stocks = sample_us_stocks()
    table = create_rich_table_us(stocks)
    assert table.title == "US Stock Watchlist (330 pts Max)"
    assert len(table.columns) == 19
