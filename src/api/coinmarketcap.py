"""
CoinMarketCap API Module
Handles fetching live and historical cryptocurrency prices from CoinMarketCap.
"""

import json
import os
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import requests
from PyQt6.QtCore import QThread, pyqtSignal


class CoinMarketCapAPI:
    """
    Client for CoinMarketCap API to fetch live and historical prices.
    """

    BASE_URL = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/quotes/latest"
    HISTORICAL_URL = "https://pro-api.coinmarketcap.com/v2/cryptocurrency/quotes/historical"
    REQUEST_TIMEOUT = 15  # seconds

    def __init__(self, api_key, cache_path: Optional[str] = None):
        """
        Initialize the client with an API key.

        Args:
            api_key (str): CoinMarketCap API key.
            cache_path (Optional[str]): file JSON dove memorizzare le quotazioni
                storiche gia' scaricate (l'endpoint historical e' a consumo).
        """
        self.api_key = api_key
        self.headers = {'X-CMC_PRO_API_KEY': self.api_key}
        self.cache_path = cache_path
        self._cache: Dict[str, float] = {}
        if cache_path and os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as fh:
                    self._cache = json.load(fh)
            except Exception:
                self._cache = {}

    def _save_cache(self) -> None:
        if not self.cache_path:
            return
        try:
            with open(self.cache_path, "w", encoding="utf-8") as fh:
                json.dump(self._cache, fh)
        except Exception:
            pass

    def get_historical_price(self, symbol: str, on_date, convert: str = "EUR") -> Optional[float]:
        """
        Quotazione di `symbol` alla data indicata (chiusura giornaliera), nella
        valuta `convert`. Restituisce None se l'endpoint historical non e'
        disponibile per il piano dell'API key o in caso di errore/rete assente.
        """
        sym = str(symbol).upper()
        day = on_date.strftime("%Y-%m-%d") if isinstance(on_date, (datetime, date)) else str(on_date)
        key = f"{sym}|{day}|{convert}"
        if key in self._cache:
            return self._cache[key]

        try:
            start = datetime.strptime(day, "%Y-%m-%d")
            resp = requests.get(
                self.HISTORICAL_URL,
                params={
                    "symbol": sym,
                    "convert": convert,
                    "time_start": start.strftime("%Y-%m-%dT00:00:00Z"),
                    "time_end": (start + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z"),
                    "interval": "24h",
                    "count": 1,
                },
                headers=self.headers,
                timeout=self.REQUEST_TIMEOUT,
            )
            payload = resp.json()
            data = payload.get("data")
            if not data:
                return None
            entry = data.get(sym) if isinstance(data, dict) else None
            if isinstance(entry, list):
                entry = entry[0] if entry else None
            quotes = (entry or {}).get("quotes") or []
            if not quotes:
                return None
            price = quotes[0].get("quote", {}).get(convert, {}).get("price")
            if price is None:
                return None
            price = float(price)
        except Exception:
            return None

        self._cache[key] = price
        self._save_cache()
        return price

    def get_price_series(self, symbol: str, start_date, end_date, convert: str = "EUR") -> Dict[str, float]:
        """
        Serie storica giornaliera EUR di `symbol` tra le due date, in una sola
        chiamata (endpoint v2 quotes/historical, interval 1d). Chiave "YYYY-MM-DD".
        Dizionario vuoto se il piano dell'API key non include lo storico o in
        caso di errore.
        """
        sym = str(symbol).upper()

        def _iso(d):
            if isinstance(d, (datetime, date)):
                return d.strftime("%Y-%m-%dT00:00:00Z")
            return str(d)

        try:
            resp = requests.get(
                self.HISTORICAL_URL,
                params={
                    "symbol": sym,
                    "convert": convert,
                    "time_start": _iso(start_date),
                    "time_end": _iso(end_date),
                    "interval": "1d",
                    "count": 10000,
                },
                headers=self.headers,
                timeout=self.REQUEST_TIMEOUT,
            )
            payload = resp.json()
            data = payload.get("data")
            if not data:
                return {}
            entry = data.get(sym) if isinstance(data, dict) else None
            if isinstance(entry, list):
                entry = entry[0] if entry else None
            quotes = (entry or {}).get("quotes") or []
        except Exception:
            return {}

        serie: Dict[str, float] = {}
        for q in quotes:
            ts = q.get("timestamp", "")[:10]
            price = q.get("quote", {}).get(convert, {}).get("price")
            if ts and price is not None:
                p = float(price)
                serie[ts] = p
                self._cache[f"{sym}|{ts}|{convert}"] = p
        if serie:
            self._save_cache()
        return serie

    def get_prices_for_year_bounds(
        self, symbols: List[str], year: int, convert: str = "EUR"
    ) -> Tuple[Dict[str, float], Dict[str, float]]:
        """Restituisce (prezzi_1_gennaio, prezzi_31_dicembre) in EUR."""
        start = date(year, 1, 1)
        end = date(year, 12, 31)
        prices_start: Dict[str, float] = {}
        prices_end: Dict[str, float] = {}
        for sym in {str(s).upper() for s in symbols}:
            ps = self.get_historical_price(sym, start, convert)
            pe = self.get_historical_price(sym, end, convert)
            if ps is not None:
                prices_start[sym] = ps
            if pe is not None:
                prices_end[sym] = pe
        return prices_start, prices_end

    def _fetch_live_batch(self, symbols: List[str], convert: str) -> Optional[Dict[str, float]]:
        params = {'symbol': ",".join(symbols), 'convert': convert}
        response = requests.get(
            self.BASE_URL,
            headers=self.headers,
            params=params,
            timeout=self.REQUEST_TIMEOUT
        ).json()
        if 'data' not in response:
            return None
        out = {}
        for symbol in symbols:
            try:
                entry = response['data'][symbol]
                if isinstance(entry, list):
                    entry = entry[0] if entry else {}
                price = entry['quote'][convert]['price']
                out[symbol] = price if price is not None else 0
            except (KeyError, IndexError, TypeError):
                out[symbol] = 0
        return out

    def get_live_prices(self, symbols, convert="USD"):
        """
        Fetch live prices for a list of cryptocurrency symbols.
        Se la chiamata batch fallisce per un simbolo non riconosciuto da CMC,
        riprova per singolo simbolo in modo da non azzerare gli altri asset.
        """
        clean_symbols = [str(s).strip().upper() for s in symbols if str(s).strip()]
        prices = {symbol: 0 for symbol in symbols}
        if not clean_symbols:
            return prices
        try:
            batch = self._fetch_live_batch(clean_symbols, convert)
            if batch is not None:
                for orig in symbols:
                    prices[orig] = batch.get(str(orig).strip().upper(), 0)
                return prices

            # Fallback per singolo simbolo se il batch e' stato rifiutato
            for orig in symbols:
                sym = str(orig).strip().upper()
                if not sym:
                    continue
                single = self._fetch_live_batch([sym], convert)
                if single is not None:
                    prices[orig] = single.get(sym, 0)
        except Exception as e:
            print(f"Errore API CoinMarketCap: {e}")

        return prices


class LivePricesWorker(QThread):
    """
    Worker thread to fetch live cryptocurrency prices from CoinMarketCap
    without blocking the GUI thread.
    """
    finished = pyqtSignal(dict)

    def __init__(self, cmc_api: CoinMarketCapAPI, symbols, convert="USD"):
        """
        Initialize the worker.

        Args:
            cmc_api (CoinMarketCapAPI): API client to use for the request.
            symbols (list): List of cryptocurrency symbols to fetch.
            convert (str): Currency to convert prices to (default: "USD").
        """
        super().__init__()
        self.cmc_api = cmc_api
        self.symbols = symbols
        self.convert = convert

    def run(self):
        """Fetch live prices and emit the result."""
        prices = self.cmc_api.get_live_prices(self.symbols, convert=self.convert)
        self.finished.emit(prices)
