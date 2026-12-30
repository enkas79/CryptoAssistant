"""Trasferimenti e permute cripto/cripto nel motore fiscale (circ. AdE 30/E/2023)."""

import pandas as pd
import pytest

from utils.calculations import calculate_token_stats
from utils.dichiarazione import dati_da_summary
from utils.tax_calculator import TaxCalculator

COLS = ["Date (UTC+1:00)", "Token", "Type", "Amount", "Price", "Fee", "Original Currency", "Swap ID"]


def _df(*rows):
    df = pd.DataFrame([[*r[:5], 0.0, "EUR", r[5] if len(r) > 5 else ""] for r in rows], columns=COLS)
    df["Date (UTC+1:00)"] = pd.to_datetime(df["Date (UTC+1:00)"])
    return df


def _swap(giorno, da, qta_da, a, qta_a, valore, sid="s1"):
    return [(giorno, da, "sell", qta_da, valore / qta_da, sid), (giorno, a, "buy", qta_a, valore / qta_a, sid)]


@pytest.mark.parametrize("metodo", ["LIFO", "PMC"])
def test_prelievo_e_rideposito_non_sono_tassati_ne_cambiano_il_costo(metodo):
    df = _df(("2025-01-10", "BTC", "buy", 1.0, 40000.0), ("2025-06-10", "BTC", "transfer_out", 1.0, 100000.0),
             ("2025-07-10", "BTC", "transfer_in", 1.0, 110000.0), ("2025-08-10", "BTC", "sell", 0.5, 120000.0))
    calc = TaxCalculator("IT", cost_basis_method=metodo)
    assert calc.get_tax_summary(df[:3], 2025)["capital_gain"] == 0
    assert calc.get_tax_summary(df, 2025)["capital_gain"] == pytest.approx(40000.0)
    assert calc.holdings_bounds(df, 2025) == [("BTC", 0.0, 0.5)]
    assert calculate_token_stats(df, "BTC", 1.0, 1.0)["quantity"] == pytest.approx(0.5)


@pytest.mark.parametrize("metodo", ["LIFO", "PMC"])
def test_esempio_circolare_30e(metodo):
    """5 BTC su 20 (costo 2.000) permutati in 10 ETH: agli ETH passa un costo di 500."""
    df = _df(("2024-01-10", "BTC", "buy", 20.0, 100.0), *_swap("2025-02-10", "BTC", 5.0, "ETH", 10.0, 9000.0),
             ("2025-03-10", "ETH", "sell", 10.0, 1000.0))
    s = TaxCalculator("IT", cost_basis_method=metodo).get_tax_summary(df, 2025)

    assert s["capital_gain"] == pytest.approx(10000.0 - 500.0)
    assert [t["token"] for t in s["taxable_transactions"]] == ["ETH"]
    assert [v.denominazione for v in dati_da_summary(s)[1]] == ["ETH"]


def test_permuta_con_emoney_token_resta_tassata():
    df = _df(("2024-01-10", "BTC", "buy", 1.0, 100.0), *_swap("2025-02-10", "BTC", 1.0, "USDC", 1000.0, 1000.0))
    assert TaxCalculator("IT").get_tax_summary(df, 2025)["capital_gain"] == pytest.approx(900.0)


@pytest.mark.parametrize("paese,anno", [("DE", 2025), ("IT", 2022)])
def test_permuta_tassata_fuori_italia_e_prima_del_2023(paese, anno):
    df = _df((f"{anno}-01-10", "BTC", "buy", 1.0, 100.0), *_swap(f"{anno}-02-10", "BTC", 1.0, "ETH", 10.0, 5000.0))
    assert TaxCalculator(paese).get_tax_summary(df, anno)["capital_gain"] == pytest.approx(4900.0)


def test_permuta_con_un_lato_eliminato_e_storico_incompleto():
    acquisto = ("2024-01-10", "BTC", "buy", 1.0, 100.0)
    vendita, _ = _swap("2025-02-10", "BTC", 1.0, "ETH", 10.0, 1000.0)
    calc = TaxCalculator("IT")
    assert calc.get_tax_summary(_df(acquisto, vendita), 2025)["capital_gain"] == pytest.approx(900.0)

    s = calc.get_tax_summary(_df(*_swap("2025-02-10", "BTC", 1.0, "ETH", 10.0, 1000.0)), 2025)
    assert any("storico incompleto" in n and "BTC" in n for n in s["notes"])
