"""
Camera calibration loader.

Loads intrinsic parameters from a .npz file (generated offline
by calibrate_camera.py). Falls back to estimated parameters if
no calibration file exists.
"""

from pathlib import Path

import cv2
import numpy as np


class CameraCalibration:
    """Load camera intrinsics and provide undistortion."""

    __slots__ = ("K", "dist_coeffs", "_undistort_maps", "_calibrated")

    def __init__(
        self,
        camera_matrix: np.ndarray,
        dist_coeffs: np.ndarray,
        calib_file: str | None = None,
    ) -> None:
        self._calibrated = False

        if calib_file and Path(calib_file).exists():
            try:
                data = np.load(calib_file)
                self.K = data["camera_matrix"].astype(np.float64)
                self.dist_coeffs = data["dist_coeffs"].flatten().astype(np.float64)
                self._calibrated = True
            except Exception:
                self.K = camera_matrix.copy()
                self.dist_coeffs = dist_coeffs.copy()
        else:
            self.K = camera_matrix.copy()
            self.dist_coeffs = dist_coeffs.copy()

        self._undistort_maps: tuple | None = None

    @property
    def is_calibrated(self) -> bool:
        return self._calibrated

    def undistort(self, image: np.ndarray) -> np.ndarray:
        """
        Undistort an image using calibration parameters.

        Skips if distortion coefficients are all zero (no calibration).
        Uses pre-computed maps for speed after first call.
        """
        if np.allclose(self.dist_coeffs, 0):
            return image

        if self._undistort_maps is None:
            h, w = image.shape[:2]
            new_K, _ = cv2.getOptimalNewCameraMatrix(
                self.K, self.dist_coeffs, (w, h), 0, (w, h)
            )
            self._undistort_maps = cv2.initUndistortRectifyMap(
                self.K, self.dist_coeffs, None, new_K, (w, h), cv2.CV_16SC2
            )

        return cv2.remap(
            image, self._undistort_maps[0], self._undistort_maps[1],
            cv2.INTER_LINEAR,
        )
