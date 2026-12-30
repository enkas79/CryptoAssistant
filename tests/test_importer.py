"""Test per CSVImporter (Crypto.com, Nexo, YouHodler, generico, _parse_money)."""

import pytest

from data.importer import CSVImporter


def test_parse_money_gestisce_formati_us_eu_e_valori_vuoti():
    assert CSVImporter._parse_money("$1,264.09") == pytest.approx(1264.09)
    assert CSVImporter._parse_money("1.264,09 EUR") == pytest.approx(1264.09)
    assert CSVImporter._parse_money("12,50") == pytest.approx(12.50)
    assert CSVImporter._parse_money("0,0045") == pytest.approx(0.0045)
    assert CSVImporter._parse_money("-") == pytest.approx(0.0)
    assert CSVImporter._parse_money(None) == pytest.approx(0.0)


def test_import_crypto_com_conversioni_reward_e_prelievi_negativi(tmp_path):
    csv_file = tmp_path / "cdc.csv"
    csv_file.write_text(
        "Timestamp (UTC),Transaction Description,Currency,Amount,To Currency,To Amount,"
        "Native Amount (in USD),Transaction Kind\n"
        "2025-01-10 10:00:00,Buy BTC,BTC,0.5,,,25000.00,crypto_purchase\n"
        "2025-02-01 12:00:00,Swap,ETH,-2.0,BTC,0.1,5000.00,crypto_exchange\n"
        "2025-03-01 08:00:00,Staking,CRO,100.0,,,10.00,crypto_earn_interest_paid\n"
        "2025-04-01 09:00:00,Withdraw,BTC,-0.2,,,-12000.00,crypto_withdrawal\n",
        encoding="utf-8",
    )

    dfs = CSVImporter.import_from_csv([str(csv_file)])
    assert len(dfs) == 1
    df = dfs[0]

    # Riga 0: acquisto normale
    assert df.loc[0, "Token"] == "BTC"
    assert df.loc[0, "Type"] == "buy"
    assert df.loc[0, "Price"] == pytest.approx(50000.0)

    # Righe 1-2: swap ETH -> BTC (sell + buy)
    assert df.loc[1, "Token"] == "ETH" and df.loc[1, "Type"] == "sell"
    assert df.loc[1, "Price"] == pytest.approx(2500.0)
    assert df.loc[2, "Token"] == "BTC" and df.loc[2, "Type"] == "buy"
    assert df.loc[2, "Price"] == pytest.approx(50000.0)

    # Riga 3: reward -> prezzo di carico 0
    assert df.loc[3, "Token"] == "CRO"
    assert df.loc[3, "Price"] == pytest.approx(0.0)

    # Riga 4: withdrawal -> trasferimento, non vendita; Price positivo (abs)
    assert df.loc[4, "Token"] == "BTC" and df.loc[4, "Type"] == "transfer_out"
    assert df.loc[4, "Price"] == pytest.approx(60000.0)


def test_import_nexo_scarta_righe_eco_e_rejected(tmp_path):
    csv_file = tmp_path / "nexo.csv"
    csv_file.write_text(
        "Transaction,Type,Input Currency,Input Amount,Output Currency,Output Amount,"
        "USD Equivalent,Fee,Fee Currency,Details,Date / Time (UTC)\n"
        "TX1,Exchange,ETH,-1.0,BTC,0.05,$3000.00,0,-,Approved,2025-02-10 14:20:00\n"
        "TX2,Manual Sell Order,ETH,-1.0,ETH,-1.0,$3000.00,0,-,Approved,2025-02-10 14:20:15\n"
        "TX3,Exchange Deposited On,BTC,0.05,BTC,0.05,$3000.00,0,-,Approved,2025-02-10 14:20:00\n"
        "TX4,Deposit,BTC,0.5,BTC,0.5,$25000.00,0,-,Rejected,2025-02-11 09:00:00\n"
        "TX5,Interest,NEXO,10.0,NEXO,10.0,$12.00,0,-,Approved,2025-02-12 07:00:00\n",
        encoding="utf-8",
    )

    dfs = CSVImporter.import_from_csv([str(csv_file)])
    assert len(dfs) == 1
    df = dfs[0]

    # TX1 -> 2 righe (sell ETH, buy BTC); TX2 eco scartata; TX3 duplicato scartato; TX4 rejected scartata; TX5 -> buy NEXO a prezzo 0
    assert len(df) == 3
    assert list(df["Token"]) == ["ETH", "BTC", "NEXO"]
    assert list(df["Type"]) == ["sell", "buy", "buy"]
    assert df.loc[2, "Price"] == pytest.approx(0.0)


def test_import_youhodler_gestisce_buy_sell_exchange_hold_e_burnt(tmp_path):
    csv_file = tmp_path / "yh.csv"
    csv_file.write_text(
        "transaction_id,account_id,status,type,ticker,amount,amount_usd,amount_eur,"
        "fee,conversion_ticker,conversion_amount,created_at\n"
        "1,a,SUCCESS,BUY,btc,0.1,5000,4500,5,,,2025-01-05 10:00:00\n"
        "2,a,SUCCESS,SELL,btc,0.05,3000,2700,3,,,2025-01-06 10:00:00\n"
        "3,a,SUCCESS,EXCHANGE,usdt,1000,1000,900,0,eth,0.4,2025-01-07 10:00:00\n"
        "4,a,SUCCESS,BURNT,usdt,10,10,9,0,,,2025-01-08 10:00:00\n"
        "5,a,FAILED,BUY,eth,1,2000,1800,0,,,2025-01-09 10:00:00\n",
        encoding="utf-8",
    )

    dfs = CSVImporter.import_from_csv([str(csv_file)])
    assert len(dfs) == 1
    df = dfs[0]

    assert len(df) == 4  # BUY + SELL + 2 gambe EXCHANGE; BURNT e FAILED esclusi
    assert list(df["Token"]) == ["BTC", "BTC", "USDT", "ETH"]
    assert list(df["Type"]) == ["buy", "sell", "sell", "buy"]
    assert df.loc[0, "Price"] == pytest.approx(50000.0)
    assert df.loc[1, "Price"] == pytest.approx(60000.0)


def test_import_generico_con_separatore_punto_e_virgola_e_bom(tmp_path):
    csv_file = tmp_path / "generico.csv"
    csv_file.write_text(
        "\ufeffData;Token;Tipo;Quantita;Prezzo;Fee;Note\n"
        "2025-03-10;eth;BUY;1,5;2.100,50;2,50;Acquisto diretto\n",
        encoding="utf-8",
    )

    dfs = CSVImporter.import_from_csv([str(csv_file)])
    assert len(dfs) == 1
    df = dfs[0]
    assert df.loc[0, "Token"] == "eth"
    assert df.loc[0, "Type"] == "buy"
    assert df.loc[0, "Amount"] == pytest.approx(1.5)
    assert df.loc[0, "Price"] == pytest.approx(2100.50)
    assert df.loc[0, "Fee"] == pytest.approx(2.50)


def test_parse_money_notazione_scientifica_e_piccoli_decimali(tmp_path):
    assert CSVImporter._parse_money("5.11e-06") == pytest.approx(0.00000511)
    assert CSVImporter._parse_money(5.11e-06) == pytest.approx(0.00000511)

    csv_file = tmp_path / "dust.csv"
    csv_file.write_text(
        "Date (UTC+1:00),Token,Type,Price (USD),Amount,Fee,Notes\n"
        "2025-03-05 17:15:00,BTC,sell,93186.97,0.00000511,--,dust\n",
        encoding="utf-8",
    )
    dfs = CSVImporter.import_from_csv([str(csv_file)])
    assert len(dfs) == 1
    assert dfs[0].loc[0, "Amount"] == pytest.approx(0.00000511)


def test_import_preserva_fee_currency_e_wallet(tmp_path):
    from utils.calculations import _fee_rate

    csv_file = tmp_path / "MyTonWallet_with_transaction_history.csv"
    csv_file.write_text(
        "Date (UTC+1:00),Token,Type,Price (USD),Amount,Fee,Fee Currency,Notes\n"
        "2026-09-05 22:15:00,TRX,sell,0.3546,1847.85,0.8,EUR,Venduto su Bitvavo\n",
        encoding="utf-8",
    )
    dfs = CSVImporter.import_from_csv([str(csv_file)])
    assert len(dfs) == 1
    row = dfs[0].iloc[0]
    assert row["Fee Currency"] == "EUR"
    assert row["Wallet"] == "MyTonWallet"
    assert _fee_rate(row, "EUR", 0.90) == pytest.approx(1.0)
    assert _fee_rate(row, "USD", 0.90) == pytest.approx(1.0 / 0.90)
