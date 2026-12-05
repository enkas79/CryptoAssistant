"""Test per CurrencyConverter e lookup_rate_for_date (lookback festivi e conversione bidirezionale)."""

from datetime import datetime
import pytest

from utils.currency import CurrencyConverter, lookup_rate_for_date


def test_lookup_rate_for_date_arretra_su_weekend_e_festivita():
    rates = {
        "2025-01-03": 0.96,  # venerdi'
        # 2025-01-04 (sab) e 2025-01-05 (dom) mancanti
    }
    assert lookup_rate_for_date(rates, datetime(2025, 1, 5), fallback=0.92) == pytest.approx(0.96)
    # Oltre max_lookback_days torna al fallback
    assert lookup_rate_for_date(rates, datetime(2025, 1, 20), fallback=0.92) == pytest.approx(0.92)


def test_currency_converter_conversione_eur_usd_anche_con_default_usd():
    conv = CurrencyConverter(default_currency="USD")
    conv.set_historical_rates({"2025-05-02": 0.80})
    conv.set_live_rate(0.90)

    # Bug storico: con default_currency='USD', get_rate_for_date restituiva 1.0 falsando EUR->USD
    assert conv.get_rate_for_date(datetime(2025, 5, 2)) == pytest.approx(0.80)
    assert conv.convert(80.0, "EUR", "USD", datetime(2025, 5, 2)) == pytest.approx(100.0)
    assert conv.convert(100.0, "USD", "EUR", datetime(2025, 5, 2)) == pytest.approx(80.0)
    assert conv.convert(90.0, "EUR", "USD") == pytest.approx(100.0)
