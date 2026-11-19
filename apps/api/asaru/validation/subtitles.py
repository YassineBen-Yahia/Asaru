"""Modification des sous-titres par l'utilisateur : le texte d'une ligne, l'ajout et la suppression d'une ligne.

Seul le contenu change ici : les durées d'une ligne existante ne sont pas modifiables (une ligne ajoutée reçoit
l'intervalle demandé). Une ligne réécrite ou ajoutée passe à `nature = "humain"` ; le passeport les compte.
"""

from __future__ import annotations

from asaru.core.schemas import SubtitleLine


class SubtitleError(ValueError):
    """The edit does not meet the subtitle rules (HTTP 422)."""


def check_text(text: str, max_lines: int, max_chars: int) -> str:
    """The cleaned text of a line: never empty, at most `max_lines` lines of `max_chars` characters."""
    rows = [" ".join(row.split()) for row in (text or "").splitlines()]
    rows = [row for row in rows if row]
    if not rows:
        raise SubtitleError("Le sous-titre ne peut pas être vide : supprimez la ligne pour l'enlever.")
    if len(rows) > max_lines:
        raise SubtitleError(f"Un sous-titre tient sur {max_lines} lignes au plus (il en a {len(rows)}).")
    for row in rows:
        if len(row) > max_chars:
            raise SubtitleError(f"Chaque ligne du sous-titre doit faire {max_chars} caractères au plus "
                                f"(« {row[:20]}… » en fait {len(row)}).")
    return "\n".join(rows)


def _find(lines: list[SubtitleLine], index: int) -> SubtitleLine:
    line = next((ln for ln in lines if ln.index == index), None)
    if line is None:
        raise KeyError(f"Ligne introuvable : {index}")
    return line


def edit_line(lines: list[SubtitleLine], index: int, text: str, max_lines: int, max_chars: int) -> None:
    """Rewrites the text of a line in place; its times do not change."""
    cleaned = check_text(text, max_lines, max_chars)
    line = _find(lines, index)
    if cleaned != line.fr:
        line.fr, line.nature, line.verification_required = cleaned, "humain", False


def add_line(lines: list[SubtitleLine], start: float, end: float, text: str, max_lines: int, max_chars: int,
             duration: float | None = None) -> None:
    """Adds a line (kept sorted by start) under a new index (highest + 1)."""
    cleaned = check_text(text, max_lines, max_chars)
    if start < 0 or end <= start:
        raise SubtitleError("L'intervalle de la ligne est invalide : la fin doit suivre le début.")
    if duration and start >= duration:
        raise SubtitleError("La ligne commence après la fin de la vidéo.")
    index = max((ln.index for ln in lines), default=0) + 1
    lines.append(SubtitleLine(index=index, start=start, end=end, darija="", fr=cleaned, nature="humain"))
    lines.sort(key=lambda ln: (ln.start, ln.index))


def delete_line(lines: list[SubtitleLine], index: int) -> None:
    lines.remove(_find(lines, index))
