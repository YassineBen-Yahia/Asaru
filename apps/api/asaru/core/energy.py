"""Best-effort local GPU energy attribution for one pipeline job.

NVIDIA board power is sampled through nvidia-smi.  CPU/RAM and cloud calls are deliberately
reported as unmeasured rather than guessed; see docs/energy-and-credit-accounting.md.
"""

from __future__ import annotations

import subprocess
import threading


def gpu_energy_wh(samples: list[float], idle_w: float, interval_s: float) -> float:
    """Integrate sampled board power above an idle baseline, in Wh."""
    return round(sum(max(0.0, power - idle_w) * interval_s for power in samples) / 3600, 6)


def nvidia_power_w() -> float | None:
    """Total NVIDIA board power now, or None when NVML/nvidia-smi is unavailable."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=power.draw", "--format=csv,noheader,nounits"],
            capture_output=True, check=True, text=True, timeout=3,
        ).stdout
        values = [float(line.strip()) for line in out.splitlines() if line.strip() not in {"N/A", "[N/A]"}]
        return sum(values) if values else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


class GpuEnergyTracker:
    """Samples GPU board power while a synchronous pipeline module runs."""

    def __init__(self, sample_s: float = 1.0):
        self.sample_s = sample_s
        self.idle_w: float | None = None
        self.samples: list[float] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self.idle_w = nvidia_power_w()
        if self.idle_w is None:
            return
        self._thread = threading.Thread(target=self._sample, daemon=True)
        self._thread.start()

    def _sample(self) -> None:
        while not self._stop.wait(self.sample_s):
            if (power := nvidia_power_w()) is not None:
                self.samples.append(power)

    def stop(self) -> dict:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.sample_s + 1)
        if self.idle_w is None:
            return {"status": "non_mesure", "reason": "nvidia-smi indisponible", "wh": None}
        wh = gpu_energy_wh(self.samples, self.idle_w, self.sample_s)
        return {
            "status": "mesure_locale_partielle",
            "wh": wh,
            "gpu_wh": wh,
            "idle_gpu_w": round(self.idle_w, 2),
            "samples": len(self.samples),
            "cpu_ram": "non_mesure",
        }
