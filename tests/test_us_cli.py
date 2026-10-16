"""Unit tests for US stock CLI argument parsing and execution."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from jpstock_watchlist.config import settings
from jpstock_watchlist.models import USStockData
from jpstock_watchlist.us_cli import (
    DEFAULT_US_WATCHLIST,
    load_tickers_from_file,
    main,
    parse_args,
)


def test_load_tickers_from_file(tmp_path: Path) -> None:
    """Test loading tickers from custom text file."""
    # Non-existent file
    assert load_tickers_from_file(tmp_path / "missing.txt") == []

    # Valid file with comments, empty lines, comma separation
    f = tmp_path / "tickers.txt"
    f.write_text("# Tech stocks\nAAPL, MSFT\n\n# Consumer\nKO\n", encoding="utf-8")
    tickers = load_tickers_from_file(f)
    assert tickers == ["AAPL", "MSFT", "KO"]


def test_parse_args_with_tickers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test parse_args with --tickers option."""
    monkeypatch.setattr(
        sys,
        "argv",
        ["us_cli.py", "--tickers", "aapl, msft , nvda", "--max-workers", "5"],
    )
    tickers, out_dir, max_workers = parse_args()
    assert tickers == ["AAPL", "MSFT", "NVDA"]
    assert out_dir == Path("output")
    assert max_workers == 5


def test_parse_args_with_input_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test parse_args with --input option."""
    input_file = tmp_path / "test_tickers.txt"
    input_file.write_text("JNJ\nPG\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["us_cli.py", "--input", str(input_file)])
    tickers, _out_dir, max_workers = parse_args()
    assert tickers == ["JNJ", "PG"]
    assert max_workers == 10


def test_parse_args_with_missing_input_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test parse_args raises SystemExit when --input file does not exist."""
    missing = tmp_path / "nonexistent.txt"
    monkeypatch.setattr(sys, "argv", ["us_cli.py", "--input", str(missing)])
    with pytest.raises(SystemExit):
        parse_args()


def test_parse_args_with_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test parse_args using .env / environment variables."""
    non_existing = tmp_path / "no_us_tickers.txt"
    with (
        patch("jpstock_watchlist.us_cli.settings.us_tickers_file", non_existing),
        patch.object(
            type(settings),
            "get_us_tickers",
            return_value=["AMZN", "GOOGL"],
        ),
    ):
        monkeypatch.setattr(sys, "argv", ["us_cli.py"])
        tickers, _, _ = parse_args()
        assert tickers == ["AMZN", "GOOGL"]


def test_parse_args_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test parse_args fallback to default list when no tickers/files given."""
    non_existing = tmp_path / "no_us_tickers.txt"
    with (
        patch("jpstock_watchlist.us_cli.settings.us_tickers_file", non_existing),
        patch.object(type(settings), "get_us_tickers", return_value=[]),
    ):
        monkeypatch.setattr(sys, "argv", ["us_cli.py"])
        tickers, _, _ = parse_args()
        assert tickers == DEFAULT_US_WATCHLIST


def test_main_execution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test main function execution flow."""
    monkeypatch.setattr(
        sys, "argv", ["us_cli.py", "--tickers", "AAPL", "--output-dir", str(tmp_path)]
    )

    mock_stock = USStockData(
        ticker="AAPL",
        name="Apple Inc.",
        market="NASDAQ",
        sector="Technology",
        current_price=190.0,
        market_cap=2_900_000_000_000,
        roe=30.0,
        roic=20.0,
        dividend_yield=0.5,
        peg_ratio=1.5,
        div_growth_3y=10.0,
        predicted_per=25.0,
        pbr=30.0,
        relative_52w=50.0,
        payout_ratio_total=70.0,
        payout_ratio=15.0,
        shareholder_yield=3.5,
        buyback_yield=3.0,
        ev_ebit=22.0,
        score=240,
        is_sp500=True,
    )

    with patch("jpstock_watchlist.us_cli.analyze_us_stocks", return_value=[mock_stock]):
        main()

    # Check output markdown file was created in tmp_path
    md_files = list(tmp_path.glob("us_*.md"))
    assert len(md_files) == 1
    assert "AAPL" in md_files[0].read_text(encoding="utf-8")


def test_parse_args_with_empty_input_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test parse_args raises SystemExit when input file has no tickers."""
    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("# Only comments\n\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["us_cli.py", "--input", str(empty_file)])
    with pytest.raises(SystemExit):
        parse_args()


def test_parse_args_with_default_tickers_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test parse_args reads from default tickers file when present."""
    default_file = tmp_path / "us_tickers.txt"
    default_file.write_text("KO\nPEP\n", encoding="utf-8")
    with (
        patch("jpstock_watchlist.us_cli.settings.us_tickers_file", default_file),
        patch.object(type(settings), "get_us_tickers", return_value=[]),
    ):
        monkeypatch.setattr(sys, "argv", ["us_cli.py"])
        tickers, _, _ = parse_args()
        assert tickers == ["KO", "PEP"]


def test_main_error_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test main raises SystemExit on analyze error."""
    monkeypatch.setattr(sys, "argv", ["us_cli.py", "--tickers", "ERR"])
    with patch(
        "jpstock_watchlist.us_cli.analyze_us_stocks",
        side_effect=RuntimeError("Analysis crash"),
    ):
        with pytest.raises(SystemExit):
            main()
