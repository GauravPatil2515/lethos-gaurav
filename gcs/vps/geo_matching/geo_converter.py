"""
Coordinate conversion — pixel to geographic and local NED.

Handles the mapping from tile pixel coordinates to lat/lon
using the tile's known geographic bounds, and from lat/lon
to local NED metres (matching Node A's existing conversion).
"""

import math


def pixel_to_geo(
    px_x: float,
    px_y: float,
    tile_lat: float,
    tile_lon: float,
    tile_size_px: int,
    resolution_m_per_px: float,
) -> tuple[float, float]:
    """
    Convert pixel offset from tile center to geographic coordinates.

    Args:
        px_x, px_y: pixel coordinates within the tile.
        tile_lat, tile_lon: geographic center of the tile.
        tile_size_px: tile width/height in pixels (assumed square).
        resolution_m_per_px: ground resolution in metres per pixel.

    Returns:
        (latitude, longitude) of the point.
    """
    R = 6_371_000.0
    # Offset from tile center in pixels
    dx_px = px_x - tile_size_px / 2.0
    dy_px = px_y - tile_size_px / 2.0

    # Convert to metres (y-axis inverted: pixel-down = south)
    dx_m = dx_px * resolution_m_per_px
    dy_m = -dy_px * resolution_m_per_px  # negative because pixel y increases downward

    # Convert metres to degrees
    dlat = math.degrees(dy_m / R)
    dlon = math.degrees(dx_m / (R * math.cos(math.radians(tile_lat))))

    return tile_lat + dlat, tile_lon + dlon


def geo_to_ned(
    lat: float, lon: float, home_lat: float, home_lon: float
) -> tuple[float, float]:
    """
    Convert geographic coordinates to local NED (North, East) in metres.

    Flat-earth approximation — accurate within ~5 km of home.
    Matches Node A's geodetic_to_ned() in main.rs.
    """
    R = 6_371_000.0
    dn = math.radians(lat - home_lat) * R
    de = math.radians(lon - home_lon) * R * math.cos(math.radians(home_lat))
    return dn, de


def haversine_m(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Great-circle distance in metres."""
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


def zoom_to_resolution(zoom: int, lat: float = 0.0) -> float:
    """
    Approximate ground resolution (m/px) at a given zoom level and latitude.

    Based on OpenStreetMap tile resolution formula.
    """
    return 156543.03 * math.cos(math.radians(lat)) / (2 ** zoom)
