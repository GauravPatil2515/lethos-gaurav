"""
Feature extraction — ORB keypoints and descriptors.

ORB is used because it runs at ~60 ms on RP5 for 2000 keypoints.
SIFT is 10× slower. SuperPoint upgrade is Phase 4.
"""

import cv2
import numpy as np


class FeatureExtractor:
    """Extract keypoints and descriptors from a single image."""

    __slots__ = ("_detector", "_detector_type")

    def __init__(self, detector_type: str = "ORB", max_keypoints: int = 2000) -> None:
        self._detector_type = detector_type.upper()
        if self._detector_type == "ORB":
            self._detector = cv2.ORB_create(
                nfeatures=max_keypoints,
                scaleFactor=1.2,
                nlevels=8,
                edgeThreshold=31,
                fastThreshold=20,
            )
        elif self._detector_type == "SIFT":
            self._detector = cv2.SIFT_create(nfeatures=max_keypoints)
        else:
            raise ValueError(f"Unsupported detector: {detector_type}")

    def extract(
        self, image: np.ndarray
    ) -> tuple[list[cv2.KeyPoint], np.ndarray | None]:
        """
        Detect keypoints and compute descriptors.

        Args:
            image: BGR or grayscale uint8 image.

        Returns:
            (keypoints, descriptors) — descriptors is None if no keypoints found.
        """
        if image is None or image.size == 0:
            return [], None

        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image

        keypoints, descriptors = self._detector.detectAndCompute(gray, None)
        if not keypoints:
            return [], None
        return list(keypoints), descriptors

    @property
    def norm_type(self) -> int:
        """Return the descriptor norm type for matcher configuration."""
        if self._detector_type == "ORB":
            return cv2.NORM_HAMMING
        return cv2.NORM_L2
