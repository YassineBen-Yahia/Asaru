"""Administration of registry reports (accounts with `is_admin`). Confirming a report is the only way an entry gets
revoked: the identity is revealed at the date the film really became public, the passport is revoked with a public
reason, and the owner's embargo option is suspended. Sound licences are not touched."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status

from asaru.api.deps import SettingsDep, current_admin
from asaru.api.models import ConfirmerIn, SignalementAdmin, SignalementCandidat
from asaru.core.db import database_for
from asaru.core.schemas import utcnow
from asaru.registry import reports
from asaru.registry import store as registry
from asaru.registry.store import RegistryError

router = APIRouter(prefix="/api/admin", dependencies=[Depends(current_admin)])


def _admin_view(con, report: reports.Report, today: date) -> SignalementAdmin:
    candidates = [SignalementCandidat(
        id=e.public_id, titre=e.data["titre"], cineaste=e.data["cineaste"], etat=registry.state_of(e, today),
        exporte_mois=e.premier_export_le[:7], publie_le=e.publie_le, date_prevue=e.date_prevue, motif=e.motif,
        derniere_declaration_le=e.derniere_declaration_le) for e in reports.candidates(con, report)]
    return SignalementAdmin(id=report.id, created_at=report.created_at, lien=report.lien,
                            date_publique=report.date_publique, son_id=report.son_id, public_id=report.public_id,
                            precisions=report.precisions, statut=report.statut, traite_le=report.traite_le,
                            candidats=candidates)


@router.get("/signalements", response_model=list[SignalementAdmin])
def list_reports(settings: SettingsDep) -> list[SignalementAdmin]:
    today = registry.today_utc()
    with database_for(settings).connect() as con:
        return [_admin_view(con, r, today) for r in reports.list_reports(con)]


def _open_report(con, report_id: int) -> reports.Report:
    report = reports.get_report(con, report_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce signalement n'existe pas.")
    if report.statut != "ouvert":
        raise RegistryError("Ce signalement a déjà été traité.")
    return report


@router.post("/signalements/{report_id}/confirmer", response_model=SignalementAdmin)
def confirm_report(report_id: int, body: ConfirmerIn, settings: SettingsDep) -> SignalementAdmin:
    today = registry.today_utc()
    with database_for(settings).connect(immediate=True) as con:
        _open_report(con, report_id)
        entry = registry.find_entry(con, body.public_id)
        if entry is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Cette entrée n'existe pas.")
        now = utcnow()
        registry.revoke(con, entry, body.public_depuis, today, now)
        reports.close_report(con, report_id, "confirme", now, entry.public_id)
        return _admin_view(con, _report(con, report_id), today)


def _report(con, report_id: int) -> reports.Report:
    """A report just closed in this transaction (so it exists)."""
    report = reports.get_report(con, report_id)
    assert report is not None
    return report


@router.post("/signalements/{report_id}/classer", response_model=SignalementAdmin)
def dismiss_report(report_id: int, settings: SettingsDep) -> SignalementAdmin:
    today = registry.today_utc()
    with database_for(settings).connect(immediate=True) as con:
        _open_report(con, report_id)
        reports.close_report(con, report_id, "classe", utcnow())
        return _admin_view(con, _report(con, report_id), today)
