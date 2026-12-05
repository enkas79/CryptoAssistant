"""
Currency Module for CryptoAssistant
Handles currency conversion and exchange rate management.
"""

from datetime import datetime, timedelta
from typing import Dict, Optional


def lookup_rate_for_date(
    historical_rates: Dict[str, float],
    date_obj,
    fallback: float,
    max_lookback_days: int = 7,
) -> float:
    """Restituisce il tasso USD->EUR per una data.

    Frankfurter/BCE pubblica i cambi solo nei giorni lavorativi: per weekend e
    festivita' arretra fino a `max_lookback_days` cercando l'ultimo cambio noto
    prima di usare `fallback`.
    """
    if not historical_rates or date_obj is None:
        return fallback
    try:
        base_dt = date_obj.to_pydatetime() if hasattr(date_obj, "to_pydatetime") else date_obj
        for offset in range(max_lookback_days + 1):
            date_str = (base_dt - timedelta(days=offset)).strftime("%Y-%m-%d")
            if date_str in historical_rates:
                return historical_rates[date_str]
    except Exception:
        pass
    return fallback


class CurrencyConverter:
    """
    Manages currency conversion with historical and live exchange rates.
    """
    
    def __init__(self, default_currency: str = "EUR"):
        """
        Initialize the converter.
        
        Args:
            default_currency (str): Default currency (EUR or USD).
        """
        self.default_currency = default_currency
        self.historical_rates: Dict[str, float] = {}  # {date_str: rate}
        self.live_rate: float = 0.92  # Fallback rate (USD to EUR)
    
    def set_historical_rates(self, rates: Dict[str, float]) -> None:
        """
        Set historical exchange rates.
        
        Args:
            rates (Dict[str, float]): Dictionary of {date_str: rate}.
        """
        self.historical_rates = rates or {}
    
    def set_live_rate(self, rate: float) -> None:
        """
        Set the live exchange rate.
        
        Args:
            rate (float): Live exchange rate (USD to EUR).
        """
        if rate and rate > 0:
            self.live_rate = rate
    
    def get_rate_for_date(self, date_obj: datetime) -> float:
        """
        Restituisce il tasso storico USD->EUR per la data indicata
        (con fallback all'ultimo giorno lavorativo precedente, poi live_rate).
        """
        return lookup_rate_for_date(self.historical_rates, date_obj, self.live_rate)
    
    def convert(
        self,
        amount: float,
        from_currency: str,
        to_currency: str,
        date: Optional[datetime] = None
    ) -> float:
        """
        Convert an amount from one currency to another.
        """
        if from_currency == to_currency:
            return amount

        rate = self.get_rate_for_date(date) if date is not None else self.live_rate
        if from_currency == "USD" and to_currency == "EUR":
            return amount * rate
        if from_currency == "EUR" and to_currency == "USD":
            return amount / rate if rate > 0 else amount

        return amount  # Fallback
