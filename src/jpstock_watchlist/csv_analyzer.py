"""CSV stock data analyzer and scoring engine."""

import csv
import math
import unicodedata
from pathlib import Path

from jpstock_watchlist.models import CSVStockData
from jpstock_watchlist.scoring import (
    calculate_base_score,
    calculate_relative_scores,
    get_market_cap_bonus_jpy,
)


def find_col(columns: list[str], prefix: str) -> str | None:
    """Find a column name that starts with the given prefix."""
    for col in columns:
        if col.startswith(prefix):
            return col
    return None


def clean_val(val: object) -> float | None:
    """Convert value to float if valid, handling formatting symbols and full-width chars.

    Returns None if missing, NaN, or invalid.
    """
    if val is None:
        return None

    if isinstance(val, (int, float)):
        f_val = float(val)
        return f_val if math.isfinite(f_val) else None

    # Convert to string and normalize full-width characters (NFKC)
    s = unicodedata.normalize("NFKC", str(val)).strip()
    if not s or s in ("-", "N/A", "nan", "null", "None", "--", "inf", "-inf", "+inf"):
        return None

    # Remove commas, percentage signs, yen signs, etc. and normalize negative symbols
    s = (
        s.replace(",", "")
        .replace("%", "")
        .replace("円", "")
        .replace("倍", "")
        .replace("▲", "-")
        .replace("△", "-")
    )

    try:
        f_val = float(s)
        return f_val if math.isfinite(f_val) else None
    except ValueError, TypeError:
        return None


def calculate_base_score_csv(
    roe: float | None,
    roic: float | None,
    dividend_yield: float | None,
    peg_ratio: float | None,
    div_growth_3y: float | None,
    predicted_per: float | None,
    pbr: float | None,
    relative_52w: float | None,
    payout_ratio_total: float | None,
    payout_ratio: float | None = None,
    shareholder_yield: float | None = None,
    ev_ebitda: float | None = None,
    net_cash_multiple: float | None = None,
    sector: str | None = None,
    is_financial: bool = False,
) -> int:
    """Calculate absolute valuation score for CSV stocks (Max 150 points total)."""
    return calculate_base_score(
        roe=roe,
        roic=roic,
        dividend_yield=dividend_yield,
        peg_ratio=peg_ratio,
        div_growth_3y=div_growth_3y,
        predicted_per=predicted_per,
        pbr=pbr,
        relative_52w=relative_52w,
        payout_ratio_total=payout_ratio_total,
        payout_ratio=payout_ratio,
        shareholder_yield=shareholder_yield,
        ev_ebitda=ev_ebitda,
        net_cash_multiple=net_cash_multiple,
        sector=sector,
        is_financial=is_financial,
    )


def get_market_cap_bonus(market_cap: float | None) -> int:
    """Calculate Market Cap Bonus (Max 30 points)."""
    return get_market_cap_bonus_jpy(market_cap)


def calculate_relative_scores_csv(
    data: list[dict],
) -> list[dict]:
    """Calculate relative scores based on percentile rank (Max 150 pts)."""
    return calculate_relative_scores(data)


def load_jpx_tickers(filepath: str | Path) -> set[str]:
    """Load stock codes from a JPX index CSV file into a set of codes/tickers."""
    path = Path(filepath)
    if not path.exists():
        return set()

    codes = set()
    for enc in ("utf-8-sig", "cp932", "utf-8", "euc-jp"):
        try:
            with open(path, encoding=enc) as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames:
                    continue
                code_col = find_col(list(reader.fieldnames), "コード")
                if not code_col:
                    continue
                for row in reader:
                    val = row.get(code_col)
                    if val is not None:
                        code_raw = str(val).strip()
                        if code_raw.endswith(".0"):
                            code_raw = code_raw[:-2]
                        if code_raw:
                            codes.add(code_raw)
                            codes.add(f"{code_raw}.T")
                break
        except Exception:
            continue
    return codes


def load_jpx400_tickers(
    filepath: str | Path = Path("input/jpx_nikkei_index_400_weight_jp.csv"),
) -> set[str]:
    """Load JPX400 stock codes from a CSV file into a set of codes/tickers."""
    return load_jpx_tickers(filepath)


def load_jpx_mid_small_tickers(
    filepath: str | Path = Path("input/jpx_nikkei_mid_small_weight_jp.csv"),
) -> set[str]:
    """Load JPX Mid/Small stock codes from a CSV file into a set of codes/tickers."""
    return load_jpx_tickers(filepath)


def read_csv_with_fallback(
    path: Path,
) -> tuple[list[str], list[dict[str, str]]]:
    """Read CSV trying multiple encodings (utf-8-sig, cp932, utf-8, euc-jp)."""
    encodings = ("utf-8-sig", "cp932", "utf-8", "euc-jp")
    for enc in encodings:
        try:
            with open(path, encoding=enc) as f:
                reader = csv.DictReader(f)
                if reader.fieldnames is None:
                    continue
                fieldnames = list(reader.fieldnames)
                if any("コード" in col or "会社名" in col for col in fieldnames):
                    return fieldnames, list(reader)
        except UnicodeDecodeError, csv.Error:
            continue

    # Fallback to cp932 with replace on failure
    with open(path, encoding="cp932", errors="replace") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def load_and_analyze_csv(
    filepath: str,
    jpx400_filepath: str | Path = Path("input/jpx_nikkei_index_400_weight_jp.csv"),
    jpx_mid_small_filepath: str | Path = Path(
        "input/jpx_nikkei_mid_small_weight_jp.csv"
    ),
) -> list[CSVStockData]:
    """Parse stock analysis CSV and calculate overall scores."""
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {filepath}")

    jpx400_codes = load_jpx400_tickers(jpx400_filepath)
    jpx_mid_small_codes = load_jpx_mid_small_tickers(jpx_mid_small_filepath)

    fieldnames, rows = read_csv_with_fallback(path)

    # Map column headers dynamically
    col_mapping = {
        "code": find_col(fieldnames, "コード"),
        "name": find_col(fieldnames, "会社名"),
        "market": find_col(fieldnames, "市場"),
        "sector": find_col(fieldnames, "業種"),
        "price": find_col(fieldnames, "[基本項目]直近終値"),
        "market_cap": find_col(fieldnames, "[基礎条件]時価総額"),
        "roe": find_col(fieldnames, "[指標]実績ROE"),
        "roic": find_col(fieldnames, "[指標]ROIC"),
        "yield": find_col(fieldnames, "[指標]予想配当利回り"),
        "peg": find_col(fieldnames, "[指標]予想PEGレシオ"),
        "growth": find_col(fieldnames, "[指標]3年配当成長率"),
        "predicted_per": find_col(fieldnames, "[指標]予想PER"),
        "pbr": find_col(fieldnames, "[指標]PBR"),
        "relative_52w": find_col(fieldnames, "[株価]52週株価相対水準"),
        "payout_ratio": find_col(fieldnames, "[指標]配当性向"),
        "payout": find_col(fieldnames, "[指標]総還元性向"),
        "shareholder_yield": find_col(fieldnames, "[指標]総還元利回り"),
        "ev_ebitda": find_col(fieldnames, "[指標]EV/EBITDA"),
        "net_cash_multiple": find_col(fieldnames, "[指標]ネットキャッシュ倍率"),
    }

    # Verify essential columns exist
    for key, col in col_mapping.items():
        if col is None and key in ["code", "name", "price"]:
            raise ValueError(f"Essential column mapped to {key} was not found in CSV.")

    raw_stocks = []
    for row in rows:
        code_col = col_mapping["code"]
        val = row.get(code_col) if code_col else None
        if val is None or str(val).strip() == "":
            raise ValueError("Stock code is missing in row.")
        code_raw = str(val).strip()
        if code_raw.endswith(".0"):
            code_raw = code_raw[:-2]
        ticker = f"{code_raw}.T"

        # Price and market cap
        price_col = col_mapping["price"]
        price = clean_val(row.get(price_col)) if price_col else None

        # Convert market cap from 100M JPY (億円) to JPY
        mcap_col = col_mapping["market_cap"]
        mcap_raw = row.get(mcap_col) if mcap_col else None
        mcap_clean = clean_val(mcap_raw)
        market_cap_jpy = mcap_clean * 100_000_000 if mcap_clean is not None else None

        # Gather indicators
        roe_col = col_mapping["roe"]
        roic_col = col_mapping["roic"]
        yield_col = col_mapping["yield"]
        peg_col = col_mapping["peg"]
        growth_col = col_mapping["growth"]
        per_col = col_mapping["predicted_per"]
        pbr_col = col_mapping["pbr"]
        rel_col = col_mapping["relative_52w"]
        payout_r_col = col_mapping["payout_ratio"]
        payout_col = col_mapping["payout"]
        sh_yield_col = col_mapping["shareholder_yield"]
        ev_ebitda_col = col_mapping["ev_ebitda"]
        nc_col = col_mapping["net_cash_multiple"]

        roe = clean_val(row.get(roe_col)) if roe_col else None
        roic = clean_val(row.get(roic_col)) if roic_col else None
        dividend_yield = clean_val(row.get(yield_col)) if yield_col else None
        peg_ratio = clean_val(row.get(peg_col)) if peg_col else None
        div_growth_3y = clean_val(row.get(growth_col)) if growth_col else None
        predicted_per = clean_val(row.get(per_col)) if per_col else None
        pbr = clean_val(row.get(pbr_col)) if pbr_col else None
        relative_52w = clean_val(row.get(rel_col)) if rel_col else None
        payout_ratio = clean_val(row.get(payout_r_col)) if payout_r_col else None
        payout_ratio_total = clean_val(row.get(payout_col)) if payout_col else None
        shareholder_yield = clean_val(row.get(sh_yield_col)) if sh_yield_col else None
        ev_ebitda = clean_val(row.get(ev_ebitda_col)) if ev_ebitda_col else None
        net_cash_multiple = clean_val(row.get(nc_col)) if nc_col else None

        sector = (
            str(row.get(col_mapping["sector"], "")) if col_mapping["sector"] else ""
        )

        # Absolute score
        base_score = calculate_base_score_csv(
            roe=roe,
            roic=roic,
            dividend_yield=dividend_yield,
            peg_ratio=peg_ratio,
            div_growth_3y=div_growth_3y,
            predicted_per=predicted_per,
            pbr=pbr,
            relative_52w=relative_52w,
            payout_ratio_total=payout_ratio_total,
            payout_ratio=payout_ratio,
            shareholder_yield=shareholder_yield,
            ev_ebitda=ev_ebitda,
            net_cash_multiple=net_cash_multiple,
            sector=sector,
        )

        name_col = col_mapping["name"]
        market_col = col_mapping["market"]
        raw_stocks.append(
            {
                "ticker": ticker,
                "name": str(row.get(name_col, "")) if name_col else "",
                "market": str(row.get(market_col, "")) if market_col else "",
                "sector": sector,
                "current_price": price,
                "market_cap": market_cap_jpy,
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
                "ev_ebitda": ev_ebitda,
                "net_cash_multiple": net_cash_multiple,
                "base_score": base_score,
                "market_cap_bonus": get_market_cap_bonus(market_cap_jpy),
            }
        )

    # Apply relative scoring
    scored_stocks = calculate_relative_scores_csv(raw_stocks)

    # Convert to CSVStockData dataclasses
    results = []
    for s in scored_stocks:
        total_score = s["base_score"] + s["rel_score"] + s["market_cap_bonus"]
        code_raw = s["ticker"].split(".")[0]
        is_jpx400 = (s["ticker"] in jpx400_codes) or (code_raw in jpx400_codes)
        is_jpx_mid_small = (s["ticker"] in jpx_mid_small_codes) or (
            code_raw in jpx_mid_small_codes
        )

        # Build CSVStockData
        results.append(
            CSVStockData(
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
                shareholder_yield=s.get("shareholder_yield"),
                ev_ebitda=s.get("ev_ebitda"),
                net_cash_multiple=s.get("net_cash_multiple"),
                score=total_score,
                is_jpx400=is_jpx400,
                is_jpx_mid_small=is_jpx_mid_small,
            )
        )

    # Sort descending by score
    return sorted(results, key=lambda x: x.score, reverse=True)
