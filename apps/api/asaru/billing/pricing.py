"""Tarifs : coût d'une analyse (spec 7.5) et prix affiché d'un son (spec 7.6). Un seul endroit à changer."""

from __future__ import annotations

import math
from decimal import Decimal

from pydantic import BaseModel

from asaru.core.config import BillingCfg
from asaru.core.pipeline import SELECTABLE
from asaru.core.schemas import LibrarySound


class AnalysisQuote(BaseModel):
    minutes: int
    detail: dict[str, int]
    total: int


class SoundPrice(BaseModel):
    createur: int
    commission: int
    total: int


def analysis_cost(duration_s: float, modules_resolved: list[str], cfg: BillingCfg) -> AnalysisQuote:
    """`ceil(durée / 60)` minutes (au moins 1) × tarif de chaque module sélectionnable présent dans la liste résolue.

    Un module ajouté par dépendance compterait ; les modules internes sont gratuits (la transcription partagée par
    `subtitles` et `culture` n'est facturée à aucun des deux : formule à venir)."""
    minutes = max(1, math.ceil(duration_s / 60))
    detail = {m: minutes * cfg.analyse_par_minute[m] for m in SELECTABLE if m in modules_resolved}
    return AnalysisQuote(minutes=minutes, detail=detail, total=sum(detail.values()))


def sound_price(rec: LibrarySound, cfg: BillingCfg) -> SoundPrice:
    """`ceil(prix × (1 + taux))` ; taux réduit si le consentement est actif ; gratuit reste gratuit."""
    if rec.prix <= 0:
        return SoundPrice(createur=0, commission=0, total=0)
    rate = cfg.commission_consentement if rec.consentement_entrainement else cfg.commission
    total = math.ceil(Decimal(rec.prix) * (1 + Decimal(str(rate))))
    return SoundPrice(createur=rec.prix, commission=total - rec.prix, total=total)
