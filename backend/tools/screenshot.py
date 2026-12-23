"""Screenshot capture tool with Pillow compression and bounded size."""

from __future__ import annotations

import asyncio
import base64
import io
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from tools.base import Tool

_MAX_WIDTH = 1280
_JPEG_QUALITY = 80


def _capture_screen_jpeg(region: tuple[int, int, int, int] | None = None) -> dict[str, Any]:
    import pyautogui
    from PIL import Image

    pyautogui.FAILSAFE = True
    shot = pyautogui.screenshot(region=region) if region else pyautogui.screenshot()
    if shot.mode != "RGB":
        shot = shot.convert("RGB")

    original_w, original_h = shot.size
    if shot.width > _MAX_WIDTH:
        ratio = _MAX_WIDTH / shot.width
        shot = shot.resize((_MAX_WIDTH, max(1, int(shot.height * ratio))), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    shot.save(buf, format="JPEG", quality=_JPEG_QUALITY, optimize=True)
    raw_bytes = buf.getvalue()
    encoded = base64.b64encode(raw_bytes).decode("ascii")

    return {
        "width": shot.width,
        "height": shot.height,
        "original_width": original_w,
        "original_height": original_h,
        "format": "jpeg",
        "size_bytes": len(raw_bytes),
        "image_data_url": f"data:image/jpeg;base64,{encoded}",
    }


def build_screenshot_tool(
    capture_fn=_capture_screen_jpeg,
    timeout_seconds: float = 20.0,
) -> Tool:
    async def _handle_screenshot(args: dict[str, Any]) -> ToolExecutionResult:
        region_raw = args.get("region")
        region: tuple[int, int, int, int] | None = None
        if region_raw is not None:
            if (
                not isinstance(region_raw, list)
                or len(region_raw) != 4
                or not all(isinstance(v, int) and v >= 0 for v in region_raw)
                or region_raw[2] <= 0
                or region_raw[3] <= 0
            ):
                return ToolExecutionResult(
                    success=False,
                    error=(
                        "Parameter 'region' must be [left, top, width, height] with positive size."
                    ),
                )
            region = (region_raw[0], region_raw[1], region_raw[2], region_raw[3])

        data = await asyncio.to_thread(capture_fn, region)
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=(
                f"Captured screenshot {data['width']}x{data['height']} "
                f"({data['size_bytes']} bytes)."
            ),
        )

    return Tool(
        name="screenshot",
        description=(
            "Capture a compressed JPEG screenshot of the desktop (or an optional "
            "[left, top, width, height] region) for visual verification."
        ),
        parameters={
            "type": "object",
            "properties": {
                "region": {
                    "type": "array",
                    "description": "Optional [left, top, width, height] region in pixels.",
                }
            },
            "required": [],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle_screenshot,
    )
