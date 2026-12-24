"""Playwright Chromium browser automation tools (no CAPTCHA/auth bypass)."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote_plus, urlparse

from agent.schemas import PermissionTier, ToolExecutionResult
from security.path_guard import PathGuard
from tools.base import Tool

logger = logging.getLogger(__name__)

_ALLOWED_SCHEMES = {"http", "https"}
_MAX_EXTRACT_CHARS = 8000


def _validate_url(raw_url: str) -> str:
    url = raw_url.strip()
    parsed = urlparse(url)
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES or not parsed.netloc:
        raise ValueError(f"Only valid http/https URLs are allowed (got '{raw_url}').")
    return url


class BrowserSession:
    """Lazy single-page Playwright Chromium controller."""

    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._page = None

    async def _ensure_page(self):
        if self._page is not None and not self._page.is_closed():
            return self._page
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Playwright is not installed. Run: pip install playwright && "
                "playwright install chromium"
            ) from exc

        try:
            self._pw = await async_playwright().start()
            self._browser = await self._pw.chromium.launch(headless=False)
            context = await self._browser.new_context(accept_downloads=True)
            self._page = await context.new_page()
            return self._page
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                f"Failed to launch Chromium browser. Run: playwright install chromium ({exc})"
            ) from exc

    async def open_url(self, url: str) -> dict[str, Any]:
        safe_url = _validate_url(url)
        page = await self._ensure_page()
        await page.goto(safe_url, wait_until="domcontentloaded", timeout=25000)
        return {"url": page.url, "title": await page.title()}

    async def search(self, query: str) -> dict[str, Any]:
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Search query must not be empty.")
        url = f"https://duckduckgo.com/?q={quote_plus(cleaned)}"
        return await self.open_url(url)

    async def extract_text(self, max_chars: int = 5000) -> dict[str, Any]:
        page = await self._ensure_page()
        text = await page.inner_text("body")
        cleaned = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        return {
            "url": page.url,
            "title": await page.title(),
            "char_count": len(cleaned),
            "truncated": len(cleaned) > max_chars,
            "content": cleaned[:max_chars],
        }

    async def fill_form(self, selector: str, value: str, submit: bool = False) -> dict[str, Any]:
        page = await self._ensure_page()
        locator = page.locator(selector).first
        await locator.fill(value, timeout=10000)
        if submit:
            await locator.press("Enter")
        return {"url": page.url, "selector": selector, "submitted": submit}

    async def download(self, url: str, target_dir: str) -> dict[str, Any]:
        safe_url = _validate_url(url)
        page = await self._ensure_page()
        async with page.expect_download(timeout=25000) as download_info:
            await page.goto(safe_url)
        dl = await download_info.value
        dest_path = f"{target_dir}/{dl.suggested_filename}"
        await dl.save_as(dest_path)
        return {"url": safe_url, "saved_to": dest_path, "filename": dl.suggested_filename}

    async def close(self) -> None:
        if self._browser is not None:
            try:
                await self._browser.close()
            except Exception:  # noqa: BLE001
                logger.debug("Ignoring browser close error")
            self._browser = None
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:  # noqa: BLE001
                logger.debug("Ignoring playwright stop error")
            self._pw = None
        self._page = None


def build_browser_tools(
    session: BrowserSession,
    guard: PathGuard,
    timeout_seconds: float = 35.0,
) -> list[Tool]:
    async def _open(args: dict[str, Any]) -> ToolExecutionResult:
        try:
            data = await session.open_url(str(args["url"]))
        except (ValueError, RuntimeError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Opened '{data['url']}' ({data['title']}).",
        )

    async def _search(args: dict[str, Any]) -> ToolExecutionResult:
        try:
            data = await session.search(str(args["query"]))
        except (ValueError, RuntimeError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Searched web for '{args['query']}'.",
        )

    async def _extract(args: dict[str, Any]) -> ToolExecutionResult:
        max_chars = max(200, min(int(args.get("max_chars", 5000)), _MAX_EXTRACT_CHARS))
        try:
            data = await session.extract_text(max_chars=max_chars)
        except (ValueError, RuntimeError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Extracted {data['char_count']} character(s) from '{data['url']}'.",
        )

    async def _fill(args: dict[str, Any]) -> ToolExecutionResult:
        try:
            data = await session.fill_form(
                str(args["selector"]),
                str(args["value"]),
                submit=bool(args.get("submit", False)),
            )
        except (ValueError, RuntimeError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Filled selector '{data['selector']}'.",
        )

    async def _download(args: dict[str, Any]) -> ToolExecutionResult:
        try:
            dest_dir = str(guard.downloads_dir())
            data = await session.download(str(args["url"]), dest_dir)
        except (ValueError, RuntimeError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Downloaded '{data['filename']}' to '{data['saved_to']}'.",
        )

    return [
        Tool(
            name="browser_open",
            description="Open an http/https URL in Chromium. Requires network confirmation.",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string", "description": "Full http/https URL."}},
                "required": ["url"],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.NETWORK,
            timeout_seconds=timeout_seconds,
            handler=_open,
        ),
        Tool(
            name="browser_search",
            description="Search the web via DuckDuckGo in Chromium. Requires network confirmation.",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query."}},
                "required": ["query"],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.NETWORK,
            timeout_seconds=timeout_seconds,
            handler=_search,
        ),
        Tool(
            name="browser_extract",
            description=(
                "Extract visible text from the active Chromium page. Requires confirmation."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "max_chars": {
                        "type": "integer",
                        "description": "Max characters to extract (default 5000, max 8000).",
                    }
                },
                "required": [],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.NETWORK,
            timeout_seconds=timeout_seconds,
            handler=_extract,
        ),
        Tool(
            name="browser_fill_form",
            description=(
                "Fill a form field by CSS selector on the active page. Never bypasses "
                "CAPTCHAs or auth gates. Requires confirmation."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "CSS selector for input field."},
                    "value": {"type": "string", "description": "Value to fill."},
                    "submit": {
                        "type": "boolean",
                        "description": "Press Enter after filling (default false).",
                    },
                },
                "required": ["selector", "value"],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.DESTRUCTIVE,
            timeout_seconds=timeout_seconds,
            handler=_fill,
        ),
        Tool(
            name="browser_download",
            description=(
                "Download a file from an http/https URL into your Downloads folder. "
                "Requires confirmation."
            ),
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string", "description": "Direct download URL."}},
                "required": ["url"],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.DESTRUCTIVE,
            timeout_seconds=timeout_seconds,
            handler=_download,
        ),
    ]
