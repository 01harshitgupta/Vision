"""Tests for Playwright browser tool wrappers and URL scheme validation."""

from __future__ import annotations

from pathlib import Path

from security.path_guard import PathGuard
from tools.browser import _validate_url, build_browser_tools


class FakeBrowserSession:
    async def open_url(self, url: str) -> dict:
        _validate_url(url)
        return {"url": url, "title": "Example"}

    async def search(self, query: str) -> dict:
        return {"url": f"https://duckduckgo.com/?q={query}", "title": "Search"}

    async def extract_text(self, max_chars: int = 5000) -> dict:
        return {
            "url": "https://example.com",
            "title": "Example",
            "char_count": 5,
            "content": "Hello",
        }

    async def fill_form(self, selector: str, value: str, submit: bool = False) -> dict:
        return {"url": "https://example.com", "selector": selector, "submitted": submit}

    async def download(self, url: str, target_dir: str) -> dict:
        _validate_url(url)
        return {"url": url, "saved_to": f"{target_dir}/a.pdf", "filename": "a.pdf"}


async def test_browser_tools_enforce_tiers_and_url_scheme(tmp_path: Path) -> None:
    guard = PathGuard(allowed_roots=[tmp_path], blocked_dirs=[])
    tools = {t.name: t for t in build_browser_tools(FakeBrowserSession(), guard)}  # type: ignore[arg-type]

    assert tools["browser_open"].permission_tier.value == "network"
    assert tools["browser_search"].permission_tier.value == "network"
    assert tools["browser_extract"].permission_tier.value == "network"
    assert tools["browser_fill_form"].permission_tier.value == "destructive"
    assert tools["browser_download"].permission_tier.value == "destructive"

    bad_scheme = await tools["browser_open"].execute({"url": "file:///C:/Windows/win.ini"})
    assert not bad_scheme.success

    bad_js = await tools["browser_open"].execute({"url": "javascript:alert(1)"})
    assert not bad_js.success

    good = await tools["browser_open"].execute({"url": "https://example.com"})
    assert good.success
    assert good.data["title"] == "Example"

    search = await tools["browser_search"].execute({"query": "ohms law"})
    assert search.success

    dl = await tools["browser_download"].execute({"url": "https://example.com/a.pdf"})
    assert dl.success
    assert dl.data["filename"] == "a.pdf"
