"""
Pose estimation — PnP-based 6-DoF camera pose recovery.

Phase 2 module. Uses matched 2D image points and their corresponding
3D world coordinates (from tile geo-transform) to recover the camera's
exact position and orientation.

Requires camera calibration for accurate results.
"""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(slots=True)
class PoseResult:
    """6-DoF pose from PnP solve."""

    success: bool
    x: float = 0.0  # North (metres from home)
    y: float = 0.0  # East (metres from home)
    z: float = 0.0  # Down (metres, negative = up)
    roll: float = 0.0   # radians
    pitch: float = 0.0  # radians
    yaw: float = 0.0    # radians


def _rotation_matrix_to_euler(R: np.ndarray) -> tuple[float, float, float]:
    """Convert 3×3 rotation matrix to (roll, pitch, yaw) in radians."""
    sy = np.sqrt(R[0, 0] ** 2 + R[1, 0] ** 2)
    singular = sy < 1e-6

    if not singular:
        roll = float(np.arctan2(R[2, 1], R[2, 2]))
        pitch = float(np.arctan2(-R[2, 0], sy))
        yaw = float(np.arctan2(R[1, 0], R[0, 0]))
    else:
        roll = float(np.arctan2(-R[1, 2], R[1, 1]))
        pitch = float(np.arctan2(-R[2, 0], sy))
        yaw = 0.0

    return roll, pitch, yaw


class PoseEstimator:
    """Recover camera pose from 2D-3D correspondences using PnP."""

    __slots__ = ("_K", "_dist")

    def __init__(
        self,
        camera_matrix: np.ndarray,
        dist_coeffs: np.ndarray | None = None,
    ) -> None:
        self._K = camera_matrix.astype(np.float64)
        self._dist = (
            dist_coeffs.astype(np.float64)
            if dist_coeffs is not None
            else np.zeros(5, dtype=np.float64)
        )

    def estimate(
        self,
        points_2d: np.ndarray,
        points_3d: np.ndarray,
    ) -> PoseResult:
        """
        Solve PnP for camera pose.

        Args:
            points_2d: Nx2 image points (pixels).
            points_3d: Nx3 world points (metres, NED or local frame).

        Returns:
            PoseResult with position and orientation.
        """
        if len(points_2d) < 4 or len(points_3d) < 4:
            return PoseResult(success=False)

        pts_2d = points_2d.astype(np.float64).reshape(-1, 1, 2)
        pts_3d = points_3d.astype(np.float64).reshape(-1, 1, 3)

        success, rvec, tvec = cv2.solvePnP(
            pts_3d, pts_2d, self._K, self._dist,
            flags=cv2.SOLVEPNP_ITERATIVE,
        )

        if not success:
            return PoseResult(success=False)

        R, _ = cv2.Rodrigues(rvec)
        roll, pitch, yaw = _rotation_matrix_to_euler(R)

        # Camera position in world frame: C = -R^T * t
        cam_pos = (-R.T @ tvec).flatten()

        return PoseResult(
            success=True,
            x=float(cam_pos[0]),
            y=float(cam_pos[1]),
            z=float(cam_pos[2]),
            roll=roll,
            pitch=pitch,
            yaw=yaw,
        )
