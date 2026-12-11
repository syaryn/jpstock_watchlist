import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class Settings:
    """Application default paths and configurations loaded from environment variables."""

    input_dir: Path = field(
        default_factory=lambda: Path(os.getenv("INPUT_DIR", "input"))
    )
    output_dir: Path = field(
        default_factory=lambda: Path(os.getenv("OUTPUT_DIR", "output"))
    )
    jpx400_file: Path = field(
        default_factory=lambda: Path(
            os.getenv("JPX400_FILE", "input/jpx_nikkei_index_400_weight_jp.csv")
        )
    )
    jpx_mid_small_file: Path = field(
        default_factory=lambda: Path(
            os.getenv(
                "JPX_MID_SMALL_FILE",
                "input/jpx_nikkei_mid_small_weight_jp.csv",
            )
        )
    )
    us_tickers_file: Path = field(
        default_factory=lambda: Path(
            os.getenv("US_TICKERS_FILE", "input/us_tickers.txt")
        )
    )
    sp500_file: Path = field(
        default_factory=lambda: Path(os.getenv("SP500_FILE", "input/sp500.txt"))
    )

    def get_us_tickers(self) -> list[str]:
        """Get US tickers from environment variable (US_TICKERS or TICKERS)."""
        raw = os.getenv("US_TICKERS") or os.getenv("TICKERS", "")
        if not raw:
            return []
        return [t.strip().upper() for t in raw.split(",") if t.strip()]


settings = Settings()
