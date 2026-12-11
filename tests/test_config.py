"""Tests for config module with dataclass and environment variables."""

import os
from unittest.mock import patch

from jpstock_watchlist.config import Settings, settings


def test_settings_defaults() -> None:
    assert settings.input_dir.name == "input"
    assert settings.output_dir.name == "output"
    assert "jpx_nikkei_index_400_weight_jp.csv" in str(settings.jpx400_file)
    assert "jpx_nikkei_mid_small_weight_jp.csv" in str(settings.jpx_mid_small_file)
    assert settings.sp500_file.name == "sp500.txt"


def test_settings_env_override() -> None:
    """Test overriding paths via environment variables."""
    with patch.dict(
        os.environ,
        {
            "INPUT_DIR": "custom_input",
            "OUTPUT_DIR": "custom_output",
            "JPX400_FILE": "custom_input/custom_jpx.csv",
            "JPX_MID_SMALL_FILE": "custom_input/custom_jpx_mid_small.csv",
        },
        clear=True,
    ):
        cfg = Settings()
        assert cfg.input_dir.name == "custom_input"
        assert cfg.output_dir.name == "custom_output"
        assert cfg.jpx400_file.name == "custom_jpx.csv"
        assert cfg.jpx_mid_small_file.name == "custom_jpx_mid_small.csv"


def test_get_us_tickers() -> None:
    """Test reading US tickers from environment variables."""
    # US_TICKERS variable
    with patch.dict(os.environ, {"US_TICKERS": "AAPL,MSFT,NVDA"}, clear=True):
        cfg = Settings()
        assert cfg.get_us_tickers() == ["AAPL", "MSFT", "NVDA"]

    # Fallback to TICKERS variable
    with patch.dict(os.environ, {"TICKERS": "GOOGL, META "}, clear=True):
        cfg = Settings()
        assert cfg.get_us_tickers() == ["GOOGL", "META"]

    # Empty
    with patch.dict(os.environ, {}, clear=True):
        cfg = Settings()
        assert cfg.get_us_tickers() == []
