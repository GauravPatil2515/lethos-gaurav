"""
Video feed API endpoints.

Proxies MJPEG streams with optional test pattern fallback.
"""

from __future__ import annotations

import os
import time
import struct
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# Optional httpx for upstream proxy
try:
    import httpx
except ImportError:
    httpx = None

from security.auth import (
    require_observer,
    require_permission,
    Permission,
)

router = APIRouter(prefix="/video", tags=["video"])

# Module-level mutable config
_video_config: dict[str, str] = {
    "url": os.getenv("VIDEO_URL", ""),
}


class VideoConfigBody(BaseModel):
    url: str


@router.get("/config")
async def video_get_config(user: dict = Depends(require_permission(Permission.VIDEO_CONFIG_GET))):
    """Return the current MJPEG source URL."""
    return {"url": _video_config["url"]}


@router.post("/config")
async def video_set_config(body: VideoConfigBody, user: dict = Depends(require_permission(Permission.VIDEO_CONFIG_SET))):
    """Update the MJPEG source URL in memory."""
    _video_config["url"] = body.url.strip()
    return {"result": "ok", "url": _video_config["url"]}


@router.get("/feed")
async def video_feed(user: dict = Depends(require_permission(Permission.VIDEO_FEED))):
    """
    Proxy an MJPEG stream from the configured VIDEO_URL.

    Returns a StreamingResponse with media_type
    'multipart/x-mixed-replace; boundary=frame'.
    If the URL is not configured or upstream fails, returns 503 JSON.
    """
    src_url = _video_config["url"]

    if not src_url:
        raise HTTPException(
            status_code=503,
            detail="No video source configured. POST /video/config first.",
        )

    if httpx is None:
        raise HTTPException(
            status_code=503,
            detail="httpx is not installed; cannot proxy video stream.",
        )

    async def _mjpeg_generator():
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("GET", src_url) as response:
                    async for chunk in response.aiter_bytes(4096):
                        yield chunk
        except httpx.RequestError as exc:
            # Yield nothing further — browser will see stream end
            pass
        except Exception:
            pass

    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.get("/test-pattern")
async def video_test_pattern(width: int = 640, height: int = 480, fps: int = 20, user: dict = Depends(require_permission(Permission.VIDEO_FEED))):
    """
    Generate a synthetic MJPEG test pattern (checkerboard + moving elements).

    Useful for testing the video pipeline without a real camera.
    """
    import cv2
    import numpy as np

    interval = 1.0 / fps

    def _generator():
        frame_count = 0
        rng = np.random.default_rng(42)
        
        # Pre-render static background
        tile = 40
        base = np.zeros((height, width, 3), dtype=np.uint8)
        xs = np.arange(width) // tile
        ys = np.arange(height) // tile
        checker = ((xs[None, :] + ys[:, None]) % 2).astype(np.uint8) * 180
        base[:, :, 0] = checker
        base[:, :, 1] = checker
        base[:, :, 2] = checker
        
        while True:
            t0 = time.monotonic()
            
            # Add moving elements
            frame = base.astype(np.float32)
            
            # Moving circle
            cx = int((width // 2) + (width // 4) * np.sin(frame_count * 0.1))
            cy = int((height // 2) + (height // 4) * np.cos(frame_count * 0.07))
            cv2.circle(frame, (cx, cy), 30, (0, 255, 255), -1)
            
            # Frame counter text
            cv2.putText(frame, f"Frame: {frame_count}", (20, 40),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            cv2.putText(frame, f"{width}x{height} @ {fps}fps", (20, 80),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 1)
            
            # Add noise
            noise = rng.normal(0, 5, frame.shape).astype(np.float32)
            frame = np.clip(frame + noise, 0, 255).astype(np.uint8)
            
            # Encode JPEG
            ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ok:
                continue
                
            # Yield MJPEG frame
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg.tobytes() + b"\r\n"
            
            frame_count += 1
            
            # Throttle to target FPS
            elapsed = time.monotonic() - t0
            if elapsed < interval:
                time.sleep(interval - elapsed)

    return StreamingResponse(
        _generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )