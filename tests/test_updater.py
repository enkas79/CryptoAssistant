"""Test per il modulo updater (confronto versioni e validazione URL download)."""

from utils.updater import is_newer_version, _is_trusted_download_url


def test_is_newer_version_confronta_semanticamente():
    assert is_newer_version("v1.0.45", "1.0.44") is True
    assert is_newer_version("1.1.0", "1.0.99") is True
    assert is_newer_version("1.0.44", "1.0.44") is False
    assert is_newer_version("1.0.43", "1.0.44") is False


def test_is_trusted_download_url_accetta_solo_https_github():
    assert _is_trusted_download_url("https://github.com/enkas79/CryptoAssistant/releases/download/v1.0.45/setup.exe") is True
    assert _is_trusted_download_url("https://objects.githubusercontent.com/github-production-release-asset/setup.exe") is True
    assert _is_trusted_download_url("https://release-assets.githubusercontent.com/abc/setup.exe") is True
    assert _is_trusted_download_url("http://github.com/enkas79/CryptoAssistant/setup.exe") is False
    assert _is_trusted_download_url("https://evil.example.com/setup.exe") is False
    assert _is_trusted_download_url("") is False
