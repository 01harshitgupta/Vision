"""Tests for multilingual Hindi, Hinglish, English detection, wake, exit, and interruptions."""

from __future__ import annotations

from voice.multilingual import (
    analyze_transcript,
    detect_language_tag,
    is_exit_phrase,
    is_interruption_command,
    match_wake_phrase,
    normalize_transcript,
    quick_reply,
    resolve_reply_language,
)


def test_language_detection_english_hindi_hinglish() -> None:
    assert detect_language_tag("Open Chrome and search for JS tutorials") == "en"
    assert detect_language_tag("क्रोम खोलो") == "hi"
    assert detect_language_tag("Chrome kholo aur YouTube open karo") == "hinglish"
    assert detect_language_tag("Ab MrBeast ki latest video chalao") == "hinglish"
    assert detect_language_tag("Mera SearchX project open karke tests run kar do") == "hinglish"
    assert detect_language_tag("क्रोम open करो") == "hinglish"


def test_normalization_preserves_app_names_and_tech_terms() -> None:
    assert "YouTube" in normalize_transcript("you tube par latest mr beast video chalao")
    assert "MrBeast" in normalize_transcript("you tube par latest mr beast video chalao")
    assert "SearchX" in normalize_transcript("mera search x project open karo")
    assert "JARVIS" in normalize_transcript("hey jarvish chrome kholo")
    assert "Chrome" in normalize_transcript("क्रोम खोलो")


def test_wake_word_and_trailing_command() -> None:
    woke, cmd = match_wake_phrase("Hey JARVIS")
    assert woke is True and cmd is None

    woke2, cmd2 = match_wake_phrase("JARVIS suno, Chrome kholo")
    assert woke2 is True
    assert cmd2 == "chrome kholo"

    woke3, cmd3 = match_wake_phrase("hey jarvis open chrome")
    assert woke3 is True
    assert cmd3 == "open chrome"

    woke4, _ = match_wake_phrase("random sentence about weather")
    assert woke4 is False


def test_exit_phrases_english_and_hindi() -> None:
    for phrase in (
        "Goodbye JARVIS",
        "JARVIS band ho jao",
        "JARVIS, abhi ke liye bas",
        "Stop listening",
    ):
        assert is_exit_phrase(phrase) is True, phrase

    assert is_exit_phrase("Open Chrome please") is False


def test_interruption_commands_multilingual() -> None:
    for phrase in (
        "Stop",
        "Stop what you're doing",
        "Ruko",
        "Bas karo",
        "Cancel it",
        "Ye mat karo",
        "Ek minute",
        "रुको",
        "ये मत करो",
    ):
        assert is_interruption_command(phrase) is True, phrase

    # Long normal instructions must NOT trigger accidental interruption
    assert is_interruption_command(
        "Open Chrome and search for a tutorial about how to stop memory leaks in Python"
    ) is False


def test_analyze_transcript_and_reply_language() -> None:
    res = analyze_transcript("Hey JARVIS, Volume thoda kam karo")
    assert res.is_wake_word is True
    assert res.language_tag == "hinglish"
    assert res.command_after_wake == "volume thoda kam karo"

    assert resolve_reply_language("hinglish", "auto") == "hinglish"
    assert resolve_reply_language("hinglish", "en") == "en"
    assert resolve_reply_language("en", "hi") == "hi"
    assert "bataiye" in quick_reply("wake", "hinglish", "auto").lower()
    assert "rok diya" in quick_reply("interrupt", "hinglish", "auto").lower()
    assert "stopped" in quick_reply("interrupt", "en", "en").lower()
