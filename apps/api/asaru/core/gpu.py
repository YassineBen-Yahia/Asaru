"""Matériel du modèle de transcription local : carte NVIDIA si elle sert vraiment, sinon processeur.

CTranslate2 voit la carte même quand les bibliothèques CUDA (cuBLAS, cuDNN) manquent, et ne
s'en plaint qu'à la première transcription. `cuda_usable()` vérifie donc ces bibliothèques
avant de choisir la carte. Elles viennent de l'extra `gpu` (paquets `nvidia-*-cu12`), que
`register_cuda_libs()` rend visibles au processus.
"""
from __future__ import annotations

import ctypes
import functools
import importlib.util
import logging
import os
import sys
from pathlib import Path

log = logging.getLogger(__name__)

DEVICES = ("auto", "cpu", "cuda")
ENV_DEVICE = "ASARU_ASR_DEVICE"
ENV_COMPUTE = "ASARU_ASR_COMPUTE_TYPE"
DEFAULT_COMPUTE = "float16"

# Bibliothèques que CTranslate2 (CUDA 12, cuDNN 9) charge à la première transcription.
_REQUIRED = ("cublas64_12.dll", "cudnn64_9.dll") if sys.platform == "win32" else ("libcublas.so.12", "libcudnn.so.9")


def _nvidia_dirs() -> list[Path]:
    """Dossiers `bin` (Windows) ou `lib` (Linux) des paquets `nvidia-*-cu12` du venv."""
    try:
        spec = importlib.util.find_spec("nvidia")
    except (ImportError, ValueError):
        return []
    if spec is None or not spec.submodule_search_locations:
        return []
    sub = "bin" if sys.platform == "win32" else "lib"
    return [d for root in spec.submodule_search_locations for d in sorted(Path(root).glob(f"*/{sub}")) if d.is_dir()]


@functools.cache
def register_cuda_libs() -> None:
    """Rend visibles au processus les DLL CUDA installées par `pip install -e ".[gpu]"`."""
    dirs = _nvidia_dirs()
    if not dirs:
        return
    if sys.platform == "win32":
        for d in dirs:
            os.add_dll_directory(str(d))
        os.environ["PATH"] = os.pathsep.join([*map(str, dirs), os.environ.get("PATH", "")])
        return
    # Linux : le chargeur ignore le dossier des wheels, on précharge (cuBLASLt avant cuBLAS).
    for name in ("libcublasLt.so.12", "libcublas.so.12", "libcudnn.so.9"):
        for d in dirs:
            if (d / name).exists():
                try:
                    ctypes.CDLL(str(d / name), mode=ctypes.RTLD_GLOBAL)
                except OSError as exc:
                    log.debug("Préchargement de %s impossible : %s", name, exc)
                break


def _loadable(name: str) -> bool:
    try:
        if sys.platform == "win32":
            ctypes.WinDLL(name, winmode=0)  # 0 = recherche classique, PATH compris
        else:
            ctypes.CDLL(name)
    except OSError:
        return False
    return True


def cuda_usable() -> bool:
    """True si une carte NVIDIA est visible ET que cuBLAS et cuDNN se chargent."""
    register_cuda_libs()
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() < 1:
            return False
    except Exception:  # noqa: BLE001 — ctranslate2 absent ou sans CUDA : on reste sur processeur
        return False
    missing = [name for name in _REQUIRED if not _loadable(name)]
    if missing:
        log.warning(
            "Une carte NVIDIA est détectée mais %s est introuvable : transcription sur processeur. "
            "Installez les bibliothèques CUDA avec `python -m pip install -e \".[gpu]\"` (apps/api).",
            ", ".join(missing),
        )
        return False
    return True


def requested_device(options: dict) -> str:
    """Appareil demandé : variable d'environnement, sinon `settings.yaml`, sinon « auto »."""
    device = str(os.environ.get(ENV_DEVICE) or options.get("device") or "auto").strip().lower()
    if device not in DEVICES:
        raise ValueError(f"Appareil de transcription inconnu : « {device} » (attendu : {', '.join(DEVICES)}).")
    return device


def resolve_asr_runtime(options: dict) -> tuple[str, str]:
    """(appareil, type de calcul) à donner à `WhisperModel`.

    « auto » prend la carte NVIDIA si elle sert vraiment, sinon le processeur. Sur processeur,
    les types float16 ne sont pas efficaces : on passe en int8.
    """
    device = requested_device(options)
    compute = str(os.environ.get(ENV_COMPUTE) or options.get("compute_type") or DEFAULT_COMPUTE).strip()
    if device == "auto":
        device = "cuda" if cuda_usable() else "cpu"
    elif device == "cuda":
        register_cuda_libs()
    if device == "cpu" and "float16" in compute:
        compute = "int8"
    return device, compute
