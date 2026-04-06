"""
Keypoint matching — brute-force with Lowe's ratio test.

Filters ambiguous matches by requiring the best match to be significantly
better than the second-best. Standard approach for aerial geo-matching.
"""

import cv2
import numpy as np


class KeypointMatcher:
    """Match descriptors between drone image and satellite tile."""

    __slots__ = ("_ratio_threshold", "_matcher")

    def __init__(
        self, norm_type: int = cv2.NORM_HAMMING, ratio_threshold: float = 0.75
    ) -> None:
        self._ratio_threshold = ratio_threshold
        self._matcher = cv2.BFMatcher(norm_type, crossCheck=False)

    def match(
        self,
        desc_query: np.ndarray | None,
        desc_train: np.ndarray | None,
    ) -> list[cv2.DMatch]:
        """
        Match descriptors using kNN (k=2) and Lowe's ratio test.

        Returns only matches where best/second-best distance ratio
        is below threshold — rejects ambiguous correspondences.
        """
        if desc_query is None or desc_train is None:
            return []
        if len(desc_query) < 2 or len(desc_train) < 2:
            return []

        try:
            raw = self._matcher.knnMatch(desc_query, desc_train, k=2)
        except cv2.error:
            return []

        good: list[cv2.DMatch] = []
        for pair in raw:
            if len(pair) < 2:
                continue
            m: cv2.DMatch = pair[0]
            n: cv2.DMatch = pair[1]
            if m.distance < self._ratio_threshold * n.distance:
                good.append(m)
        return good
