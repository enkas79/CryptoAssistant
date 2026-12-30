"""
Database Module for CryptoAssistant
Handles loading, saving, and cleaning transaction data from CSV.
"""

import os
import pandas as pd
from datetime import datetime
from typing import Optional
from .models import Transaction, CurrentData
from utils.dates import parse_dates_safe


def _parse_numeric_series(series: pd.Series) -> pd.Series:
    """Converte una serie numerica gestendo sia separatori US (1,234.56) che EU (12,50)."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors='coerce').fillna(0).round(8)

    def _conv(val):
        if pd.isna(val):
            return 0.0
        s = str(val).strip()
        if s in ('', '-', 'nan', 'None'):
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

    return series.map(_conv).round(8)


class TransactionDatabase:
    """
    Manages transaction data stored in a CSV file.
    """
    
    DEFAULT_COLUMNS = [
        'Date (UTC+1:00)', 'Token', 'Type', 'Amount', 
        'Price', 'Fee', 'Notes', 'Original Currency'
    ]
    
    def __init__(self, db_file: str = "data_history.csv"):
        """
        Initialize the database with a CSV file path.
        
        Args:
            db_file (str): Path to the CSV file.
        """
        self.db_file = db_file
        self.df = self._load_existing_database()
    
    def _load_existing_database(self) -> Optional[pd.DataFrame]:
        """Load existing database from CSV file."""
        if os.path.exists(self.db_file):
            try:
                return self._clean_dataframe(pd.read_csv(self.db_file))
            except Exception as e:
                # Non ripartire da vuoto: il salvataggio successivo sovrascriverebbe il file.
                raise ValueError(f"Database illeggibile: {self.db_file}\n{e}") from e
        return None
    
    def _clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Clean and normalize the DataFrame.
        
        Args:
            df (pd.DataFrame): Raw DataFrame from CSV.
        
        Returns:
            pd.DataFrame: Cleaned DataFrame.
        """
        # Rename columns for compatibility
        rename_map = {
            'Price (USD)': 'Price',
            'Total value (USD)': 'Total value'
        }
        df = df.rename(columns=rename_map).copy()
        
        # Add missing columns
        if 'Price' not in df.columns:
            df['Price'] = 0.0
        if 'Fee' not in df.columns:
            df['Fee'] = 0.0
        if 'Date (UTC+1:00)' in df.columns:
            df['Date (UTC+1:00)'] = parse_dates_safe(df['Date (UTC+1:00)'])
        if 'Token' in df.columns:
            df['Token'] = df['Token'].fillna("").astype(str).str.strip().str.upper()
        if 'Type' in df.columns:
            df['Type'] = df['Type'].fillna("").astype(str).str.strip().str.lower()
        if 'Original Currency' not in df.columns:
            df['Original Currency'] = 'EUR'
        else:
            df['Original Currency'] = df['Original Currency'].fillna('EUR').astype(str).str.strip().str.upper()
        if 'Fee Currency' in df.columns:
            df['Fee Currency'] = df['Fee Currency'].fillna('').astype(str).str.strip().str.upper()
        if 'Wallet' in df.columns:
            df['Wallet'] = df['Wallet'].fillna('').astype(str).str.strip()
        if 'Notes' not in df.columns:
            df['Notes'] = ""
        
        # Clean numeric columns
        for col in ('Amount', 'Price', 'Fee'):
            if col in df.columns:
                df[col] = _parse_numeric_series(df[col])
        
        df['Notes'] = df['Notes'].fillna("").astype(str)
        
        # Auto-tagging for Earn/Staking/Airdrop
        def auto_tag_zero_cost(row):
            if str(row.get('Type', '')).lower() == 'buy' and float(row.get('Price', 0)) == 0:
                current_note = str(row['Notes'])
                tag = "Earn/Staking/Airdrop"
                if tag not in current_note:
                    return (current_note + " " + tag).strip()
            return row['Notes']
        
        df['Notes'] = df.apply(auto_tag_zero_cost, axis=1)
        return df.reset_index(drop=True)
    
    def save(self) -> bool:
        """Save the current DataFrame to CSV."""
        if self.df is not None:
            try:
                tmp = f"{self.db_file}.tmp"
                self.df.to_csv(tmp, index=False)
                os.replace(tmp, self.db_file)
                return True
            except Exception as e:
                print(f"Errore salvataggio database: {e}")
                return False
        return False
    
    def add_transactions(self, new_df: pd.DataFrame) -> int:
        """
        Add new transactions to the database.
        
        Args:
            new_df (pd.DataFrame): New transactions to add.
        
        Returns:
            int: Number of rows added.
        """
        new_df = self._clean_dataframe(new_df)

        if self.df is None:
            self.df = new_df.sort_values(
                by='Date (UTC+1:00)', ascending=False, kind='stable'
            ).reset_index(drop=True)
            return len(self.df)

        # Combine and remove duplicates with fresh unique indices
        combined = pd.concat([self.df, new_df], ignore_index=True).drop_duplicates(
            subset=['Date (UTC+1:00)', 'Token', 'Type', 'Amount', 'Price', 'Notes'],
            keep='first'
        )
        
        rows_added = len(combined) - len(self.df)
        self.df = combined
        
        # Sort by date (newest first)
        if 'Date (UTC+1:00)' in self.df.columns:
            self.df = self.df.sort_values(
                by='Date (UTC+1:00)', ascending=False, kind='stable'
            )
        self.df = self.df.reset_index(drop=True)
        
        return rows_added
    
    def get_dataframe(self) -> Optional[pd.DataFrame]:
        """Get the current DataFrame."""
        return self.df

    def clear_all(self) -> bool:
        """Rimuove tutte le transazioni e cancella il file su disco."""
        self.df = None
        if os.path.exists(self.db_file):
            try:
                os.remove(self.db_file)
            except OSError as e:
                print(f"Errore rimozione database: {e}")
                return False
        return True
    
    def delete_transactions(self, indices: list) -> int:
        """
        Rimuove le transazioni indicate (per errori nel CSV importato).

        Args:
            indices (list): Indici del DataFrame interno da rimuovere.

        Returns:
            int: Numero di righe effettivamente rimosse.
        """
        if self.df is None or self.df.empty:
            return 0
        indici_validi = self.df.index.intersection(indices)
        if len(indici_validi) == 0:
            return 0
        self.df = self.df.drop(index=indici_validi)
        return len(indici_validi)

    def get_tokens(self) -> list:
        """Get list of unique tokens in the database."""
        if self.df is not None and not self.df.empty:
            return sorted(self.df['Token'].astype(str).unique())
        return []
    
    def get_transactions_for_token(self, token: str) -> pd.DataFrame:
        """Get all transactions for a specific token."""
        if self.df is not None:
            return self.df[self.df['Token'] == token]
        return pd.DataFrame()

    def validate_integrity(self) -> list:
        """Controlla anomalie nei dati importati (saldi negativi, buy/sell stesso timestamp)."""
        if self.df is None or self.df.empty:
            return []

        warnings = []
        df = self.df.copy()
        df['Date (UTC+1:00)'] = parse_dates_safe(df['Date (UTC+1:00)'])

        for token in sorted(df['Token'].astype(str).unique()):
            tdf = df[df['Token'] == token]
            delta = tdf.apply(
                lambda r: float(r['Amount']) if str(r['Type']).lower() == 'buy' else -float(r['Amount']),
                axis=1,
            )
            saldo = float(delta.sum())
            if saldo < -1e-9:
                warnings.append(f"Saldo finale negativo per {token}: {saldo:.8f}.")

            for dt, grp in tdf.dropna(subset=['Date (UTC+1:00)']).groupby('Date (UTC+1:00)'):
                tipi = set(grp['Type'].astype(str).str.lower())
                if 'buy' in tipi and 'sell' in tipi:
                    warnings.append(
                        f"Buy e sell allo stesso timestamp per {token} ({dt.strftime('%d/%m/%Y %H:%M:%S')})."
                    )
        return warnings
