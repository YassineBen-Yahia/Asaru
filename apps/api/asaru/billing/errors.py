"""Erreurs de facturation ; l'API les traduit en codes HTTP (402, 409, 422)."""

from __future__ import annotations


class InsufficientCredits(Exception):
    """Solde insuffisant (402)."""

    def __init__(self, manque: int):
        self.manque = manque
        super().__init__(f"Crédits insuffisants : il manque {manque} crédit{'s' if manque > 1 else ''}.")


class QuoteChanged(Exception):
    """Le coût accepté par l'utilisateur n'est plus le coût réel (409) ; `quote` porte le nouveau devis."""

    def __init__(self, quote: dict):
        self.quote = quote
        super().__init__("Le coût a changé.")


class BillingError(ValueError):
    """Demande de facturation refusée (422)."""


class BillingConflict(Exception):
    """Demande en conflit avec l'état du compte (409)."""
