"""QR code du passeport : un SVG inline qui renvoie vers la page publique de l'entrée."""

from __future__ import annotations

import segno


def qr_svg(url: str) -> str:
    return segno.make(url, error="m").svg_inline(scale=4, border=2)
