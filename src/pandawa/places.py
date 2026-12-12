"""A few Indonesian cities so `--location Bandung` works without typing coordinates."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

# name -> (latitude, longitude, timezone)
CITIES: Dict[str, Tuple[float, float, str]] = {
    "jakarta": (-6.2088, 106.8456, "Asia/Jakarta"),
    "bandung": (-6.9175, 107.6191, "Asia/Jakarta"),
    "bogor": (-6.5950, 106.8166, "Asia/Jakarta"),
    "semarang": (-6.9667, 110.4167, "Asia/Jakarta"),
    "yogyakarta": (-7.7956, 110.3695, "Asia/Jakarta"),
    "surabaya": (-7.2575, 112.7521, "Asia/Jakarta"),
    "malang": (-7.9666, 112.6326, "Asia/Jakarta"),
    "medan": (3.5952, 98.6722, "Asia/Jakarta"),
    "palembang": (-2.9761, 104.7754, "Asia/Jakarta"),
    "denpasar": (-8.6705, 115.2126, "Asia/Makassar"),
    "bali": (-8.6705, 115.2126, "Asia/Makassar"),
    "makassar": (-5.1477, 119.4327, "Asia/Makassar"),
    "balikpapan": (-1.2379, 116.8529, "Asia/Makassar"),
    "manado": (1.4748, 124.8421, "Asia/Makassar"),
    "jayapura": (-2.5337, 140.7181, "Asia/Jayapura"),
}


def lookup(name: str) -> Optional[Tuple[float, float, str]]:
    return CITIES.get(name.strip().lower())
