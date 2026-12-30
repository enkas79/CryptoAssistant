"""Regressioni sull'importazione: date e decimali italiani, trasferimenti, fiat, fuso, duplicati."""

import pandas as pd
import pytest

from data.database import TransactionDatabase
from data.importer import CSVImporter
from utils.dates import parse_dates_safe
from utils.reprice import rivaluta_transazioni

D = "Date (UTC+1:00)"
CDC = ("Timestamp (UTC),Transaction Description,Currency,Amount,To Currency,To Amount,"
       "Native Amount (in USD),Transaction Kind\n")
NEXO = ("Transaction,Type,Input Currency,Input Amount,Output Currency,Output Amount,"
        "USD Equivalent,Fee,Fee Currency,Details,Date / Time (UTC)\n")
YH = ("transaction_id,account_id,status,type,ticker,amount,amount_usd,amount_eur,"
      "fee,conversion_ticker,conversion_amount,created_at\n")


def _importa(tmp_path, testo, nome="x.csv"):
    f = tmp_path / nome
    f.write_text(testo, encoding="utf-8")
    dfs = CSVImporter.import_from_csv([str(f)])
    return dfs[0] if dfs else pd.DataFrame()


def test_date_italiane_iso_e_con_fuso():
    out = parse_dates_safe(pd.Series(
        ["05/03/2025", "20/03/2025 10:30", "2025-03-05", "2025-03-05T10:00:00Z", "boh", None]
    ))
    assert list(out[:4]) == [pd.Timestamp("2025-03-05"), pd.Timestamp("2025-03-20 10:30"),
                             pd.Timestamp("2025-03-05"), pd.Timestamp("2025-03-05 10:00")]
    assert out[4:].isna().all()


def test_csv_italiano_tipi_e_decimali(tmp_path):
    df = _importa(tmp_path,
                  "Data;Token;Tipo;Quantita;Prezzo\n"
                  "05/03/2025;BTC;Acquisto;1,500;1.500\n"
                  "06/03/2025;BTC;Vendita;-0,5;2.100,50\n"
                  "07/03/2025;BTC;Deposito;1;0\n"
                  "08/03/2025;BTC;Prelievo;1;0\n"
                  "09/03/2025;BTC;Boh;1;0\n")
    assert list(df["Type"]) == ["buy", "sell", "transfer_in", "transfer_out", "unknown"]
    assert list(df["Amount"]) == [1.5, 0.5, 1.0, 1.0, 1.0]
    assert list(df["Price"][:2]) == [1500.0, 2100.5]


@pytest.mark.parametrize("testo,atteso", [
    ("transfer_in", "transfer_in"), ("Transfer Out", "transfer_out"), ("Transfer", "unknown"),
    ("trading sell", "sell"), ("BUY", "buy"), ("Staking reward", "buy"), ("Send", "sell"),
])
def test_tipi_generici(testo, atteso):
    assert CSVImporter._generic_type(testo) == atteso


def test_tipologie_crypto_com(tmp_path):
    kinds = ["crypto_deposit", "crypto_earn_program_created", "lockup_unlock",
             "supercharger_reward_to_app_credited", "crypto_purchase", "dust_conversion_credited"]
    df = _importa(tmp_path, CDC + "".join(f"2025-01-10 10:00:00,x,CRO,1,,,10,{k}\n" for k in kinds))
    assert list(df["Type"]) == ["transfer_in"] * 3 + ["buy"] * 3
    assert df.loc[3, "Price"] == 0
    assert list(df["Notes"].str.contains(CSVImporter.VERIFY_TAG, regex=False)) == [False] * 5 + [True]


def test_nexo_trasferimenti_e_tipologie_da_verificare(tmp_path):
    df = _importa(tmp_path, NEXO + "".join(
        f"T{i},{t},BTC,{q},BTC,{q},$100.0{i},0,-,ok,2025-01-1{i} 10:00:00\n"
        for i, (t, q) in enumerate([("Deposit", 1), ("Withdrawal", -1), ("Loan Withdrawal", -1)])
    ))
    assert list(df["Type"]) == ["transfer_in", "transfer_out", "sell"]
    assert CSVImporter.VERIFY_TAG in df.loc[2, "Notes"]


def test_fiat_esclusa_e_non_forma_uno_swap(tmp_path):
    df = _importa(tmp_path, YH +
                  "1,a,SUCCESS,DEPOSIT,eur,10000,10400,10000,0,,,2025-01-05 10:00:00\n"
                  "2,a,SUCCESS,EXCHANGE,eur,10000,11700,10000,0,btc,0.1,2025-08-05 10:00:00\n"
                  "3,a,SUCCESS,EXCHANGE,btc,0.1,12000,10000,0,eth,3,2025-08-06 10:00:00\n")
    assert list(df["Token"]) == ["BTC", "BTC", "ETH"]
    assert df.loc[0, "Swap ID"] == ""
    assert df.loc[1, "Swap ID"] == df.loc[2, "Swap ID"] != ""


def test_utc_di_fine_anno_cade_nell_anno_italiano(tmp_path):
    df = _importa(tmp_path, CDC + "2025-12-31 23:30:00,Buy,BTC,1,,,100,crypto_purchase\n")
    assert df.loc[0, D] == pd.Timestamp("2026-01-01 00:30")


def test_reimport_dopo_ricalcolo_non_duplica_e_le_operazioni_gemelle_restano(tmp_path):
    riga = "2025-01-10 10:00:00,Stk,CRO,100,,,10,crypto_earn_interest_paid\n"
    percorso = str(tmp_path / "db.csv")
    db = TransactionDatabase(percorso)
    assert db.add_transactions(_importa(tmp_path, CDC + riga * 2)) == 2

    db.df, _ = rivaluta_transazioni(db.df, lambda s, g: 1.0)
    assert db.save()
    db = TransactionDatabase(percorso)

    # Stesso export, piu' lungo e con un'altra riga che cambia i tipi dedotti da pandas.
    nuovo = CDC + "2025-02-10 10:00:00,Buy,ETH,0.5,,,100.5,crypto_purchase\n" + riga * 2
    assert db.add_transactions(_importa(tmp_path, nuovo)) == 1
    assert len(db.df) == 3
    assert list(db.df.loc[db.df["Token"] == "CRO", "Price"]) == [1.0, 1.0]


def test_vecchio_formato_blocca_import_e_si_archivia(tmp_path):
    f = tmp_path / "db.csv"
    f.write_text(f"{D},Token,Type,Amount,Price\n2025-01-01,BTC,buy,1,1\n", encoding="utf-8")
    db = TransactionDatabase(str(f))
    assert db.is_legacy
    nuovo = _importa(tmp_path, CDC + "2025-01-10 10:00:00,Buy,BTC,1,,,100,crypto_purchase\n")
    with pytest.raises(ValueError):
        db.add_transactions(nuovo)

    archivio = db.archive_and_clear()
    assert not f.exists() and "BTC,buy" in open(archivio, encoding="utf-8").read()
    assert db.add_transactions(nuovo) == 1 and not db.is_legacy


def test_validate_segnala_righe_escluse_e_storico_mancante(tmp_path):
    db = TransactionDatabase(str(tmp_path / "db.csv"))
    db.add_transactions(_importa(tmp_path,
                                 "Data;Token;Tipo;Quantita;Prezzo\n"
                                 "xx;BTC;Acquisto;1;1\n05/03/2025;ETH;Boh;1;1\n05/03/2025;SOL;Deposito;1;1\n"))
    testo = "\n".join(db.validate_integrity())
    assert "tipo non riconosciuto" in testo and "senza data" in testo and "SOL: depositati" in testo


def test_colonna_operazione_con_premi_e_commissioni(tmp_path):
    df = _importa(tmp_path,
                  "data;token;operazione;quantita;importo_eur;prezzo_unitario_eur\n"
                  "2025-01-01;BTC;acquisto;0,5;20000,00;40000,000000\n"
                  "2025-01-02;BTC;premio;0,01;0,00;\n"
                  "2025-01-03;BTC;commissione in moneta;0,002;0,00;\n"
                  "2025-01-04;BTC;vendita;0,1;5000,00;50000,000000\n")
    assert list(df["Type"]) == ["buy", "buy", "sell", "sell"]
    assert list(df["Price"]) == [40000.0, 0.0, 0.0, 50000.0]


def test_senza_tipo_ne_segni_le_righe_vanno_verificate(tmp_path):
    df = _importa(tmp_path, "Data;Token;Quantita;Prezzo\n2025-01-01;BTC;1;10\n")
    assert CSVImporter.VERIFY_TAG in df.loc[0, "Notes"]
