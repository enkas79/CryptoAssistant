"""
Dates Module for CryptoAssistant
Parsing robusto delle date delle transazioni.
"""

import pandas as pd


def parse_dates_safe(series: pd.Series) -> pd.Series:
    """
    Converte una colonna di date in datetime, gestendo sia il formato ISO
    (YYYY-MM-DD, usato da Nexo e dagli export generici) sia formati
    ambigui con giorno/mese invertibili (es. DD/MM/YYYY).

    'dayfirst=True' corrompe le date ISO, mentre il parsing predefinito legge
    05/03/2025 come 3 maggio: si sceglie quindi riga per riga, in base alla
    presenza dell'anno in prima posizione. Le date ambigue senza anno iniziale
    sono lette all'italiana: un export americano MM/DD/YYYY viene frainteso.
    """
    if pd.api.types.is_datetime64_dtype(series):
        return series
    anno_prima = series.astype(str).str.match(r'\s*\d{4}\D')
    parsed = pd.Series(pd.NaT, index=series.index, dtype='datetime64[ns]')
    for mask, dayfirst in ((anno_prima, False), (~anno_prima, True)):
        # utc=True: le date con fuso esplicito restano confrontabili con le altre.
        parsed[mask] = pd.to_datetime(
            series[mask], format='mixed', dayfirst=dayfirst, errors='coerce', utc=True
        ).dt.tz_localize(None)
    return parsed
