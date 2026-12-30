# CryptoAssistant

Un tool **open-source** per la gestione del portafoglio di criptovalute, con supporto per:
- Importazione e tracciamento transazioni (buy/sell).
- Monitoraggio prezzi live (via API CoinMarketCap).
- Calcolo performance, PMC (Prezzo Medio di Carico), e valore attuale del portafoglio.
- Generazione report fiscali in PDF (con supporto per la normativa italiana).
- Visualizzazione grafica (pie chart) dell'allocazione del portafoglio.
- Supporto multi-valuta (EUR/USD) con conversione automatica dei tassi storici.

---

## 📌 **Requisiti**
- Python **3.9+**
- API Key **CoinMarketCap** (gratuita per uso limitato: [registrati qui](https://coinmarketcap.com/api/))

---

## 🛠 **Installazione**

### 1. Clona il repository
```bash
git clone https://github.com/enkas79/CryptoAssistant.git
cd CryptoAssistant
```

### 2. Crea un ambiente virtuale (consigliato)
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# OPPURE
venv\Scripts\activate   # Windows
```

### 3. Installa le dipendenze
```bash
pip install -r requirements.txt
```

---

## ⚙ **Configurazione**

### 1. API Key CoinMarketCap
1. Registrati su [CoinMarketCap Developer Portal](https://coinmarketcap.com/api/) e ottieni una API Key.
2. Al primo avvio l'applicazione chiede la API Key tramite finestra di dialogo e la salva automaticamente nella cartella dati utente (`%APPDATA%\CryptoAssistant\config.json` su Windows, `~/.local/share/CryptoAssistant/config.json` su Linux).

### 2. (Opzionale) Configurazione avanzata
Puoi personalizzare le impostazioni in `config.json` nella cartella dati utente:
```json
{
    "api_key": "TUA_API_KEY",
    "coingecko_api_key": null,
    "default_currency": "EUR",
    "dust_threshold": 1.0,
    "dust_filter_enabled": true,
    "cost_basis_method": "LIFO"
}
```

---

## 🚀 **Uso**

### 1. Esegui l'applicazione
```bash
python src/main.py
```

### 2. Importa le tue transazioni
- Clicca su **"Importa CSV"** e seleziona i tuoi file CSV (es. da Crypto.com, Nexo, YouHodler o formato generico).
- L'applicazione riconosce automaticamente le colonne (Data, Token, Tipo, Quantità, Prezzo, Fee, Note) e salva il database in `transactions.csv` nella cartella dati utente.

- Depositi e prelievi diventano `transfer_in`/`transfer_out`: non modificano quantità, costo o plusvalenze. Importa i CSV di **tutti** i tuoi wallet, altrimenti manca il costo d'acquisto.
- Gli scambi tra cripto (dal 2023, Italia) trasferiscono il costo senza plusvalenza; quelli con token di moneta elettronica (USDC, USDT, EURC...) restano tassabili. I CSV generici non collegano i due lati di uno scambio, che resta una vendita più un acquisto.
- Le righe con `[DA VERIFICARE]` nelle note hanno una tipologia che l'app non riconosce: controllale prima di usare i calcoli fiscali.
- Le date senza anno iniziale sono lette come GG/MM/AAAA. Le valute fiat non vengono importate.
- I dati salvati dalle versioni fino alla 1.0.46 vanno reimportati dai CSV originali: l'app li archivia in un file `.bak`.

### 3. Visualizza il portafoglio
- Seleziona un **token** dal menu a tendina per vedere le transazioni, il PMC e il P/L stile CoinMarketCap.
- Passa alla vista **"Generale"** per vedere l'allocazione del portafoglio (grafico a torta) o l'andamento del capitale investito.

### 4. Genera un report fiscale e la dichiarazione
- Clicca su **"Report Fiscale PDF"** (o **"Report Fiscale Anno"** nella sezione fiscale) per generare il PDF con Quadro RT (LIFO o PMC), Quadro RW e riepilogo per asset.
- Usa **"Valorizza Quadro RW"** per recuperare le quotazioni 1/1 e 31/12 (CoinMarketCap con fallback CoinGecko) e **"Genera Dichiarazione (.docx)"** per compilare il documento nel formato CAF.

---

## 📂 **Struttura del Progetto**
```
CryptoAssistant/
├── README.md                  # Documentazione
├── requirements.txt           # Dipendenze Python
├── version.txt                # Versione corrente (trigger CI release)
├── docs/                      # Documentazione aggiuntiva e normativa fiscale
├── src/                       # Codice sorgente
│   ├── main.py                # Punto di ingresso
│   ├── gui/                   # Interfaccia grafica (PyQt6)
│   │   ├── main_window.py     # Finestra principale
│   │   ├── quadro_rw_dialog.py
│   │   └── dichiarazione_dialog.py
│   ├── api/                   # Client API
│   │   ├── coinmarketcap.py   # API CoinMarketCap + Worker live
│   │   ├── coingecko.py       # API CoinGecko (storico gratuito)
│   │   ├── historical_prices.py
│   │   └── frankfurter.py     # API Frankfurter (tassi di cambio USD/EUR)
│   ├── data/                  # Gestione dati
│   │   ├── models.py          # Modelli e colori token
│   │   ├── database.py        # Database transazioni (CSV)
│   │   ├── importer.py        # Importazione CSV multi-exchange
│   │   └── tax_rules.py       # Regole fiscali per paese
│   └── utils/                 # Funzioni di utilità e motori di calcolo
│       ├── calculations.py    # Calcoli PMC, performance e P/L stile CMC
│       ├── tax_calculator.py  # Motore fiscale (LIFO / PMC, Quadro RT/RW)
│       ├── dichiarazione.py   # Generazione Dichiarazione sostitutiva (.docx)
│       ├── pdf_generator.py   # Generazione report PDF
│       ├── reprice.py         # Rivalutazione prezzi storici transazioni
│       ├── currency.py        # Conversione valute EUR/USD
│       ├── config.py          # Configurazione in cartella utente
│       ├── dates.py           # Parsing date sicuro
│       ├── paths.py           # Gestione percorsi di salvataggio
│       └── updater.py         # Verifica e download aggiornamenti GitHub
└── tests/                     # Suite di test automatici (pytest)
```

---

## 📊 **Funzionalità**

| Funzionalità | Descrizione |
|--------------|-------------|
| **Importazione CSV** | Supporta formati CSV da exchange (Crypto.com, Nexo, YouHodler, formato generico) con rilevamento separatore/encoding. |
| **Tracciamento Transazioni** | Gestisce buy/sell con quantità, prezzo, fee, valuta originaria e note. |
| **Prezzi Live e Storici** | Scarica i prezzi live da CoinMarketCap e gli storici da CMC con fallback CoinGecko e cache locale. |
| **Tassi di Cambio** | Scarica i tassi USD/EUR storici e live da Frankfurter (con lookback sui giorni festivi/weekend). |
| **Calcolo PMC e P/L CMC** | Calcola il Prezzo Medio di Carico e il P/L stile CoinMarketCap (realizzato + non realizzato). |
| **Motore Fiscale (RT/RW)** | Calcolo plusvalenze LIFO/PMC, giacenze 1/1–31/12, imposta 0,2% e report PDF. |
| **Dichiarazione (.docx)** | Esporta la dichiarazione sostitutiva dell'atto di notorietà per il CAF. |
| **Target PMC** | Calcola la quantità da acquistare per raggiungere un target PMC. |
| **Multi-Valuta** | Supporto per EUR e USD con conversione automatica e storico tassi. |
| **Grafici** | Visualizzazione a torta dell'allocazione e andamento del capitale investito. |

---

## 🌍 **Normativa Fiscale (Italia)**
- Le regole fiscali italiane per le criptovalute sono disponibili in `docs/tax_laws/`.
- Il report PDF generato è allineato con la normativa **2026** (vedi `EBOOK-BITCOIN-E-CRIPTO_2026.pdf`).

---

## 🤝 **Contribuire**
1. **Fork** il repository su GitHub.
2. Crea un **branch** per le tue modifiche:
   ```bash
   git checkout -b feature/nome-feature
   ```
3. Fai le tue modifiche e **commit**:
   ```bash
   git commit -m "Aggiunta nuova funzionalità"
   ```
4. **Push** sul tuo branch:
   ```bash
   git push origin feature/nome-feature
   ```
5. Apri un **Pull Request** su GitHub.

---

## 📜 **Licenza**
Questo progetto è **open-source** e distribuito sotto licenza **MIT**. Vedi il file `LICENSE` per i dettagli.

---

## 📞 **Contatti**
- **Autore**: [enkas79](https://github.com/enkas79)
- **Repository**: [CryptoAssistant](https://github.com/enkas79/CryptoAssistant)
