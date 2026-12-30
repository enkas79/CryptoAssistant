"""Test dell'esposizione del metodo e del Quadro RW nel riepilogo fiscale."""

import pandas as pd
import pytest

from utils.tax_calculator import TaxCalculator


def _df(rows):
    return pd.DataFrame(
        rows,
        columns=["Date (UTC+1:00)", "Token", "Type", "Amount", "Price", "Fee", "Original Currency"],
    )


def test_summary_espone_il_metodo_lifo_per_italia():
    df = _df([["2025-01-10", "BTC", "buy", 1.0, 100.0, 0.0, "EUR"]])
    calc = TaxCalculator(country_code="IT")

    summary = calc.get_tax_summary(df, 2025)

    assert summary["cost_basis_method"] == "LIFO"


def test_summary_include_quadro_rw_quando_forniti_i_prezzi():
    df = _df([["2023-01-10", "BTC", "buy", 1.0, 100.0, 0.0, "EUR"]])
    calc = TaxCalculator(country_code="IT")

    summary = calc.get_tax_summary(
        df, 2025,
        prices_start={"BTC": 200.0},
        prices_end={"BTC": 300.0},
    )

    assert len(summary["quadro_rw"]) == 1
    assert summary["quadro_rw"][0]["token"] == "BTC"
    assert summary["quadro_rw"][0]["valore_finale"] == pytest.approx(300.0)
    assert summary["imposta_cripto_totale"] == pytest.approx(0.6)


def test_portfolio_value_usa_ultimo_prezzo_positivo_in_ordine_cronologico():
    # Simulazione DB ordinato decrescente con ultima riga di staking a prezzo 0:
    # il valore deve usare 30000 (prezzo piu' recente > 0), non 10000 ne' 0.
    df = _df([
        ["2025-06-01", "BTC", "buy", 0.5, 0.0, 0.0, "EUR"],
        ["2025-03-01", "BTC", "buy", 0.5, 30000.0, 0.0, "EUR"],
        ["2024-01-01", "BTC", "buy", 1.0, 10000.0, 0.0, "EUR"],
    ])
    calc = TaxCalculator(country_code="IT")

    result = calc.calculate_taxes(df, 2025)

    # 2.0 BTC * 30000 = 60000 > soglia RW 15000 -> declaration_required = True
    assert calc._calculate_portfolio_value(df, 2025) == pytest.approx(60000.0)
    assert result.declaration_required is True


def test_vendita_superiore_ai_lotti_aggiunge_nota_avviso():
    df = _df([
        ["2025-01-10", "BTC", "buy", 0.5, 20000.0, 0.0, "EUR"],
        ["2025-06-10", "BTC", "sell", 1.0, 30000.0, 0.0, "EUR"],
    ])
    calc = TaxCalculator(country_code="IT")

    result = calc.calculate_taxes(df, 2025)

    assert any("storico incompleto" in n for n in result.notes)


def test_ticker_aliases_unifica_gram_e_ton():
    df = _df([
        ["2024-01-10", "GRAM", "buy", 100.0, 2.0, 0.0, "EUR"],
        ["2025-06-10", "TON", "sell", 50.0, 5.0, 0.0, "EUR"],
    ])
    calc = TaxCalculator(country_code="IT", ticker_aliases={"GRAM": "TON"})

    res = calc.calculate_taxes(df, 2025)
    bounds = calc.holdings_bounds(df, 2025)

    assert bounds == [("TON", 100.0, 50.0)]
    assert res.capital_gain == pytest.approx(150.0)


def test_prices_end_guidano_soglia_rw():
    df = _df([["2025-01-10", "BTC", "buy", 1.0, 10000.0, 0.0, "EUR"]])
    calc = TaxCalculator(country_code="IT")

    assert calc.calculate_taxes(df, 2025).declaration_required is False
    assert calc.calculate_taxes(df, 2025, prices_end={"BTC": 20000.0}).declaration_required is True

