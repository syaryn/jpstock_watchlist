"""Unit tests for US stock analyzer and yfinance metrics extraction."""

from unittest.mock import MagicMock, patch

import pandas as pd

from jpstock_watchlist.models import USStockData
from jpstock_watchlist.us_analyzer import (
    _calculate_3y_div_growth,
    _calculate_roic_from_financials,
    _calculate_total_payout_ratio,
    analyze_us_stocks,
    fetch_us_stock_data,
    load_sp500_tickers,
)


def test_load_sp500_tickers(tmp_path) -> None:
    """Test loading S&P 500 tickers from file, online fetch, and defaults."""
    # Test default fallback when file missing and auto_fetch=False
    default_tickers = load_sp500_tickers(tmp_path / "nonexistent.txt", auto_fetch=False)
    assert "AAPL" in default_tickers
    assert "MSFT" in default_tickers

    # Test auto_fetch from online source (mocked)
    cache_path = tmp_path / "auto_sp500.txt"
    with patch(
        "jpstock_watchlist.us_analyzer.fetch_sp500_tickers_online",
        return_value=["NVDA", "BRK.B", "CUSTOM_ONLINE"],
    ):
        fetched = load_sp500_tickers(cache_path, auto_fetch=True)
        assert "NVDA" in fetched
        assert "CUSTOM_ONLINE" in fetched
        assert "BRK-B" in fetched
        assert cache_path.exists()
        assert "CUSTOM_ONLINE" in cache_path.read_text(encoding="utf-8")

    # Test loading from pre-existing file
    sp500_file = tmp_path / "sp500.txt"
    sp500_file.write_text("# Comment\nGOOGL\nBRK.B\nCUSTOM", encoding="utf-8")
    loaded = load_sp500_tickers(sp500_file)
    assert "GOOGL" in loaded
    assert "BRK-B" in loaded
    assert "CUSTOM" in loaded


def test_fetch_us_stock_data_success() -> None:
    """Test successful data fetching and metric parsing with mocked yfinance Ticker."""
    mock_stock = MagicMock()
    mock_stock.info = {
        "shortName": "Apple Inc.",
        "exchange": "NASDAQ",
        "sector": "Technology",
        "regularMarketPrice": 180.0,
        "marketCap": 2_800_000_000_000,
        "returnOnEquity": 0.45,
        "dividendYield": 0.0055,
        "pegRatio": 1.2,
        "forwardPE": 28.0,
        "priceToBook": 35.0,
        "fiftyTwoWeekLow": 160.0,
        "fiftyTwoWeekHigh": 200.0,
        "payoutRatio": 0.15,
    }

    # Mock dividends for 3-year growth
    dates = pd.date_range(start="2021-01-01", periods=12, freq="QE")
    mock_stock.dividends = pd.Series([0.22] * 4 + [0.23] * 4 + [0.24] * 4, index=dates)

    # Mock income statement and balance sheet for ROIC
    mock_stock.income_stmt = pd.DataFrame(
        {
            "2023": [100_000_000_000, 15_000_000_000, 110_000_000_000],
        },
        index=["Operating Income", "Tax Provision", "Pretax Income"],
    )
    mock_stock.balance_sheet = pd.DataFrame(
        {
            "2023": [100_000_000_000, 60_000_000_000, 30_000_000_000],
        },
        index=["Total Debt", "Stockholders Equity", "Cash And Cash Equivalents"],
    )
    mock_stock.cashflow = pd.DataFrame(
        {
            "2023": [-15_000_000_000, -75_000_000_000, 95_000_000_000],
        },
        index=["Cash Dividends Paid", "Repurchase Of Capital Stock", "Net Income"],
    )

    with patch("yfinance.Ticker", return_value=mock_stock):
        res = fetch_us_stock_data("AAPL")

    assert res["ticker"] == "AAPL"
    assert res["name"] == "Apple Inc."
    assert res["market"] == "NASDAQ"
    assert res["sector"] == "Technology"
    assert res["current_price"] == 180.0
    assert res["market_cap"] == 2_800_000_000_000
    assert res["roe"] == 45.0
    assert res["dividend_yield"] == 0.55
    assert res["peg_ratio"] == 1.2
    assert res["relative_52w"] == 50.0  # (180 - 160) / (200 - 160) * 100
    assert res["market_cap_bonus"] == 30  # >= $100B


def test_fetch_us_stock_data_error_handling() -> None:
    """Test error resilience when yfinance raises an exception."""
    with patch("yfinance.Ticker", side_effect=RuntimeError("API Connection failed")):
        res = fetch_us_stock_data("FAIL")

    assert res["ticker"] == "FAIL"
    assert "Error:" in res["name"]
    assert res["current_price"] is None
    assert res["market_cap"] is None


def test_analyze_us_stocks() -> None:
    """Test analyzing and ranking multiple stocks."""

    def mock_fetch(ticker: str) -> dict:
        if ticker == "TOP":
            return {
                "ticker": "TOP",
                "name": "Top Corp",
                "market": "NASDAQ",
                "sector": "Tech",
                "current_price": 100.0,
                "market_cap": 200_000_000_000,  # +30 bonus
                "roe": 30.0,
                "roic": 20.0,
                "dividend_yield": 3.0,
                "peg_ratio": 0.8,
                "div_growth_3y": 40.0,
                "predicted_per": 12.0,
                "pbr": 1.5,
                "relative_52w": 25.0,
                "payout_ratio": 40.0,
                "payout_ratio_total": 70.0,
                "shareholder_yield": 5.0,
                "buyback_yield": 2.0,
                "ev_ebit": 12.0,
                "negative_equity": False,
                "base_score": 100,
                "market_cap_bonus": 30,
            }
        else:
            return {
                "ticker": "LOW",
                "name": "Low Corp",
                "market": "NYSE",
                "sector": "Retail",
                "current_price": 50.0,
                "market_cap": 5_000_000_000,  # 0 bonus
                "roe": 5.0,
                "roic": 2.0,
                "dividend_yield": 0.5,
                "peg_ratio": 3.0,
                "div_growth_3y": 0.0,
                "predicted_per": 35.0,
                "pbr": 5.0,
                "relative_52w": 85.0,
                "payout_ratio": 10.0,
                "payout_ratio_total": 10.0,
                "shareholder_yield": 0.5,
                "buyback_yield": None,
                "ev_ebit": 35.0,
                "negative_equity": False,
                "base_score": 10,
                "market_cap_bonus": 0,
            }

    with patch(
        "jpstock_watchlist.us_analyzer.fetch_us_stock_data", side_effect=mock_fetch
    ):
        results = analyze_us_stocks(["LOW", "TOP"], show_progress=False)

    assert len(results) == 2
    assert isinstance(results[0], USStockData)
    # TOP should be ranked first
    assert results[0].ticker == "TOP"
    assert results[0].score > results[1].score
    assert results[1].ticker == "LOW"


def test_fetch_us_stock_data_fallbacks() -> None:
    """Test fallback logic for ROE, ROIC, dividend yield, and empty financials."""
    mock_stock = MagicMock()
    mock_stock.info = {
        "shortName": "Fallback Corp",
        "exchange": "NYSE",
        "sector": "Industrials",
        "currentPrice": 50.0,
        "marketCap": 40_000_000_000,  # $40B -> +20 bonus
        "forwardEps": 5.0,
        "bookValue": 25.0,  # ROE = 20%
        "returnOnAssets": 0.08,  # ROIC proxy = 8%
        "dividendRate": 1.5,  # div yield = 3%
        "trailingPegRatio": 1.1,
        "trailingPE": 10.0,
        "priceToBook": 2.0,
        "payoutRatio": 0.30,
    }
    mock_stock.dividends = None
    mock_stock.income_stmt = None
    mock_stock.financials = None
    mock_stock.balance_sheet = None
    mock_stock.cashflow = None
    mock_stock.cash_flow = None

    with patch("yfinance.Ticker", return_value=mock_stock):
        res = fetch_us_stock_data("FALLBACK")

    assert res["ticker"] == "FALLBACK"
    assert res["roe"] == 20.0
    assert res["roic"] == 8.0
    assert res["dividend_yield"] == 3.0
    assert res["peg_ratio"] == 1.1
    assert res["predicted_per"] == 10.0
    assert res["pbr"] == 2.0
    assert res["payout_ratio"] == 30.0
    assert res["payout_ratio_total"] == 30.0  # Fallback to payout_ratio
    assert res["market_cap_bonus"] == 20


def test_calculate_3y_div_growth_branches() -> None:
    """Test 3-year dividend growth branches."""
    stock = MagicMock()
    # Empty
    stock.dividends = pd.Series(dtype=float)
    assert _calculate_3y_div_growth(stock) is None

    # 1 year only
    dates = pd.date_range("2023-01-01", periods=4, freq="QE")
    stock.dividends = pd.Series([1.0, 1.0, 1.0, 1.0], index=dates)
    assert _calculate_3y_div_growth(stock) is None

    # 5 years
    dates5 = pd.date_range("2019-01-01", periods=20, freq="QE")
    vals = [1.0] * 12 + [1.5] * 4 + [2.0] * 4
    stock.dividends = pd.Series(vals, index=dates5)
    growth = _calculate_3y_div_growth(stock)
    assert growth is not None
    assert growth > 0


def test_calculate_roic_and_payout_helpers() -> None:
    """Test helper functions for ROIC and total payout ratio with edge cases."""
    stock = MagicMock()
    stock.income_stmt = None
    stock.financials = None
    stock.balance_sheet = None
    assert _calculate_roic_from_financials(stock) is None

    stock.cashflow = None
    stock.cash_flow = None
    assert _calculate_total_payout_ratio(stock, 25.0) == 25.0


def test_analyze_us_stocks_with_progress() -> None:
    """Test analyze_us_stocks with progress bar enabled."""

    def mock_fetch(ticker: str) -> dict:
        return {
            "ticker": ticker,
            "name": f"{ticker} Inc",
            "market": "NASDAQ",
            "sector": "Tech",
            "current_price": 100.0,
            "market_cap": 50_000_000_000,
            "roe": 20.0,
            "roic": 15.0,
            "dividend_yield": 2.0,
            "peg_ratio": 1.0,
            "div_growth_3y": 10.0,
            "predicted_per": 15.0,
            "pbr": 2.0,
            "relative_52w": 40.0,
            "payout_ratio": 30.0,
            "payout_ratio_total": 50.0,
            "shareholder_yield": 3.0,
            "buyback_yield": 1.0,
            "ev_ebit": 18.0,
            "negative_equity": False,
            "base_score": 80,
            "market_cap_bonus": 20,
        }

    with patch(
        "jpstock_watchlist.us_analyzer.fetch_us_stock_data", side_effect=mock_fetch
    ):
        res = analyze_us_stocks(["AAPL", "MSFT"], show_progress=True)
    assert len(res) == 2


def test_calculate_roic_excludes_operating_revenue() -> None:
    """Test that Operating Revenue is NOT picked as EBIT for ROIC."""
    stock = MagicMock()
    stock.income_stmt = pd.DataFrame(
        {
            "2023": [500_000_000_000, 10_000_000_000],
        },
        index=["Operating Revenue", "Operating Income"],
    )
    stock.balance_sheet = pd.DataFrame(
        {
            "2023": [50_000_000_000, 50_000_000_000, 10_000_000_000],
        },
        index=["Total Debt", "Stockholders Equity", "Cash And Cash Equivalents"],
    )
    roic = _calculate_roic_from_financials(stock)
    assert roic is not None
    # If Operating Revenue (500B) was chosen, ROIC would be > 400%
    assert roic < 20.0


def test_calculate_eps_growth_3y_exact_horizon() -> None:
    """Test EPS 3-year growth requires 4 periods and compares index 0 with index 3."""
    from jpstock_watchlist.us_analyzer import _calculate_eps_growth_3y

    stock = MagicMock()
    # Less than 4 periods -> None
    stock.income_stmt = pd.DataFrame(
        {"2023": [10.0], "2022": [8.0], "2021": [6.0]},
        index=["Diluted EPS"],
    )
    assert _calculate_eps_growth_3y(stock) is None

    # 4 periods (2023 vs 2020 = 3 years): 12.0 / 6.0 - 1 = +100.0%
    stock.income_stmt = pd.DataFrame(
        {"2023": [12.0], "2022": [10.0], "2021": [8.0], "2020": [6.0]},
        index=["Diluted EPS"],
    )
    growth = _calculate_eps_growth_3y(stock)
    assert growth == 100.0


def test_fetch_us_stock_data_both_yields_none() -> None:
    """Test shareholder_yield is None when both dividend and buyback are None."""
    mock_stock = MagicMock()
    mock_stock.info = {
        "shortName": "No Yield Corp",
        "currentPrice": 50.0,
        "marketCap": 10_000_000_000,
    }
    mock_stock.dividends = None
    mock_stock.income_stmt = None
    mock_stock.cashflow = None
    with patch("yfinance.Ticker", return_value=mock_stock):
        res = fetch_us_stock_data("NOYIELD")
    assert res["dividend_yield"] is None
    assert res["buyback_yield"] is None
    assert res["shareholder_yield"] is None


def test_fetch_us_stock_data_negative_equity() -> None:
    """Test negative equity detection when PBR < 0 and ROE < 0."""
    mock_stock = MagicMock()
    mock_stock.info = {
        "shortName": "Buyback Corp",
        "currentPrice": 100.0,
        "marketCap": 20_000_000_000,
        "priceToBook": -5.0,
        "returnOnEquity": -0.25,
    }
    mock_stock.dividends = None
    mock_stock.income_stmt = None
    mock_stock.cashflow = None
    with patch("yfinance.Ticker", return_value=mock_stock):
        res = fetch_us_stock_data("BB")
    assert res["negative_equity"] is True


def test_fetch_us_stock_data_financial_sector_roic_fallback() -> None:
    """Test that financial sector stocks use ROIC fallback in base_score when ROE is None."""
    mock_stock = MagicMock()
    mock_stock.info = {
        "shortName": "US Bank",
        "sector": "Financial Services",
        "currentPrice": 50.0,
        "marketCap": 50_000_000_000,
        "returnOnAssets": 0.12,  # roic = 12%
        "forwardPE": 10.0,
        "priceToBook": 1.2,
    }
    mock_stock.dividends = None
    mock_stock.income_stmt = None
    mock_stock.cashflow = None

    with patch("yfinance.Ticker", return_value=mock_stock):
        res = fetch_us_stock_data("USBANK")

    assert res["sector"] == "Financial Services"
    assert res["roe"] is None
    assert res["roic"] == 12.0
    # roic 12% is used as roe_for_scoring (+20) and roic (+15)
    # PER 10 (+10), EV fallback (-8) -> base_score = 20 + 15 + 10 - 8 = 37
    assert res["base_score"] == 37


def test_fetch_us_stock_data_debt_free_balance_sheet() -> None:
    """Test debt-free company on balance sheet without debt row calculates net_cash_multiple."""
    mock_stock = MagicMock()
    mock_stock.info = {
        "shortName": "Cash Rich Corp",
        "currentPrice": 100.0,
        "marketCap": 10_000_000_000,
    }
    mock_stock.dividends = None
    mock_stock.income_stmt = None
    mock_stock.cashflow = None
    # Balance sheet has cash but NO debt key
    mock_stock.balance_sheet = pd.DataFrame(
        {"2023": [5_000_000_000]},
        index=["Cash And Cash Equivalents"],
    )

    with patch("yfinance.Ticker", return_value=mock_stock):
        res = fetch_us_stock_data("CASHRICH")

    # net_cash = 5B - 0 = 5B, net_cash_multiple = 10B / 5B = 2.0
    assert res["net_cash_multiple"] == 2.0


def test_calculate_eps_growth_3y_with_intermediate_nan() -> None:
    """Test 3-year EPS growth calculation when intermediate year is NaN."""
    from jpstock_watchlist.us_analyzer import _calculate_eps_growth_3y

    stock = MagicMock()
    # 5 periods with NaN at index 1: periods are 2024, 2023 (NaN), 2022, 2021, 2020
    # valid_eps[0] is (0, 16.0), valid_eps[3] is (4, 2.0). periods_diff = 4 - 0 = 4
    stock.income_stmt = pd.DataFrame(
        {
            "2024": [16.0],
            "2023": [float("nan")],
            "2022": [8.0],
            "2021": [4.0],
            "2020": [2.0],
        },
        index=["Diluted EPS"],
    )
    growth = _calculate_eps_growth_3y(stock)
    assert growth is not None
    # ((16.0 / 2.0) ** (3.0 / 4) - 1.0) * 100 = 375.6828%
    assert round(growth, 1) == 375.7
