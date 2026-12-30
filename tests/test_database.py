"""Test per TransactionDatabase (pulizia, decimali EU/US, deduplica, indici e cancellazione)."""

import pandas as pd
import pytest

from data.database import TransactionDatabase


def test_database_normalizza_token_type_e_decimali_eu(tmp_path):
    db_path = tmp_path / "db.csv"
    raw = pd.DataFrame([
        {
            "Date (UTC+1:00)": "2025-01-10 10:00:00",
            "Token": " btc ",
            "Type": "BUY",
            "Amount": "1,25",
            "Price": "40.000,50",
            "Fee": "5,00",
            "Notes": "",
            "Original Currency": "eur",
            "Source ID": "a",
        },
        {
            "Date (UTC+1:00)": "2025-01-11 10:00:00",
            "Token": "eth",
            "Type": "Buy",
            "Amount": "2.5",
            "Price": "0",
            "Fee": "0",
            "Notes": "",
            "Original Currency": "USD",
            "Source ID": "b",
        },
    ])

    db = TransactionDatabase(str(db_path))
    added = db.add_transactions(raw)
    assert added == 2

    df = db.get_dataframe()
    # Ordinato decrescente per data: index 0 = 2025-01-11 (ETH), index 1 = 2025-01-10 (BTC)
    assert df.loc[0, "Token"] == "ETH"
    assert df.loc[0, "Type"] == "buy"
    assert "Earn/Staking/Airdrop" in df.loc[0, "Notes"]

    assert df.loc[1, "Token"] == "BTC"
    assert df.loc[1, "Type"] == "buy"
    assert df.loc[1, "Amount"] == pytest.approx(1.25)
    assert df.loc[1, "Price"] == pytest.approx(40000.50)
    assert df.loc[1, "Fee"] == pytest.approx(5.0)
    assert df.loc[1, "Original Currency"] == "EUR"


def test_add_transactions_deduplica_e_mantiene_indici_univoci_per_delete(tmp_path):
    db_path = tmp_path / "db.csv"
    db = TransactionDatabase(str(db_path))

    first = pd.DataFrame([
        ["2025-01-10 10:00:00", "BTC", "buy", 1.0, 50000.0, 0.0, "op1", "EUR", "a"],
        ["2025-01-15 10:00:00", "ETH", "buy", 2.0, 2500.0, 0.0, "op2", "EUR", "b"],
    ], columns=TransactionDatabase.DEFAULT_COLUMNS)
    assert db.add_transactions(first) == 2

    # Aggiunge una riga duplicata + una nuova: verifica che gli indici restino univoci 0..2
    second = pd.DataFrame([
        ["2025-01-10 10:00:00", "BTC", "buy", 1.0, 50000.0, 0.0, "op1", "EUR", "a"],  # duplicato
        ["2025-01-20 10:00:00", "SOL", "buy", 10.0, 150.0, 0.0, "op3", "EUR", "c"],
    ], columns=TransactionDatabase.DEFAULT_COLUMNS)
    assert db.add_transactions(second) == 1

    df = db.get_dataframe()
    assert len(df) == 3
    assert df.index.is_unique

    # Eliminare una sola riga deve rimuovere esattamente 1 riga, non altre per indici duplicati
    removed = db.delete_transactions([df.index[0]])
    assert removed == 1
    assert len(db.get_dataframe()) == 2


def test_validate_integrity_segnala_saldo_e_timestamp(tmp_path):
    db_path = tmp_path / "db2.csv"
    db = TransactionDatabase(str(db_path))

    rows = pd.DataFrame([
        ["2025-04-06 21:45:00", "GRAM", "buy", 10.0, 3.00, 0.0, "", "USD", "a"],
        ["2025-04-06 21:45:00", "GRAM", "buy", 10.0, 3.10, 0.0, "", "USD", "b"],
        ["2025-04-06 21:45:00", "GRAM", "sell", 25.0, 3.20, 0.0, "", "USD", "c"],
    ], columns=TransactionDatabase.DEFAULT_COLUMNS)
    assert db.add_transactions(rows) == 3

    anomalie = db.validate_integrity()
    assert any("Saldo finale negativo per GRAM" in a for a in anomalie)
    assert any("stesso timestamp per GRAM" in a for a in anomalie)


def test_database_illeggibile_non_riparte_vuoto(tmp_path):
    db_path = tmp_path / "db.csv"
    contenuto = 'Date (UTC+1:00),Token,Type,Amount,Price\n2025-01-01,"BTC,buy,1,1\n'
    db_path.write_text(contenuto, encoding="utf-8")

    with pytest.raises(ValueError, match="db.csv"):
        TransactionDatabase(str(db_path))
    assert db_path.read_text(encoding="utf-8") == contenuto
