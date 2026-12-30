"""
Tax Rules Module for CryptoAssistant
Defines tax rules for different countries (Italy, France, Germany, etc.).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime


# Token rimborsabili al valore nominale di una valuta ufficiale: scambiarli con
# una cripto e' realizzo (circ. AdE 30/E/2023). USDT e' incluso per prudenza.
E_MONEY_TOKENS = {
    'USDT', 'USDC', 'EURC', 'EURT', 'EURI', 'EURCV', 'EURE',
    'PYUSD', 'FDUSD', 'TUSD', 'USDP', 'BUSD', 'GUSD', 'RLUSD', 'USDG',
}


@dataclass
class TaxRule:
    """
    Represents tax rules for a specific country.
    """
    country: str
    country_code: str  # ISO 3166-1 alpha-2 (e.g., "IT" for Italy)
    capital_gain_rate: float  # e.g., 0.33 for Italy (33% from 2026)
    capital_gain_threshold: float  # Annual threshold for capital gains tax (EUR)
    stamp_duty: float  # Fixed stamp duty per transaction (EUR)
    stamp_duty_threshold: float  # Transaction value threshold for stamp duty (EUR)
    declaration_threshold: float  # Annual portfolio value threshold for declaration (EUR)
    holding_period_exemption: int  # Years to hold for exemption (0 = no exemption)
    tax_free_allowance: float  # Annual tax-free allowance (EUR)
    fifo_required: bool  # Whether FIFO method is required for cost basis
    notes: str = ""  # Additional notes (e.g., "Applies from 2026")
    cost_basis_method: str = "FIFO"  # Metodo di abbinamento lotti: "FIFO" o "LIFO"


@dataclass
class TaxCalculationResult:
    """
    Result of tax calculation for a portfolio.
    """
    country: str
    year: int
    capital_gain: float  # Total capital gain (positive only)
    capital_gain_tax: float  # Tax on capital gains
    stamp_duty: float  # Total stamp duty
    total_tax: float  # capital_gain_tax + stamp_duty
    taxable_transactions: List[Dict]  # List of taxable transactions
    declaration_required: bool  # Whether declaration is required
    notes: List[str] = field(default_factory=list)  # Warnings or notes
    all_transactions: List[Dict] = field(default_factory=list)  # Tutte le compravendite dell'anno (buy/sell)


class TaxRulesManager:
    """
    Manages tax rules for different countries.
    """
    
    # Default tax rules for supported countries
    DEFAULT_RULES: Dict[str, TaxRule] = {
        "IT": TaxRule(
            country="Italia",
            country_code="IT",
            capital_gain_rate=0.26,  # 26% fino al 2025, 33% dal 2026 (L. 208/2025) - vedi TaxCalculator
            capital_gain_threshold=2000.0,  # Franchigia annua di €2.000 solo fino al 31/12/2024 (L. 207/2024 l'ha abolita dal 2025)
            stamp_duty=2.0,  # EUR 2 per transaction
            stamp_duty_threshold=5000.0,  # EUR 5.000
            declaration_threshold=15000.0,  # EUR 15.000 (annual portfolio value)
            holding_period_exemption=0,  # Nessuna esenzione per detenzione (regola valida solo per valute estere)
            tax_free_allowance=0.0,  # No tax-free allowance in Italy
            fifo_required=True,  # mantenuto per retrocompatibilità
            cost_basis_method="LIFO",  # Circ. AdE 30/E/2023, art. 67 TUIR: unico metodo ammesso per le cripto
            notes="26% sulle plusvalenze fino al 2025 (franchigia €2.000 solo fino al 2024), 33% dal 2026 senza franchigia. Metodo LIFO, commissioni non deducibili. Dichiarazione RW e imposta cripto-attività 0,2%."
        ),
        "FR": TaxRule(
            country="Francia",
            country_code="FR",
            capital_gain_rate=0.30,  # 30% flat tax (PFU)
            capital_gain_threshold=0.0,  # No threshold
            stamp_duty=0.0,
            stamp_duty_threshold=0.0,
            declaration_threshold=0.0,
            holding_period_exemption=1,  # 1 year for long-term exemption
            tax_free_allowance=0.0,
            fifo_required=True,
            notes="Flat tax del 30% (PFU). Esenzione dopo 1 anno di detenzione."
        ),
        "DE": TaxRule(
            country="Germania",
            country_code="DE",
            capital_gain_rate=0.25,  # 25% + solidarity surcharge
            capital_gain_threshold=1000.0,  # EUR 1.000 annual allowance
            stamp_duty=0.0,
            stamp_duty_threshold=0.0,
            declaration_threshold=0.0,
            holding_period_exemption=1,  # 1 year for exemption
            tax_free_allowance=1000.0,  # EUR 1.000 annual allowance
            fifo_required=True,
            notes="Aliquota del 25% + 5,5% di solidarietà. Esenzione dopo 1 anno se < €1.000."
        ),
        "ES": TaxRule(
            country="Spagna",
            country_code="ES",
            capital_gain_rate=0.23,  # 19%-23% progressive
            capital_gain_threshold=0.0,
            stamp_duty=0.0,
            stamp_duty_threshold=0.0,
            declaration_threshold=0.0,
            holding_period_exemption=0,
            tax_free_allowance=0.0,
            fifo_required=True,
            notes="Aliquota progressiva dal 19% al 23%."
        ),
    }
    
    def __init__(self):
        """Initialize the tax rules manager."""
        self.rules: Dict[str, TaxRule] = self.DEFAULT_RULES.copy()
    
    def get_rule(self, country_code: str) -> Optional[TaxRule]:
        """
        Get tax rule for a country by its ISO code.
        
        Args:
            country_code (str): ISO 3166-1 alpha-2 country code (e.g., "IT").
        
        Returns:
            Optional[TaxRule]: Tax rule for the country, or None if not found.
        """
        return self.rules.get(country_code.upper())
    
    def get_country_by_name(self, country_name: str) -> Optional[TaxRule]:
        """
        Get tax rule for a country by its name.
        
        Args:
            country_name (str): Country name (e.g., "Italia").
        
        Returns:
            Optional[TaxRule]: Tax rule for the country, or None if not found.
        """
        for rule in self.rules.values():
            if rule.country.lower() == country_name.lower():
                return rule
        return None
    
    def list_countries(self) -> List[str]:
        """
        Get a list of supported country names.
        
        Returns:
            List[str]: List of country names (e.g., ["Italia", "Francia"]).
        """
        return [rule.country for rule in self.rules.values()]
    
    def list_country_codes(self) -> List[str]:
        """
        Get a list of supported country codes.
        
        Returns:
            List[str]: List of ISO country codes (e.g., ["IT", "FR"]).
        """
        return list(self.rules.keys())
    
    def add_custom_rule(self, rule: TaxRule) -> None:
        """
        Add a custom tax rule for a country.
        
        Args:
            rule (TaxRule): Custom tax rule to add.
        """
        self.rules[rule.country_code.upper()] = rule
