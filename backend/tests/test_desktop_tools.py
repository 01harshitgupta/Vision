"""Tests for Phase 2 desktop automation tools and ActionVerifier."""

from __future__ import annotations

from agent.schemas import ToolExecutionResult
from agent.verifier import ActionVerifier
from tools.keyboard_mouse import build_click_tool, build_press_keys_tool, build_type_text_tool
from tools.screenshot import build_screenshot_tool
from tools.ui_automation import build_close_app_tool, build_focus_window_tool, build_read_ui_tool


async def test_screenshot_tool_validates_region_and_runs() -> None:
    def fake_capture(region):
        return {
            "width": 800,
            "height": 600,
            "format": "jpeg",
            "size_bytes": 1234,
            "image_data_url": "data:image/jpeg;base64,AAAA",
            "region": region,
        }

    tool = build_screenshot_tool(capture_fn=fake_capture)
    bad = await tool.execute({"region": [0, 0, -5, 10]})
    assert not bad.success

    good = await tool.execute({})
    assert good.success
    assert good.data["size_bytes"] == 1234


async def test_ui_automation_tools() -> None:
    focus = build_focus_window_tool(focus_fn=lambda title: {"title": title, "handle": 10})
    assert (await focus.execute({"title": "Notepad"})).success

    read_ui = build_read_ui_tool(
        read_fn=lambda title, limit: {
            "window_title": title or "Active",
            "element_count": 2,
            "elements": [{"name": "File", "control_type": "MenuItem"}],
        }
    )
    res = await read_ui.execute({"title": "Notepad", "max_elements": 10})
    assert res.success
    assert res.data["element_count"] == 2

    close_app = build_close_app_tool(
        close_fn=lambda title: {"closed_count": 1, "titles": [title]}
    )
    assert close_app.permission_tier.value == "write"
    assert (await close_app.execute({"title": "Notepad"})).success


async def test_keyboard_and_mouse_validation() -> None:
    typed: list[tuple[str, float, bool]] = []
    type_tool = build_type_text_tool(
        type_fn=lambda text, interval, enter: typed.append((text, interval, enter))
        or {"length": len(text), "pressed_enter": enter}
    )
    assert type_tool.permission_tier.value == "write"
    too_long = await type_tool.execute({"text": "a" * 2005})
    assert not too_long.success
    assert (await type_tool.execute({"text": "hi", "press_enter": True})).success
    assert typed[0][0] == "hi"

    press_tool = build_press_keys_tool(press_fn=lambda keys: {"keys": keys})
    assert not (await press_tool.execute({"keys": []})).success
    assert not (await press_tool.execute({"keys": ["a", "b", "c", "d", "e"]})).success
    assert (await press_tool.execute({"keys": ["ctrl", "s"]})).success

    click_tool = build_click_tool(
        click_fn=lambda x, y, button, clicks: {"x": x, "y": y, "button": button, "clicks": clicks}
    )
    assert not (await click_tool.execute({"x": 10, "y": 10, "button": "side"})).success
    assert not (await click_tool.execute({"x": 10, "y": 10, "clicks": 5})).success
    assert (await click_tool.execute({"x": 100, "y": 200})).success


async def test_action_verifier_checks_outcomes() -> None:
    verifier = ActionVerifier(
        pid_check=lambda pid: pid == 100,
        foreground_check=lambda q: (q.lower() == "notepad", "Untitled - Notepad"),
    )

    ok_launch = await verifier.verify(
        "launch_app",
        {"app_name": "notepad"},
        ToolExecutionResult(success=True, data={"pid": 100, "app_name": "notepad"}),
    )
    assert ok_launch.passed
    assert "PID 100" in ok_launch.evidence

    bad_focus = await verifier.verify(
        "focus_window",
        {"title": "Chrome"},
        ToolExecutionResult(success=True, data={"title": "Chrome"}),
    )
    assert not bad_focus.passed

    ok_focus = await verifier.verify(
        "focus_window",
        {"title": "Notepad"},
        ToolExecutionResult(success=True, data={"title": "Notepad"}),
    )
    assert ok_focus.passed

    ok_shot = await verifier.verify(
        "screenshot",
        {},
        ToolExecutionResult(
            success=True, data={"width": 1280, "height": 720, "size_bytes": 5000}
        ),
    )
    assert ok_shot.passed
