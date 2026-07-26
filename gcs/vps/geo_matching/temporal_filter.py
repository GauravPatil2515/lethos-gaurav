"""
Temporal consistency filter — reject false position jumps.

Standard in defense VPS: a match must be consistent across
multiple frames before it is accepted. Prevents teleportation
artifacts from false FAISS matches.
"""

import math
from collections import deque
from dataclasses import dataclass


@dataclass(slots=True)
class FilteredPosition:
    """A temporally-verified position fix."""

    lat: float
    lon: float
    confidence: float


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two lat/lon points."""
    R = 6_371_000.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return R * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


class TemporalFilter:
    """
    Require N consistent fixes within a spatial window before accepting.

    Algorithm:
        1. Buffer last `window_size` raw fixes.
        2. Compute median lat/lon of buffer.
        3. Count fixes within `max_jump_m` of median.
        4. If >= `min_agreement` fixes agree, accept median as position.
        5. Reject if new fix teleports > 2×max_jump_m from last accepted.
    """

    __slots__ = (
        "_history",
        "_max_jump_m",
        "_min_agreement",
        "_last_accepted",
    )

    def __init__(
        self,
        window_size: int = 5,
        max_jump_m: float = 30.0,
        min_agreement: int = 3,
    ) -> None:
        self._history: deque[tuple[float, float, float]] = deque(
            maxlen=window_size
        )
        self._max_jump_m = max_jump_m
        self._min_agreement = min_agreement
        self._last_accepted: FilteredPosition | None = None

    def update(
        self, lat: float, lon: float, confidence: float
    ) -> FilteredPosition | None:
        """
        Submit a raw fix. Returns a FilteredPosition if the recent
        history is spatially consistent, otherwise None.
        """
        self._history.append((lat, lon, confidence))

        if len(self._history) < self._min_agreement:
            return None

        # Median position of buffer
        lats = [h[0] for h in self._history]
        lons = [h[1] for h in self._history]
        median_lat = sorted(lats)[len(lats) // 2]
        median_lon = sorted(lons)[len(lons) // 2]

        # Count fixes within threshold of median
        consistent: int = 0
        for h_lat, h_lon, _ in self._history:
            if _haversine_m(h_lat, h_lon, median_lat, median_lon) < self._max_jump_m:
                consistent = consistent + 1

        if consistent < self._min_agreement:
            return None

        # Reject teleportation from last accepted fix
        last_acc = self._last_accepted
        if last_acc is not None:
            jump = _haversine_m(
                lat, lon,
                last_acc.lat, last_acc.lon,
            )
            if jump > self._max_jump_m * 2.0:
                return None

        mean_conf = sum(h[2] for h in self._history) / len(self._history)
        result = FilteredPosition(
            lat=median_lat, lon=median_lon, confidence=mean_conf
        )
        self._last_accepted = result
        return result

    def reset(self) -> None:
        """Clear history (e.g. after detected mode switch)."""
        self._history.clear()
        self._last_accepted = None
