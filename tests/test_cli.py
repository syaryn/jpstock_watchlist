"""Tests for CLI module."""

from pathlib import Path
from unittest.mock import patch

import pytest

from jpstock_watchlist.cli import main, parse_args


def test_parse_args_explicit() -> None:
    with patch(
        "sys.argv",
        ["jpstock", "--input", "custom_path.csv", "--output-dir", "custom_output"],
    ):
        input_file, output_dir = parse_args()
        assert input_file == "custom_path.csv"
        assert output_dir == Path("custom_output")


def test_parse_args_auto(tmp_path: Path) -> None:
    # Create test CSV files
    csv1 = tmp_path / "screening_20260101.csv"
    csv2 = tmp_path / "screening_20260102.csv"
    csv1.write_text("コード,会社名\n", encoding="utf-8")
    csv2.write_text("コード,会社名\n", encoding="utf-8")

    with (
        patch("sys.argv", ["jpstock"]),
        patch("jpstock_watchlist.cli.settings.input_dir", tmp_path),
    ):
        input_file, output_dir = parse_args()
        assert input_file == str(csv2)
        assert output_dir == Path("output")


def test_parse_args_missing_dir(tmp_path: Path) -> None:
    with (
        patch("sys.argv", ["jpstock"]),
        patch("jpstock_watchlist.cli.settings.input_dir", tmp_path / "nonexistent"),
        pytest.raises(SystemExit),
    ):
        parse_args()


def test_parse_args_no_csv(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with (
        patch("sys.argv", ["jpstock"]),
        patch("jpstock_watchlist.cli.settings.input_dir", empty_dir),
        pytest.raises(SystemExit),
    ):
        parse_args()


def test_main_execution(tmp_path: Path) -> None:
    # Create test CSV
    csv_file = tmp_path / "test_screening.csv"
    csv_file.write_text(
        "コード,会社名,市場,業種,[基本項目]直近終値,[基礎条件]時価総額\n"
        "7203,トヨタ自動車,東プ,輸送用機器,2500,400000\n",
        encoding="utf-8",
    )
    output_dir = tmp_path / "output"

    with (
        patch(
            "sys.argv",
            [
                "jpstock",
                "--input",
                str(csv_file),
                "--output-dir",
                str(output_dir),
            ],
        ),
        patch("rich.console.Console.print") as mock_print,
    ):
        main()
        assert mock_print.called
        assert output_dir.exists()
        assert any(output_dir.glob("csv_*.md"))


def test_main_error_handling() -> None:
    with (
        patch("sys.argv", ["jpstock", "--input", "nonexistent.csv"]),
        pytest.raises(SystemExit),
    ):
        main()


def test_parse_args_ignores_custom_jpx_files(tmp_path: Path) -> None:
    """Test that parse_args ignores custom jpx400 and mid/small files in input directory."""
    custom_jpx = tmp_path / "custom_jpx_index.csv"
    custom_mid_small = tmp_path / "custom_jpx_mid_small.csv"
    screening_csv = tmp_path / "screening_20260101.csv"
    custom_jpx.write_text("コード,会社名\n", encoding="utf-8")
    custom_mid_small.write_text("コード,会社名\n", encoding="utf-8")
    screening_csv.write_text("コード,会社名\n", encoding="utf-8")

    with (
        patch("sys.argv", ["jpstock"]),
        patch("jpstock_watchlist.cli.settings.input_dir", tmp_path),
        patch("jpstock_watchlist.cli.settings.jpx400_file", custom_jpx),
        patch("jpstock_watchlist.cli.settings.jpx_mid_small_file", custom_mid_small),
    ):
        input_file, _ = parse_args()
        assert input_file == str(screening_csv)


def test_main_passes_jpx_files(tmp_path: Path) -> None:
    """Test that main passes settings.jpx400_file and jpx_mid_small_file to load_and_analyze_csv."""
    csv_file = tmp_path / "test.csv"
    csv_file.write_text("コード,会社名\n", encoding="utf-8")

    with (
        patch("sys.argv", ["jpstock", "--input", str(csv_file)]),
        patch(
            "jpstock_watchlist.cli.load_and_analyze_csv", return_value=[]
        ) as mock_load,
        patch("jpstock_watchlist.cli.create_rich_table"),
        patch("jpstock_watchlist.cli.save_csv_report_to_markdown"),
        patch("rich.console.Console.print"),
    ):
        main()
        assert mock_load.called
        _, kwargs = mock_load.call_args
        from jpstock_watchlist.cli import settings

        assert kwargs.get("jpx400_filepath") == settings.jpx400_file
        assert kwargs.get("jpx_mid_small_filepath") == settings.jpx_mid_small_file
