"""
CSV Importer Module for CryptoAssistant
Handles importing transactions from various CSV formats (Binance, CoinMarketCap, Crypto.com, Nexo, ecc.).
"""

import os
import re
import pandas as pd
from typing import List, Optional


class CSVImporter:
    """
    Imports transactions from CSV files con formati diversi.
    Prova prima i parser dedicati per exchange noti (Crypto.com, Nexo),
    poi ricade sull'euristica generica per formati non riconosciuti.
    """

    # Mappings for column detection (parser generico)
    DATE_KEYWORDS = ["DATE", "DATA", "TIME"]
    TOKEN_KEYWORDS = ["TOKEN", "COIN", "ASSET", "CURRENCY TICKER"]
    TYPE_KEYWORDS = ["TYPE", "TIPO", "DIRECTION"]
    AMOUNT_KEYWORDS = ["AMOUNT", "QUANTIT", "QTA", "OPERATION AMOUNT"]
    PRICE_KEYWORDS = ["PRICE", "PREZZO", "VALORE", "VALUE", "COUNTER VALUE"]
    FEE_KEYWORDS = ["FEE", "COMMISSION"]
    NOTES_KEYWORDS = ["NOTE", "NOTES", "MEMO", "COMMENT"]

    FINAL_COLUMNS = [
        'Date (UTC+1:00)', 'Token', 'Type', 'Amount',
        'Price', 'Fee', 'Notes', 'Original Currency'
    ]

    # Firme (colonne obbligatorie) usate per riconoscere i formati noti
    CRYPTO_COM_SIGNATURE = {
        'Timestamp (UTC)', 'Transaction Description', 'Currency', 'Transaction Kind'
    }
    NEXO_SIGNATURE = {
        'Transaction', 'Type', 'Input Currency', 'Output Currency', 'USD Equivalent'
    }
    YOUHODLER_SIGNATURE = {
        'transaction_id', 'account_id', 'status', 'type', 'ticker',
        'amount_usd', 'amount_eur', 'created_at'
    }

    @classmethod
    def detect_column(cls, columns: List[str], keywords: List[str]) -> Optional[str]:
        """
        Detect a column by keywords in its name.
        """
        for col in columns:
            if any(keyword in col.upper() for keyword in keywords):
                return col
        return None

    @staticmethod
    def _parse_money(value) -> float:
        """Converte numeri o stringhe tipo '$1,264.09', '1.264,09 EUR', '5.11e-06' o '-' in float."""
        if pd.isna(value):
            return 0.0
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        s = str(value).strip()
        if s in ('', '-', 'nan', 'None'):
            return 0.0
        if re.fullmatch(r'[+-]?\d+(?:\.\d+)?[eE][+-]?\d+', s):
            try:
                return float(s)
            except ValueError:
                return 0.0
        s = re.sub(r'[^0-9.,\-]', '', s)
        if not s or s == '-':
            return 0.0
        if ',' in s and '.' in s:
            if s.rfind(',') > s.rfind('.'):
                s = s.replace('.', '').replace(',', '.')
            else:
                s = s.replace(',', '')
        elif ',' in s:
            if s.count(',') == 1:
                before, after = s.split(',', 1)
                if len(after) != 3 or before.lstrip('-') == '0':
                    s = s.replace(',', '.')
                else:
                    s = s.replace(',', '')
            else:
                s = s.replace(',', '')
        try:
            return float(s)
        except ValueError:
            return 0.0

    # Keyword (case-insensitive, match su sottostringa) che nella 'Transaction
    # Kind' di Crypto.com identificano una ricompensa/reddito accreditato
    # (staking, interessi, cashback, referral, campagne) anziche' un vero
    # trasferimento di fondi gia' posseduti (deposit, top up, transfer,
    # withdrawal, dust conversion): per queste il costo di carico e' zero,
    # l'intera plusvalenza si tassa alla vendita.
    REWARD_KEYWORDS = ('reward', 'cashback', 'interest', 'bonus', 'rebate', 'dividend')

    @classmethod
    def _parse_crypto_com(cls, df: pd.DataFrame) -> pd.DataFrame:
        """
        Parser dedicato per l'export 'Crypto Transactions Record' di Crypto.com.
        Gestisce i conversion/exchange (Currency -> To Currency) come due righe
        (sell + buy), tutti gli altri movimenti come singola riga in base al
        segno di 'Amount'. Il valore in USD arriva da 'Native Amount (in USD)'.
        Le ricompense (REWARD_KEYWORDS nella 'Transaction Kind') entrano a
        costo di carico zero; gli altri movimenti (deposit, transfer, dust
        conversion, ecc.) mantengono il controvalore reale come costo base.
        """
        rows = []
        for _, row in df.iterrows():
            amount = pd.to_numeric(row.get('Amount'), errors='coerce')
            if pd.isna(amount) or amount == 0:
                continue

            currency = str(row.get('Currency', '')).strip().upper()
            to_currency = row.get('To Currency')
            to_amount = pd.to_numeric(row.get('To Amount'), errors='coerce')
            native_usd = abs(cls._parse_money(row.get('Native Amount (in USD)')))

            date = row.get('Timestamp (UTC)')
            description = str(row.get('Transaction Description', '') or '')
            kind = str(row.get('Transaction Kind', '') or '')
            notes = f"{description} ({kind})".strip()
            is_reward = any(k in kind.lower() for k in cls.REWARD_KEYWORDS)

            has_second_leg = (
                pd.notna(to_currency) and str(to_currency).strip() != ''
                and str(to_currency).strip().upper() != currency
                and not pd.isna(to_amount) and to_amount != 0
            )

            if has_second_leg:
                qty_sell = abs(amount)
                price_sell = (native_usd / qty_sell) if qty_sell else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': currency, 'Type': 'sell',
                    'Amount': qty_sell, 'Price': price_sell, 'Fee': 0.0,
                    'Notes': notes, 'Original Currency': 'USD'
                })

                qty_buy = abs(to_amount)
                price_buy = (native_usd / qty_buy) if qty_buy else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': str(to_currency).strip().upper(), 'Type': 'buy',
                    'Amount': qty_buy, 'Price': price_buy, 'Fee': 0.0,
                    'Notes': notes, 'Original Currency': 'USD'
                })
            else:
                qty = abs(amount)
                tx_type = 'buy' if amount >= 0 else 'sell'
                price = 0.0 if is_reward else ((native_usd / qty) if qty else 0.0)
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': currency, 'Type': tx_type,
                    'Amount': qty, 'Price': price, 'Fee': 0.0,
                    'Notes': notes, 'Original Currency': 'USD'
                })

        return pd.DataFrame(rows, columns=cls.FINAL_COLUMNS)

    # Type che duplica un'altra riga di conversione dello stesso evento
    # (lato "exchange" interno di Nexo): stessa data, stessa valuta, stesso
    # controvalore USD della riga già generata da 'Deposit To Exchange'.
    # Va scartato per non contare due volte la stessa conversione.
    NEXO_DUPLICATE_TYPES = {'Exchange Deposited On'}

    @classmethod
    def _parse_nexo(cls, df: pd.DataFrame) -> pd.DataFrame:
        """
        Parser dedicato per l'export 'Transactions' di Nexo.
        Usa il segno di 'Input Amount' per buy/sell: i movimenti interni
        (lock/unlock, trasferimenti tra wallet Nexo) si compensano a somma
        zero, mentre interessi/top-up/withdrawal spostano davvero la quantità.
        Quando 'Input Currency' e 'Output Currency' differiscono (vere
        conversioni, es. Exchange) genera due righe (sell + buy), come per
        Crypto.com. Il valore arriva da 'USD Equivalent'.

        Nexo registra alcuni eventi (prestiti istantanei convertiti,
        liquidazioni, prelievi) sia come vera conversione sia come riga
        "eco" nella stessa valuta (Input Currency == Output Currency, es.
        'Manual Sell Order', 'Loan Withdrawal', 'Withdraw Exchanged', o un
        secondo 'Top up Crypto' per lo stesso importo): una riga di questo
        tipo viene scartata se un'altra riga, nello stesso minuto e con lo
        stesso controvalore USD, rappresenta già una vera conversione
        (valuta diversa) che coinvolge la stessa valuta. 'Exchange Deposited
        On' duplica invece una conversione già generata da 'Deposit To
        Exchange' e viene scartata per Type.
        """
        def _is_rejected(row) -> bool:
            return 'rejected' in str(row.get('Details', '') or '').lower()

        conversion_signatures = set()
        for _, row in df.iterrows():
            tx_kind = str(row.get('Type', '') or '')
            if tx_kind in cls.NEXO_DUPLICATE_TYPES or _is_rejected(row):
                continue
            in_tok = str(row.get('Input Currency', '') or '').strip()
            out_tok = str(row.get('Output Currency', '') or '').strip()
            if out_tok in ('', '-') or out_tok == in_tok:
                continue
            date_str = str(row.get('Date / Time (UTC)', ''))[:16]  # arrotonda al minuto
            usd_str = str(row.get('USD Equivalent', ''))
            conversion_signatures.add((date_str, in_tok, usd_str))
            conversion_signatures.add((date_str, out_tok, usd_str))

        rows = []
        for _, row in df.iterrows():
            tx_kind = str(row.get('Type', '') or '')
            if tx_kind in cls.NEXO_DUPLICATE_TYPES:
                continue

            # Una transazione rifiutata (fallita) non ha mai spostato fondi
            # davvero: va esclusa, non solo dedotta come "eco" di un'altra riga.
            if _is_rejected(row):
                continue

            in_amount = pd.to_numeric(row.get('Input Amount'), errors='coerce')
            if pd.isna(in_amount) or in_amount == 0:
                continue

            in_token = str(row.get('Input Currency', '') or '').strip().upper()
            out_token = str(row.get('Output Currency', '') or '').strip().upper()
            if out_token == '-':
                out_token = ''

            if out_token == in_token:
                date_str = str(row.get('Date / Time (UTC)', ''))[:16]
                usd_str = str(row.get('USD Equivalent', ''))
                if (date_str, in_token, usd_str) in conversion_signatures:
                    continue

            out_amount = pd.to_numeric(row.get('Output Amount'), errors='coerce')
            usd_value = abs(cls._parse_money(row.get('USD Equivalent')))
            fee = abs(cls._parse_money(row.get('Fee')))
            fee_currency = str(row.get('Fee Currency', '') or '').strip().upper()
            if fee_currency == '-':
                fee_currency = ''

            details = str(row.get('Details', '') or row.get('normalizedDisplayDetails', '') or '')
            notes = f"{tx_kind} - {details}".strip(' -')
            date = row.get('Date / Time (UTC)')

            is_conversion = (
                out_token != '' and out_token != in_token and not pd.isna(out_amount) and out_amount != 0
            )

            if is_conversion:
                qty_sell = abs(in_amount)
                price_sell = (usd_value / qty_sell) if qty_sell else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': in_token, 'Type': 'sell',
                    'Amount': qty_sell, 'Price': price_sell,
                    'Fee': fee if fee_currency == in_token else 0.0,
                    'Notes': notes, 'Original Currency': 'USD'
                })

                qty_buy = abs(out_amount)
                price_buy = (usd_value / qty_buy) if qty_buy else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': out_token, 'Type': 'buy',
                    'Amount': qty_buy, 'Price': price_buy,
                    'Fee': fee if fee_currency == out_token else 0.0,
                    'Notes': notes, 'Original Currency': 'USD'
                })
            else:
                token = in_token or out_token
                qty = abs(in_amount)
                tx_type = 'buy' if in_amount >= 0 else 'sell'
                is_reward = any(k in tx_kind.lower() for k in cls.REWARD_KEYWORDS)
                price = 0.0 if is_reward else ((usd_value / qty) if qty else 0.0)
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': token,
                    'Type': tx_type, 'Amount': qty, 'Price': price, 'Fee': fee,
                    'Notes': notes, 'Original Currency': 'USD'
                })

        return pd.DataFrame(rows, columns=cls.FINAL_COLUMNS)

    YOUHODLER_EXCLUDED_TYPES = {'BURNT'}

    @classmethod
    def _parse_youhodler(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Parser dedicato per l'export CSV di YouHodler."""
        rows = []
        for _, row in df.iterrows():
            if str(row.get('status', '')).strip().upper() != 'SUCCESS':
                continue

            tx_type = str(row.get('type', '')).strip().upper()
            if tx_type in cls.YOUHODLER_EXCLUDED_TYPES:
                continue

            amount = pd.to_numeric(row.get('amount'), errors='coerce')
            if pd.isna(amount) or amount == 0:
                continue

            ticker = str(row.get('ticker', '')).strip().upper()
            amount_usd = abs(cls._parse_money(row.get('amount_usd')))
            fee = abs(cls._parse_money(row.get('fee')))
            date = row.get('created_at')
            notes = tx_type

            conversion_ticker = row.get('conversion_ticker')
            conversion_amount = pd.to_numeric(row.get('conversion_amount'), errors='coerce')
            is_exchange = (
                tx_type == 'EXCHANGE' and pd.notna(conversion_ticker)
                and str(conversion_ticker).strip() != '' and not pd.isna(conversion_amount)
                and conversion_amount != 0
            )

            if is_exchange:
                qty_sell = abs(amount)
                price_sell = (amount_usd / qty_sell) if qty_sell else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': ticker, 'Type': 'sell',
                    'Amount': qty_sell, 'Price': price_sell, 'Fee': fee,
                    'Notes': notes, 'Original Currency': 'USD'
                })
                qty_buy = abs(conversion_amount)
                price_buy = (amount_usd / qty_buy) if qty_buy else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': str(conversion_ticker).strip().upper(),
                    'Type': 'buy', 'Amount': qty_buy, 'Price': price_buy, 'Fee': 0.0,
                    'Notes': notes, 'Original Currency': 'USD'
                })
                continue

            if tx_type in ('MINER_CLAIM_BLOCK', 'SAVING_EARN', 'REWARD_EARN'):
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': ticker, 'Type': 'buy',
                    'Amount': abs(amount), 'Price': 0.0, 'Fee': fee,
                    'Notes': notes, 'Original Currency': 'USD'
                })
                continue

            if tx_type in ('HOLD', 'UNHOLD'):
                qty = abs(amount)
                price = (amount_usd / qty) if qty else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': ticker,
                    'Type': 'sell' if tx_type == 'HOLD' else 'buy',
                    'Amount': qty, 'Price': price, 'Fee': fee,
                    'Notes': notes, 'Original Currency': 'USD'
                })
                continue

            if tx_type in ('DEPOSIT', 'WITHDRAWAL', 'BUY', 'SELL'):
                qty = abs(amount)
                price = (amount_usd / qty) if qty else 0.0
                rows.append({
                    'Date (UTC+1:00)': date, 'Token': ticker,
                    'Type': 'buy' if tx_type in ('DEPOSIT', 'BUY') else 'sell',
                    'Amount': qty, 'Price': price, 'Fee': fee,
                    'Notes': notes, 'Original Currency': 'USD'
                })
                continue

        return pd.DataFrame(rows, columns=cls.FINAL_COLUMNS)

    @classmethod
    def _parse_generic(cls, df: pd.DataFrame, file_path: str) -> Optional[pd.DataFrame]:
        """Euristica generica basata su keyword, usata come fallback."""
        if df.empty or len(df.columns) <= 1:
            return None

        col_data = cls.detect_column(df.columns, cls.DATE_KEYWORDS)
        col_token = cls.detect_column(df.columns, cls.TOKEN_KEYWORDS)
        col_type = cls.detect_column(df.columns, cls.TYPE_KEYWORDS)
        col_amount = cls.detect_column(df.columns, cls.AMOUNT_KEYWORDS)
        col_price = cls.detect_column(df.columns, cls.PRICE_KEYWORDS)
        col_fee = cls.detect_column(df.columns, cls.FEE_KEYWORDS)
        col_notes = cls.detect_column(df.columns, cls.NOTES_KEYWORDS)

        rename_dict = {}
        if col_data:
            rename_dict[col_data] = 'Date (UTC+1:00)'
        if col_token:
            rename_dict[col_token] = 'Token'
        if col_type:
            rename_dict[col_type] = 'Type'
        if col_amount:
            rename_dict[col_amount] = 'Amount'
        if col_price:
            rename_dict[col_price] = 'Price'
        if col_fee:
            rename_dict[col_fee] = 'Fee'
        if col_notes:
            rename_dict[col_notes] = 'Notes'

        detected_currency = 'EUR'
        if col_price and 'USD' in col_price.upper():
            detected_currency = 'USD'

        col_fee_currency = cls.detect_column(df.columns, ["FEE CURRENCY", "FEE_CURRENCY", "VALUTA FEE"])
        raw_fee_currency = df[col_fee_currency] if col_fee_currency else None
        col_orig_currency = cls.detect_column(df.columns, ["ORIGINAL CURRENCY", "VALUTA ORIGINALE"])
        raw_orig_currency = df[col_orig_currency] if col_orig_currency else None
        col_wallet = cls.detect_column(df.columns, ["WALLET", "EXCHANGE", "PIATTAFORMA"])
        raw_wallet = df[col_wallet] if col_wallet else None

        df = df.rename(columns=rename_dict).copy()

        if 'Token' not in df.columns:
            df['Token'] = os.path.basename(file_path).split('.')[0].upper()
        if 'Price' not in df.columns:
            df['Price'] = 0.0
        if 'Fee' not in df.columns:
            df['Fee'] = 0.0
        if 'Notes' not in df.columns:
            df['Notes'] = ""

        if raw_orig_currency is not None:
            df['Original Currency'] = (
                raw_orig_currency.fillna("").astype(str).str.strip().str.upper()
                .replace("", detected_currency)
            )
        else:
            df['Original Currency'] = detected_currency

        if raw_fee_currency is not None:
            df['Fee Currency'] = (
                raw_fee_currency.fillna("").astype(str).str.strip().str.upper()
                .replace("", detected_currency)
            )
        else:
            df['Fee Currency'] = detected_currency

        if raw_wallet is not None:
            df['Wallet'] = raw_wallet.fillna("").astype(str).str.strip()
        else:
            base_name = os.path.splitext(os.path.basename(file_path))[0]
            df['Wallet'] = re.sub(r'_with_transaction_history$', '', base_name, flags=re.IGNORECASE).strip()

        for col in ['Amount', 'Price', 'Fee']:
            if col in df.columns:
                df[col] = df[col].map(cls._parse_money)

        df['Notes'] = df['Notes'].fillna("").astype(str)

        if 'Type' in df.columns:
            df['Type'] = df['Type'].astype(str).str.lower()
            df['Type'] = df['Type'].apply(
                lambda x: 'buy' if 'in' in x or 'buy' in x or 'receive' in x
                else ('sell' if 'out' in x or 'sell' in x or 'send' in x else 'unknown')
            )
        else:
            df['Type'] = df['Amount'].apply(lambda x: 'sell' if x < 0 else 'buy')
            df['Amount'] = df['Amount'].abs()

        for col in cls.FINAL_COLUMNS:
            if col not in df.columns:
                df[col] = "" if col == 'Notes' else 0

        return df[cls.FINAL_COLUMNS + ['Fee Currency', 'Wallet']]

    @classmethod
    def _read_csv_flexible(cls, file_path: str) -> Optional[pd.DataFrame]:
        """Legge un CSV provando separatori ed encoding piu' comuni."""
        for encoding in ('utf-8-sig', 'utf-8', 'latin-1'):
            for sep in (',', ';', '\t'):
                try:
                    df = pd.read_csv(file_path, sep=sep, encoding=encoding)
                    if not df.empty and len(df.columns) > 1:
                        return df
                except Exception:
                    continue
        return None

    @classmethod
    def import_from_csv(cls, file_paths: List[str]) -> List[pd.DataFrame]:
        """
        Import transactions from multiple CSV files.

        Args:
            file_paths (List[str]): List of CSV file paths.

        Returns:
            List[pd.DataFrame]: List of cleaned DataFrames (one per file).
        """
        dfs = []
        for file_path in file_paths:
            try:
                df = cls._read_csv_flexible(file_path)
                if df is None:
                    continue

                df.columns = [c.strip() for c in df.columns]
                columns_set = set(df.columns)

                if cls.CRYPTO_COM_SIGNATURE.issubset(columns_set):
                    parsed = cls._parse_crypto_com(df)
                elif cls.NEXO_SIGNATURE.issubset(columns_set):
                    parsed = cls._parse_nexo(df)
                elif cls.YOUHODLER_SIGNATURE.issubset(columns_set):
                    parsed = cls._parse_youhodler(df)
                else:
                    parsed = cls._parse_generic(df, file_path)

                if parsed is not None and not parsed.empty:
                    dfs.append(parsed)

            except Exception as e:
                print(f"Errore importazione {file_path}: {e}")

        return dfs
