"""
Geometric verification — RANSAC homography with essential matrix fallback.

Homography works for planar ground (drone looking straight down).
Essential matrix fallback handles non-planar terrain (buildings, hills).
"""

from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass(slots=True)
class VerificationResult:
    """Result of geometric verification."""

    success: bool
    method: str = ""  # "homography" or "essential"
    transform: np.ndarray | None = None  # 3×3 homography or essential matrix
    inlier_mask: np.ndarray | None = None
    inlier_count: int = 0
    inlier_ratio: float = 0.0
    mean_reproj_error: float = float("inf")


class GeometricVerifier:
    """Verify spatial consistency of keypoint matches via RANSAC."""

    __slots__ = ("_reproj_threshold", "_min_inliers", "_camera_matrix")

    def __init__(
        self,
        reproj_threshold: float = 5.0,
        min_inliers: int = 20,
        camera_matrix: np.ndarray | None = None,
    ) -> None:
        self._reproj_threshold = reproj_threshold
        self._min_inliers = min_inliers
        self._camera_matrix = camera_matrix

    def verify(
        self,
        kp_query: list[cv2.KeyPoint],
        kp_train: list[cv2.KeyPoint],
        matches: list[cv2.DMatch],
    ) -> VerificationResult:
        """
        Attempt geometric verification.

        1. Try homography (RANSAC) — works for planar scenes.
        2. If homography fails and camera matrix is available,
           try essential matrix — works for non-planar terrain.
        """
        if len(matches) < self._min_inliers:
            return VerificationResult(success=False)

        src = np.float32(
            [kp_query[m.queryIdx].pt for m in matches]
        ).reshape(-1, 1, 2)
        dst = np.float32(
            [kp_train[m.trainIdx].pt for m in matches]
        ).reshape(-1, 1, 2)

        # --- Try homography first ---
        result = self._try_homography(src, dst, len(matches))
        if result.success:
            return result

        # --- Fallback: essential matrix ---
        if self._camera_matrix is not None:
            result = self._try_essential(src, dst, len(matches))
            if result.success:
                return result

        return VerificationResult(success=False)

    def _try_homography(
        self, src: np.ndarray, dst: np.ndarray, total_matches: int
    ) -> VerificationResult:
        """Estimate homography via RANSAC."""
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, self._reproj_threshold)

        if H is None or mask is None:
            return VerificationResult(success=False)

        inlier_count = int(mask.sum())
        if inlier_count < self._min_inliers:
            return VerificationResult(success=False, inlier_count=inlier_count)

        # Compute reprojection error for inliers
        projected = cv2.perspectiveTransform(src, H)
        errors = np.linalg.norm(
            (projected - dst).reshape(-1, 2), axis=1
        )
        inlier_idx = mask.flatten().astype(bool)
        mean_err = float(np.mean(errors[inlier_idx]))

        return VerificationResult(
            success=True,
            method="homography",
            transform=H,
            inlier_mask=mask,
            inlier_count=inlier_count,
            inlier_ratio=inlier_count / max(total_matches, 1),
            mean_reproj_error=mean_err,
        )

    def _try_essential(
        self, src: np.ndarray, dst: np.ndarray, total_matches: int
    ) -> VerificationResult:
        """Estimate essential matrix via RANSAC (non-planar fallback)."""
        E, mask = cv2.findEssentialMat(
            src, dst, self._camera_matrix, cv2.RANSAC, 0.999, 1.0
        )

        if E is None or mask is None:
            return VerificationResult(success=False)

        inlier_count = int(mask.sum())
        if inlier_count < self._min_inliers:
            return VerificationResult(success=False, inlier_count=inlier_count)

        return VerificationResult(
            success=True,
            method="essential",
            transform=E,
            inlier_mask=mask,
            inlier_count=inlier_count,
            inlier_ratio=inlier_count / max(total_matches, 1),
            mean_reproj_error=0.0,  # not computed for essential
        )
