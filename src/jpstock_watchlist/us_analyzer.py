"""US stock data fetcher using yfinance and scoring engine."""

import io
import math
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import yfinance as yf
from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)

from .models import USStockData
from .scoring import (
    calculate_us_base_score,
    calculate_us_relative_scores,
    get_market_cap_bonus_usd,
)

# S&P 500 fallback popular tickers set for offline use
DEFAULT_SP500_TICKERS = {
    "AAPL",
    "MSFT",
    "NVDA",
    "AMZN",
    "GOOGL",
    "GOOG",
    "META",
    "BRK-B",
    "BRK.B",
    "LLY",
    "AVGO",
    "JPM",
    "TSLA",
    "UNH",
    "V",
    "XOM",
    "MA",
    "PG",
    "COST",
    "JNJ",
    "HD",
    "ABBV",
    "MRK",
    "NFLX",
    "WMT",
    "BAC",
    "CVX",
    "CRM",
    "KO",
    "ORCL",
    "AMD",
    "PEP",
    "ADBE",
    "LIN",
    "TMO",
    "ACN",
    "MCD",
    "CSCO",
    "IBM",
    "ABT",
    "GE",
    "PM",
    "CAT",
    "TXN",
    "QCOM",
    "ISRG",
    "VZ",
    "NOW",
    "AMAT",
    "DIS",
    "INTU",
    "GS",
    "CMCSA",
    "PFE",
    "DHR",
    "BKNG",
    "UBER",
    "SPGI",
    "HON",
    "LOW",
    "UNP",
    "COP",
    "RTX",
    "AMGN",
    "PGR",
    "TJX",
    "AXP",
    "SYK",
    "ETN",
    "MS",
    "LRCX",
    "BSX",
    "VRTX",
    "DE",
    "ELV",
    "CI",
    "SCHW",
    "BLK",
    "PANW",
    "MDT",
    "CB",
    "ADI",
    "FI",
    "PLTR",
    "ADP",
    "MMC",
    "MU",
    "KLAC",
    "BMY",
    "BA",
    "REGN",
    "GILD",
    "SO",
    "LMT",
    "SBUX",
    "SHW",
    "WM",
    "MDLZ",
    "DUK",
    "CEG",
    "INTC",
    "T",
    "APH",
    "EOG",
    "MO",
    "PH",
    "CL",
    "ITW",
    "ZTS",
    "TDG",
}


def fetch_sp500_tickers_online() -> list[str]:
    """Fetch all official S&P 500 component tickers from Wikipedia."""
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    headers = {
        "User-Agent": "jpstock-watchlist/0.1.0 (https://github.com/syaryn/jpstock_watchlist)"
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8")
        dfs = pd.read_html(io.StringIO(html))
        if dfs and "Symbol" in dfs[0].columns:
            return [str(s).strip().upper() for s in dfs[0]["Symbol"] if str(s).strip()]
    except Exception:
        pass
    return []


def load_sp500_tickers(
    filepath: str | Path = Path("input/sp500.txt"),
    auto_fetch: bool = True,
) -> set[str]:
    """Load S&P 500 ticker symbols from file or online, with fallback to built-in set."""
    path = Path(filepath)
    tickers = set(DEFAULT_SP500_TICKERS)

    # 1. If file does not exist and auto_fetch is enabled, fetch from Wikipedia & cache
    if not path.exists() and auto_fetch:
        online_tickers = fetch_sp500_tickers_online()
        if online_tickers:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    "\n".join(sorted(online_tickers)) + "\n", encoding="utf-8"
                )
            except Exception:
                pass
            for t in online_tickers:
                tickers.add(t)
                tickers.add(t.replace(".", "-"))
                tickers.add(t.replace("-", "."))
            return tickers

    # 2. Read from cached or user-provided file
    if path.exists():
        try:
            content = path.read_text(encoding="utf-8")
            for line in content.splitlines():
                t = line.strip().upper()
                if t and not t.startswith("#"):
                    tickers.add(t)
                    # Normalize dash/dot e.g., BRK.B <-> BRK-B
                    tickers.add(t.replace(".", "-"))
                    tickers.add(t.replace("-", "."))
        except Exception:
            pass
    return tickers


def _safe_float(val: object) -> float | None:
    """Convert value to float if valid, handling numpy scalars and standard numbers."""
    if val is None or pd.isna(val):
        return None
    try:
        f = float(str(val))
        return f if math.isfinite(f) else None
    except ValueError, TypeError:
        return None


def _calculate_roic_from_financials(stock: yf.Ticker) -> float | None:
    """Calculate ROIC (Return on Invested Capital) from financial statements."""
    try:
        # Try income statement and balance sheet
        income_stmt = stock.income_stmt
        balance_sheet = stock.balance_sheet

        if income_stmt is None or income_stmt.empty:
            income_stmt = stock.financials
        if balance_sheet is None or balance_sheet.empty:
            return None

        # Look for EBIT or Operating Income in most recent period (column 0)
        ebit = None
        for key in (
            "EBIT",
            "Operating Income",
            "Operating Profit",
            "Total Operating Income",
        ):
            if key in income_stmt.index:
                val = _safe_float(income_stmt.loc[key].iloc[0])
                if val is not None:
                    ebit = val
                    break

        if ebit is None:
            return None

        # Effective tax rate calculation
        tax_rate = 0.21  # Standard US corporate tax rate fallback
        if (
            "Tax Provision" in income_stmt.index
            and "Pretax Income" in income_stmt.index
        ):
            tax = _safe_float(income_stmt.loc["Tax Provision"].iloc[0])
            pretax = _safe_float(income_stmt.loc["Pretax Income"].iloc[0])
            if tax is not None and pretax is not None and pretax > 0:
                calc_rate = tax / pretax
                if 0.0 <= calc_rate <= 0.5:
                    tax_rate = calc_rate

        nopat = ebit * (1.0 - tax_rate)

        # Invested Capital = Total Debt + Stockholders Equity - Cash & Cash Equivalents
        total_debt = 0.0
        for key in ("Total Debt", "Long Term Debt", "Current Debt"):
            if key in balance_sheet.index:
                val = _safe_float(balance_sheet.loc[key].iloc[0])
                if val is not None:
                    total_debt = val
                    break

        equity = 0.0
        for key in (
            "Stockholders Equity",
            "Total Equity Gross Minority Interest",
            "Common Stock Equity",
        ):
            if key in balance_sheet.index:
                val = _safe_float(balance_sheet.loc[key].iloc[0])
                if val is not None:
                    equity = val
                    break

        cash = 0.0
        for key in (
            "Cash And Cash Equivalents",
            "Cash Cash Equivalents And Short Term Investments",
        ):
            if key in balance_sheet.index:
                val = _safe_float(balance_sheet.loc[key].iloc[0])
                if val is not None:
                    cash = val
                    break

        invested_capital = total_debt + equity - cash
        if invested_capital > 0:
            roic = (nopat / invested_capital) * 100.0
            if math.isfinite(roic) and -100.0 <= roic <= 300.0:
                return round(roic, 4)
    except Exception:
        pass
    return None


def _calculate_3y_div_growth(stock: yf.Ticker) -> float | None:
    """Calculate 3-year dividend growth rate from historical dividends."""
    try:
        dividends = stock.dividends
        if dividends is None or dividends.empty:
            return None

        # Group dividends by calendar year
        div_df = dividends.to_frame(name="div")
        years = [pd.Timestamp(ts).year for ts in div_df.index]
        yearly = div_df.groupby(years)["div"].sum()

        current_year = pd.Timestamp.now().year
        # Exclude in-progress current calendar year to avoid comparing partial payouts
        completed_years = [
            int(y) for y in sorted(yearly.index) if int(y) < current_year
        ]

        # Use completed calendar years if available; otherwise use all historical years
        target_years = completed_years if completed_years else sorted(yearly.index)
        if len(target_years) < 4:
            return None

        recent_year = target_years[-1]
        base_year = recent_year - 3
        if base_year in yearly.index:
            recent_div = float(yearly.loc[recent_year])
            past_div = float(yearly.loc[base_year])
            if past_div > 0 and recent_div > 0:
                growth = ((recent_div / past_div) - 1.0) * 100.0
                if math.isfinite(growth):
                    return round(growth, 4)

        # If exact base_year is missing, use 4th year from the end with annualization
        past_year = target_years[-4]
        recent_div = float(yearly.loc[recent_year])
        past_div = float(yearly.loc[past_year])
        years_diff = recent_year - past_year
        if past_div > 0 and recent_div > 0 and years_diff > 0:
            growth = (((recent_div / past_div) ** (3.0 / years_diff)) - 1.0) * 100.0
            if math.isfinite(growth):
                return round(growth, 4)
    except Exception:
        pass
    return None


def _calculate_total_payout_ratio(
    stock: yf.Ticker,
    payout_ratio: float | None,
) -> float | None:
    """Calculate total payout ratio (Dividends + Share Repurchases) / Net Income."""
    try:
        cashflow = stock.cashflow
        if cashflow is None or cashflow.empty:
            cashflow = stock.cash_flow
        if cashflow is None or cashflow.empty:
            return payout_ratio

        div_paid = 0.0
        for key in (
            "Cash Dividends Paid",
            "Common Stock Dividend Paid",
            "Payment Of Dividends",
        ):
            if key in cashflow.index:
                val = _safe_float(cashflow.loc[key].iloc[0])
                if val is not None:
                    div_paid = abs(val)
                    break

        buyback = 0.0
        for key in (
            "Repurchase Of Capital Stock",
            "Common Stock Payments",
            "Payments For Repurchase Of Equity",
        ):
            if key in cashflow.index:
                val = _safe_float(cashflow.loc[key].iloc[0])
                if val is not None:
                    buyback = abs(val)
                    break

        net_income = 0.0
        for key in (
            "Net Income",
            "Net Income From Continuing Operation",
            "Net Income From Continuing Operations",
        ):
            if key in cashflow.index:
                val = _safe_float(cashflow.loc[key].iloc[0])
                if val is not None:
                    net_income = val
                    break

        if net_income > 0 and (div_paid + buyback) > 0:
            total_ratio = ((div_paid + buyback) / net_income) * 100.0
            if math.isfinite(total_ratio):
                return round(total_ratio, 4)
    except Exception:
        pass

    return payout_ratio


def _calculate_buyback_yield(
    stock: yf.Ticker,
    market_cap: float | None,
) -> float | None:
    """Calculate share buyback yield from cash flow statement.

    Returns buyback amount / market cap as a percentage.
    """
    if market_cap is None or market_cap <= 0:
        return None
    try:
        cashflow = stock.cashflow
        if cashflow is None or cashflow.empty:
            cashflow = stock.cash_flow
        if cashflow is None or cashflow.empty:
            return None

        buyback = 0.0
        for key in (
            "Repurchase Of Capital Stock",
            "Common Stock Payments",
            "Payments For Repurchase Of Equity",
        ):
            if key in cashflow.index:
                val = _safe_float(cashflow.loc[key].iloc[0])
                if val is not None:
                    buyback = abs(val)
                    break

        if buyback > 0:
            bb_yield = (buyback / market_cap) * 100.0
            if math.isfinite(bb_yield):
                return round(bb_yield, 4)
    except Exception:
        pass
    return None


def _calculate_ev_ebit(
    stock: yf.Ticker,
    info: dict,
) -> float | None:
    """Calculate EV/EBIT ratio for capital-structure-neutral valuation.

    Uses Enterprise Value from yfinance info and EBIT from income statement.
    """
    try:
        # Get Enterprise Value
        ev = _safe_float(info.get("enterpriseValue"))
        if ev is None or ev <= 0:
            return None

        # Get EBIT from income statement (same logic as _calculate_roic_from_financials)
        income_stmt = stock.income_stmt
        if income_stmt is None or income_stmt.empty:
            income_stmt = stock.financials
        if income_stmt is None or income_stmt.empty:
            return None

        ebit = None
        for key in (
            "EBIT",
            "Operating Income",
            "Operating Profit",
            "Total Operating Income",
        ):
            if key in income_stmt.index:
                val = _safe_float(income_stmt.loc[key].iloc[0])
                if val is not None:
                    ebit = val
                    break

        if ebit is not None and ebit > 0:
            ratio = ev / ebit
            if math.isfinite(ratio) and 0 < ratio <= 500:
                return round(ratio, 4)
    except Exception:
        pass
    return None


def _calculate_eps_growth_3y(stock: yf.Ticker) -> float | None:
    """Calculate 3-year EPS growth rate as fallback for div_growth_3y.

    Used for companies that don't pay dividends (e.g., buyback-focused firms).
    """
    try:
        income_stmt = stock.income_stmt
        if income_stmt is None or income_stmt.empty:
            income_stmt = stock.financials
        if income_stmt is None or income_stmt.empty:
            return None

        # Look for Basic EPS or Diluted EPS
        eps_key = None
        for key in ("Basic EPS", "Diluted EPS"):
            if key in income_stmt.index:
                eps_key = key
                break

        if eps_key is None:
            return None

        eps_series = income_stmt.loc[eps_key]
        # income_stmt columns are sorted by date descending (most recent first)
        valid_eps = [
            (i, f_val)
            for i, v in enumerate(eps_series)
            if (f_val := _safe_float(v)) is not None
        ]

        if len(valid_eps) < 4:
            return None

        # Most recent EPS and 3 years prior EPS (index 0 vs index 3)
        recent_eps = valid_eps[0][1]
        base_eps = valid_eps[3][1]
        periods_diff = valid_eps[3][0] - valid_eps[0][0]

        if base_eps > 0 and recent_eps > 0 and periods_diff > 0:
            growth = (((recent_eps / base_eps) ** (3.0 / periods_diff)) - 1.0) * 100.0
            if math.isfinite(growth):
                return round(growth, 4)
    except Exception:
        pass
    return None


def fetch_us_stock_data(ticker: str) -> dict:
    """Fetch US stock data via yfinance and compute initial metrics and base score."""
    clean_ticker = ticker.strip().upper()
    try:
        stock = yf.Ticker(clean_ticker)
        info = stock.info or {}

        name = str(info.get("shortName") or info.get("longName") or clean_ticker)
        market = str(info.get("exchange") or "US")
        sector = str(info.get("sector") or info.get("sectorKey") or "-")

        # Price
        price_raw = (
            info.get("regularMarketPrice")
            or info.get("currentPrice")
            or info.get("previousClose")
        )
        current_price = (
            float(price_raw)
            if isinstance(price_raw, (int, float)) and math.isfinite(price_raw)
            else None
        )

        # Market Cap
        mcap_raw = info.get("marketCap")
        market_cap = (
            float(mcap_raw)
            if isinstance(mcap_raw, (int, float)) and math.isfinite(mcap_raw)
            else None
        )

        # 1. ROE (実績 / 予想)
        roe = None
        roe_raw = info.get("returnOnEquity")
        if isinstance(roe_raw, (int, float)) and math.isfinite(roe_raw):
            roe = round(float(roe_raw) * 100.0, 4)
        else:
            forward_eps = info.get("forwardEps")
            book_value = info.get("bookValue")
            if (
                isinstance(forward_eps, (int, float))
                and isinstance(book_value, (int, float))
                and book_value > 0
            ):
                roe = round((float(forward_eps) / float(book_value)) * 100.0, 4)

        # 2. ROIC
        roic = _calculate_roic_from_financials(stock)
        if roic is None:
            # Fallback to returnOnAssets * 100 if ROIC calculation cannot be performed
            roa_raw = info.get("returnOnAssets")
            if isinstance(roa_raw, (int, float)) and math.isfinite(roa_raw):
                roic = round(float(roa_raw) * 100.0, 4)

        # 3. 予想配当利回り (dividend_yield)
        dividend_yield = None
        div_raw = info.get("dividendYield") or info.get("trailingAnnualDividendYield")
        if isinstance(div_raw, (int, float)) and math.isfinite(div_raw):
            val = float(div_raw)
            dividend_yield = round(val * 100.0, 4) if 0 < val < 0.20 else round(val, 4)
        elif current_price and current_price > 0:
            div_rate = info.get("dividendRate")
            if (
                isinstance(div_rate, (int, float))
                and math.isfinite(div_rate)
                and div_rate >= 0
            ):
                dividend_yield = round((float(div_rate) / current_price) * 100.0, 4)

        # 4. 予想PEGレシオ (peg_ratio)
        peg_ratio = None
        peg_raw = info.get("pegRatio") or info.get("trailingPegRatio")
        if isinstance(peg_raw, (int, float)) and math.isfinite(peg_raw):
            peg_ratio = float(peg_raw)

        # 5. 3年配当成長率 (div_growth_3y) — with EPS growth fallback for non-dividend payers
        div_growth_3y = _calculate_3y_div_growth(stock)
        if div_growth_3y is None:
            # 改善④: 配当を出さない企業はEPS成長率で代替
            div_growth_3y = _calculate_eps_growth_3y(stock)

        # 6. 予想PER (predicted_per)
        predicted_per = None
        per_raw = info.get("forwardPE")
        if per_raw is None or not isinstance(per_raw, (int, float)):
            per_raw = info.get("trailingPE")
        if isinstance(per_raw, (int, float)) and math.isfinite(per_raw):
            predicted_per = float(per_raw)

        # 7. PBR (pbr) — kept for display, but not used in scoring
        pbr = None
        pbr_raw = info.get("priceToBook")
        if isinstance(pbr_raw, (int, float)) and math.isfinite(pbr_raw):
            pbr = float(pbr_raw)

        # 8. 52週株価相対水準 (relative_52w)
        relative_52w = None
        low_52w = info.get("fiftyTwoWeekLow")
        high_52w = info.get("fiftyTwoWeekHigh")
        if (
            current_price is not None
            and isinstance(low_52w, (int, float))
            and isinstance(high_52w, (int, float))
            and high_52w > low_52w
        ):
            relative_52w = round(
                max(
                    0.0,
                    min(
                        100.0,
                        ((current_price - low_52w) / (high_52w - low_52w)) * 100.0,
                    ),
                ),
                4,
            )

        # 9 & 10. 配当性向 & 総還元性向
        payout_ratio = None
        payout_raw = info.get("payoutRatio")
        if isinstance(payout_raw, (int, float)) and math.isfinite(payout_raw):
            p_val = float(payout_raw)
            payout_ratio = (
                round(p_val * 100.0, 4) if 0.0 <= p_val <= 2.0 else round(p_val, 4)
            )

        payout_ratio_total = _calculate_total_payout_ratio(stock, payout_ratio)
        if payout_ratio_total is not None:
            payout_ratio_total = round(payout_ratio_total, 4)

        # === US-specific improved metrics ===

        # 改善①: 自社株買い利回り & 総還元利回り
        buyback_yield = _calculate_buyback_yield(stock, market_cap)
        if dividend_yield is None and buyback_yield is None:
            shareholder_yield = None
        else:
            shareholder_yield = round(
                (dividend_yield or 0.0) + (buyback_yield or 0.0), 4
            )

        # 改善②: EV/EBIT
        ev_ebit = _calculate_ev_ebit(stock, info)

        # 改善⑤: ネットキャッシュ倍率 (時価総額 / ネットキャッシュ)
        net_cash_multiple = None
        total_cash = _safe_float(info.get("totalCash"))
        total_debt = _safe_float(info.get("totalDebt"))
        if market_cap and total_cash is not None and total_debt is not None:
            net_cash = total_cash - total_debt
            if net_cash != 0:
                net_cash_multiple = round(market_cap / net_cash, 2)

        if net_cash_multiple is None and market_cap:
            try:
                bs = stock.balance_sheet
                if bs is not None and not bs.empty:
                    cash_val = None
                    for key in (
                        "Cash Cash Equivalents And Short Term Investments",
                        "Cash And Cash Equivalents",
                    ):
                        if key in bs.index:
                            cash_val = _safe_float(bs.loc[key].iloc[0])
                            if cash_val is not None:
                                break
                    debt_val = 0.0
                    for key in (
                        "Total Debt",
                        "Long Term Debt And Capital Lease Obligation",
                    ):
                        if key in bs.index:
                            val = _safe_float(bs.loc[key].iloc[0])
                            if val is not None:
                                debt_val = val
                                break
                    if cash_val is not None:
                        nc = cash_val - debt_val
                        if nc != 0:
                            net_cash_multiple = round(market_cap / nc, 2)
            except Exception:
                pass

        # 改善①: 負の純資産検出 (自社株買いによる債務超過)
        negative_equity = (pbr is not None and pbr < 0) and (roe is None or roe < 0)

        # Calculate US-specific base score
        base_score = calculate_us_base_score(
            roe=roe,
            roic=roic,
            shareholder_yield=shareholder_yield,
            peg_ratio=peg_ratio,
            div_growth_3y=div_growth_3y,
            predicted_per=predicted_per,
            ev_ebit=ev_ebit,
            relative_52w=relative_52w,
            payout_ratio_total=payout_ratio_total,
            negative_equity=negative_equity,
            net_cash_multiple=net_cash_multiple,
            sector=sector,
        )

        market_cap_bonus = get_market_cap_bonus_usd(market_cap)

        return {
            "ticker": clean_ticker,
            "name": name,
            "market": market,
            "sector": sector,
            "current_price": current_price,
            "market_cap": market_cap,
            "roe": roe,
            "roic": roic,
            "dividend_yield": dividend_yield,
            "peg_ratio": peg_ratio,
            "div_growth_3y": div_growth_3y,
            "predicted_per": predicted_per,
            "pbr": pbr,
            "relative_52w": relative_52w,
            "payout_ratio": payout_ratio,
            "payout_ratio_total": payout_ratio_total,
            "shareholder_yield": shareholder_yield,
            "buyback_yield": buyback_yield,
            "ev_ebit": ev_ebit,
            "net_cash_multiple": net_cash_multiple,
            "negative_equity": negative_equity,
            "base_score": base_score,
            "market_cap_bonus": market_cap_bonus,
        }
    except Exception as e:
        # Graceful fallback on complete fetch failure
        return {
            "ticker": clean_ticker,
            "name": f"Error: {e!s}",
            "market": "US",
            "sector": "-",
            "current_price": None,
            "market_cap": None,
            "roe": None,
            "roic": None,
            "dividend_yield": None,
            "peg_ratio": None,
            "div_growth_3y": None,
            "predicted_per": None,
            "pbr": None,
            "relative_52w": None,
            "payout_ratio": None,
            "payout_ratio_total": None,
            "shareholder_yield": None,
            "buyback_yield": None,
            "ev_ebit": None,
            "net_cash_multiple": None,
            "negative_equity": False,
            "base_score": calculate_us_base_score(
                None, None, None, None, None, None, None, None, None
            ),
            "market_cap_bonus": 0,
        }


def analyze_us_stocks(
    tickers: list[str],
    sp500_filepath: str | Path = Path("input/sp500.txt"),
    max_workers: int = 10,
    show_progress: bool = True,
) -> list[USStockData]:
    """Fetch and score multiple US stocks concurrently and return sorted USStockData list."""
    sp500_tickers = load_sp500_tickers(sp500_filepath)
    raw_data: list[dict] = []

    console = Console()
    if show_progress and len(tickers) > 1:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Fetching US stock metrics", total=len(tickers))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_ticker = {
                    executor.submit(fetch_us_stock_data, ticker): ticker
                    for ticker in tickers
                }
                for future in as_completed(future_to_ticker):
                    t = future_to_ticker[future]
                    progress.update(task, description=f"Fetched {t}")
                    raw_data.append(future.result())
                    progress.advance(task)
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_ticker = {
                executor.submit(fetch_us_stock_data, ticker): ticker
                for ticker in tickers
            }
            for future in as_completed(future_to_ticker):
                raw_data.append(future.result())

    # Calculate relative score across the analyzed universe (US-specific)
    scored_stocks = calculate_us_relative_scores(raw_data)

    results: list[USStockData] = []
    for s in scored_stocks:
        total_score = s["base_score"] + s["rel_score"] + s["market_cap_bonus"]
        ticker = s["ticker"]
        is_sp500 = (
            ticker in sp500_tickers
            or ticker.replace(".", "-") in sp500_tickers
            or ticker.replace("-", ".") in sp500_tickers
        )

        results.append(
            USStockData(
                ticker=s["ticker"],
                name=s["name"],
                market=s["market"],
                sector=s["sector"],
                current_price=s["current_price"],
                market_cap=s["market_cap"],
                roe=s["roe"],
                roic=s["roic"],
                dividend_yield=s["dividend_yield"],
                peg_ratio=s["peg_ratio"],
                div_growth_3y=s["div_growth_3y"],
                predicted_per=s["predicted_per"],
                pbr=s["pbr"],
                relative_52w=s["relative_52w"],
                payout_ratio_total=s["payout_ratio_total"],
                payout_ratio=s["payout_ratio"],
                shareholder_yield=s["shareholder_yield"],
                buyback_yield=s["buyback_yield"],
                ev_ebit=s["ev_ebit"],
                net_cash_multiple=s.get("net_cash_multiple"),
                score=total_score,
                is_sp500=is_sp500,
            )
        )

    # Sort descending by score
    return sorted(results, key=lambda x: x.score, reverse=True)
