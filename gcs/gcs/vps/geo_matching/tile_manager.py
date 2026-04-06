"""
Tile manager — load satellite tiles and their pre-computed features.

Supports multi-scale tiles (zoom 17/18/19). Uses an LRU cache
to avoid reloading hot tiles. Pre-computed ORB features are loaded
from disk (generated offline by precompute_tile_features.py).
"""

import json
import logging
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger(__name__)


@dataclass(slots=True)
class TileData:
    """One satellite tile with its features."""

    idx: int
    lat: float
    lon: float
    zoom: int
    tile_size_px: int
    resolution_m_per_px: float
    keypoints: list[cv2.KeyPoint]
    descriptors: np.ndarray | None


class TileManager:
    """
    Manages satellite tile imagery and pre-computed features.

    Tile features are stored in a directory with structure:
        tile_features/
        ├── metadata.json          ← existing Node C metadata + extra fields
        ├── tile_0000_desc.npz     ← {keypoints, descriptors}
        ├── tile_0001_desc.npz
        └── ...
    """

    __slots__ = ("_metadata", "_db_path", "_cache", "_cache_max")

    def __init__(self, db_path: str, cache_size: int = 100) -> None:
        self._db_path = Path(db_path)
        self._cache_max = cache_size
        self._cache: OrderedDict[int, TileData] = OrderedDict()

        meta_path = self._db_path / "metadata.json"
        if meta_path.exists():
            with open(meta_path) as f:
                self._metadata = json.load(f)
            log.info("Loaded tile metadata: %d tiles from %s", len(self._metadata), meta_path)
        else:
            self._metadata = []
            log.warning("No tile metadata found at %s", meta_path)

    @property
    def tile_count(self) -> int:
        return len(self._metadata)

    def get_tile(self, tile_idx: int) -> TileData | None:
        """
        Load a tile and its pre-computed features.

        Returns None if the tile index is out of range or features are missing.
        Uses LRU cache to avoid repeat disk reads.
        """
        if tile_idx < 0 or tile_idx >= len(self._metadata):
            return None

        # Check cache
        if tile_idx in self._cache:
            self._cache.move_to_end(tile_idx)
            return self._cache[tile_idx]

        meta = self._metadata[tile_idx]
        feat_path = self._db_path / f"tile_{tile_idx:04d}_desc.npz"

        if not feat_path.exists():
            return None

        try:
            data = np.load(feat_path, allow_pickle=False)
            raw_kp = data["keypoints"]  # N×4 array: [x, y, size, angle]
            desc = data["descriptors"]  # N×32 (ORB) or N×128 (SIFT)
        except Exception as e:
            log.warning("Failed to load features for tile %d: %s", tile_idx, e)
            return None

        # Reconstruct cv2.KeyPoint objects
        keypoints = [
            cv2.KeyPoint(x=float(row[0]), y=float(row[1]),
                         size=float(row[2]), angle=float(row[3]))
            for row in raw_kp
        ]

        tile = TileData(
            idx=tile_idx,
            lat=float(meta.get("lat", 0.0)),
            lon=float(meta.get("lon", 0.0)),
            zoom=int(meta.get("zoom", 18)),
            tile_size_px=int(meta.get("tile_size_px", 256)),
            resolution_m_per_px=float(meta.get("resolution_m_per_px", 0.597)),
            keypoints=keypoints,
            descriptors=desc,
        )

        # Cache with LRU eviction
        self._cache[tile_idx] = tile
        if len(self._cache) > self._cache_max:
            self._cache.popitem(last=False)

        return tile
