"""Modification des sous-titres par l'utilisateur : le texte d'une ligne, ses horaires, l'ajout et la suppression.

Une ligne réécrite ou ajoutée passe à `nature = "humain"` ; le passeport les compte. Une ligne recalée (déplacée ou
raccourcie) garde les horaires du générateur dans `start_ia`/`end_ia` (la première fois seulement) : le passeport
compte aussi les lignes dont les horaires diffèrent de ceux-là. Le texte reste de l'IA tant qu'il n'est pas réécrit.
"""

from __future__ import annotations

import math

from asaru.core.schemas import SubtitleLine

MIN_LENGTH_S = 0.2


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
        raise KeyError("Ligne de sous-titre introuvable : elle a peut-être été supprimée.")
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


def _overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return min(a_end, b_end) - max(a_start, b_start)


def check_times(lines: list[SubtitleLine], line: SubtitleLine, start: float, end: float,
                duration: float | None) -> None:
    """The new times of `line`: inside the film, at least `MIN_LENGTH_S` long, and not running over a neighbour.
    An overlap the generator already left between two lines is not blamed on a retime that does not worsen it."""
    if not (math.isfinite(start) and math.isfinite(end)):
        raise SubtitleError("Indiquez le début et la fin de la ligne, en secondes.")
    if start < 0:
        raise SubtitleError("Le début de la ligne ne peut pas être avant le début du film.")
    if end - start < MIN_LENGTH_S - 1e-9:
        raise SubtitleError(f"Un sous-titre doit durer au moins {MIN_LENGTH_S} s : la fin doit suivre le début.")
    if duration is not None and end > duration:
        raise SubtitleError(f"La fin de la ligne dépasse la fin du film ({duration:.1f} s).")
    for other in lines:
        if other is line:
            continue
        now = _overlap(start, end, other.start, other.end)
        before = _overlap(line.start, line.end, other.start, other.end)
        if now > 0.001 and now > before + 0.001:
            raise SubtitleError(f"La ligne chevaucherait celle de {other.start:.1f} s à {other.end:.1f} s : "
                                "deux sous-titres ne se superposent pas.")


def retime_line(lines: list[SubtitleLine], index: int, start: float, end: float, duration: float | None) -> None:
    """Moves or trims a line in place (its text does not change). The generator's times are kept once."""
    line = _find(lines, index)
    check_times(lines, line, start, end, duration)
    start, end = round(start, 3), round(end, 3)
    if (start, end) == (line.start, line.end):
        return
    if line.start_ia is None:
        line.start_ia, line.end_ia = line.start, line.end
    line.start, line.end = start, end
    lines.sort(key=lambda ln: (ln.start, ln.index))


def was_retimed(line: SubtitleLine) -> bool:
    """Whether the times differ from the ones the generator gave."""
    return (line.start_ia is not None and line.end_ia is not None
            and (abs(line.start - line.start_ia) > 0.0005 or abs(line.end - line.end_ia) > 0.0005))


def restore_line(lines: list[SubtitleLine], line: SubtitleLine, max_lines: int, max_chars: int,
                 duration: float | None = None) -> None:
    """Puts back a line the user deleted (undo), with its own index, nature and generator times, so a restored
    generated line is not counted as written by the author. Refused if its index is taken again."""
    if any(ln.index == line.index for ln in lines):
        raise SubtitleError("Cette ligne a déjà été remplacée : elle ne peut pas être rétablie.")
    line.fr = check_text(line.fr, max_lines, max_chars)
    if line.start < 0 or line.end <= line.start or (duration and line.start >= duration):
        raise SubtitleError("L'intervalle de la ligne est invalide : la fin doit suivre le début.")
    lines.append(line)
    lines.sort(key=lambda ln: (ln.start, ln.index))


def delete_line(lines: list[SubtitleLine], index: int) -> None:
    lines.remove(_find(lines, index))
