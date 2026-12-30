"""Test di lettura e scrittura della configurazione utente."""

import pytest

from utils.config import load_config, save_config


def test_config_corrotta_non_torna_ai_default(tmp_path, monkeypatch):
    monkeypatch.setattr("utils.config.get_user_data_dir", lambda: tmp_path)
    save_config({"api_key": "x"})
    assert load_config()["api_key"] == "x"

    (tmp_path / "config.json").write_text('{"api_key": ', encoding="utf-8")
    with pytest.raises(ValueError, match="config.json"):
        load_config()
