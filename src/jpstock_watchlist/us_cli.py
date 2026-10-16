"""CLI entry point for US stock watchlist analysis."""

import argparse
from pathlib import Path

from rich.console import Console

from .config import settings
from .us_analyzer import analyze_us_stocks
from .us_formatter import (
    create_rich_table_us,
    save_us_report_to_markdown,
)

# Curated fallback list of major US companies
DEFAULT_US_WATCHLIST = [
    "AAPL",
    "MSFT",
    "NVDA",
    "GOOGL",
    "AMZN",
    "META",
    "BRK-B",
    "JNJ",
    "V",
    "PG",
    "JPM",
    "UNH",
    "HD",
    "MA",
    "ABBV",
    "COST",
    "MRK",
    "PEP",
    "AVGO",
    "KO",
    "CVX",
    "WMT",
    "MCD",
    "CSCO",
    "BAC",
    "TMO",
    "LIN",
    "DIS",
    "ADBE",
    "CRM",
]


def load_tickers_from_file(filepath: Path) -> list[str]:
    """Load stock ticker symbols from a text or CSV file."""
    if not filepath.exists():
        return []
    tickers = []
    content = filepath.read_text(encoding="utf-8")
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Support comma-separated on a line
        parts = [p.strip().upper() for p in line.split(",") if p.strip()]
        tickers.extend(parts)
    return tickers


def parse_args() -> tuple[list[str], Path, int]:
    """Parse command line arguments and resolve ticker list."""
    parser = argparse.ArgumentParser(
        description="Fetch and analyze US stock watchlist metrics using yfinance."
    )
    parser.add_argument(
        "--tickers",
        type=str,
        help="Comma-separated list of stock tickers (e.g. AAPL,MSFT,NVDA,KO).",
    )
    parser.add_argument(
        "--input",
        type=str,
        help=(
            "Path to ticker text file. If omitted, input/us_tickers.txt "
            "or default watchlist will be used."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(settings.output_dir),
        help="Directory to save the markdown report (default: output).",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=10,
        help="Number of concurrent worker threads for data fetching (default: 10).",
    )
    args = parser.parse_args()
    out_dir = Path(args.output_dir)
    max_workers = args.max_workers

    # 1. Directly specified via --tickers
    if args.tickers:
        raw_list = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
        if raw_list:
            return raw_list, out_dir, max_workers

    # 2. Specified via --input
    if args.input:
        in_path = Path(args.input)
        if not in_path.exists():
            err_console = Console(stderr=True)
            err_console.print(
                f"[bold red]Error:[/] Input file '{in_path}' does not exist."
            )
            raise SystemExit(1)
        tickers = load_tickers_from_file(in_path)
        if not tickers:
            err_console = Console(stderr=True)
            err_console.print(f"[bold red]Error:[/] No tickers found in '{in_path}'.")
            raise SystemExit(1)
        return tickers, out_dir, max_workers

    # 3. Configured via .env or US_TICKERS/TICKERS environment variable
    env_tickers = settings.get_us_tickers()
    if env_tickers:
        return env_tickers, out_dir, max_workers

    # 4. Default input/us_tickers.txt if present
    if settings.us_tickers_file.exists():
        tickers = load_tickers_from_file(settings.us_tickers_file)
        if tickers:
            return tickers, out_dir, max_workers

    # 5. Fallback to default curated list
    return list(DEFAULT_US_WATCHLIST), out_dir, max_workers


def main() -> None:
    """Execute US stock analysis and render output."""
    tickers, output_dir, max_workers = parse_args()
    console = Console()

    console.print(
        f"[bold]Analyzing[/] [cyan]{len(tickers)}[/] US stocks: {', '.join(tickers[:10])}{'...' if len(tickers) > 10 else ''}"
    )

    try:
        analyzed_data = analyze_us_stocks(
            tickers,
            sp500_filepath=settings.sp500_file,
            max_workers=max_workers,
        )
    except Exception as e:
        err_console = Console(stderr=True)
        err_console.print(f"[bold red]Error analyzing US stocks:[/] {e}")
        raise SystemExit(1) from e

    console.print(f"[green]Successfully analyzed[/] {len(analyzed_data)} stocks")

    # Display Rich table in terminal
    table = create_rich_table_us(analyzed_data)
    console.print(table)

    # Save output to Markdown file
    output_file = save_us_report_to_markdown(analyzed_data, output_dir=output_dir)
    console.print(f"[blue]Saved US report to:[/] {output_file}")


if __name__ == "__main__":
    main()
