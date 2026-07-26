"""
geo_matching — Geometric verification and sub-tile position refinement for VPS.

Upgrades Node C's coarse tile-level match (±75 m) to sub-tile accuracy (±5–30 m)
via keypoint matching, RANSAC verification, and temporal consistency filtering.

Usage:
    from geo_matching import GeoMatchingPipeline, GeoMatchConfig
    pipeline = GeoMatchingPipeline(GeoMatchConfig())
    result = pipeline.refine(drone_image, candidate_tile_indices)
"""

from .config import GeoMatchConfig
from .pipeline import GeoMatchingPipeline

__all__ = ["GeoMatchConfig", "GeoMatchingPipeline"]
