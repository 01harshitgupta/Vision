"""Multilingual Hindi, Hinglish, and English transcript analysis & voice helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[a-zA-Z]+")

# Strong Hinglish/Romanized Hindi marker words (avoid ambiguous English collisions)
_HINGLISH_MARKERS = {
    "kholo",
    "khole",
    "khol",
    "kholna",
    "karo",
    "kar",
    "kardo",
    "karni",
    "karna",
    "karke",
    "chala",
    "chalao",
    "chalana",
    "ruko",
    "ruk",
    "rukjao",
    "bas",
    "mat",
    "abhi",
    "ab",
    "aur",
    "par",
    "pe",
    "mein",
    "me",
    "mere",
    "mera",
    "meri",
    "isko",
    "ise",
    "use",
    "usko",
    "thoda",
    "kam",
    "zyada",
    "jyada",
    "band",
    "batao",
    "bataiye",
    "suno",
    "sun",
    "haan",
    "han",
    "nahi",
    "nahin",
    "theek",
    "thik",
    "doosri",
    "dusri",
    "pehli",
    "teesri",
    "gaana",
    "gana",
    "jao",
    "dhoondo",
    "dhundo",
    "dikhao",
    "bhejo",
    "hatao",
    "saaf",
    "kaam",
    "minute",
    "ek",
    "ye",
    "yeh",
    "wo",
    "woh",
    "jo",
    "hai",
    "hain",
    "ho",
    "jaao",
    "rakho",
}

DEFAULT_WAKE_PHRASES = ["hey jarvis", "jarvis suno", "suno jarvis", "hi jarvis"]

DEFAULT_EXIT_PHRASES = [
    "goodbye jarvis",
    "bye jarvis",
    "jarvis band ho jao",
    "jarvis abhi ke liye bas",
    "abhi ke liye bas",
    "stop listening",
    "exit conversation",
    "go to sleep",
    "सो जाओ",
    "बंद हो जाओ",
    "अलविदा जार्विस",
]

_INTERRUPTION_PHRASES = [
    "stop what you're doing",
    "stop what you are doing",
    "cancel it",
    "cancel task",
    "abort task",
    "never mind",
    "ye mat karo",
    "yeh mat karo",
    "bas karo",
    "ruko",
    "ruk jao",
    "band karo",
    "ek minute",
    "wait a second",
    "stop",
    "cancel",
    "रुको",
    "बस करो",
    "ये मत करो",
    "मत करो",
    "रोक दो",
    "बंद करो",
    "एक मिनट",
]

# Common Whisper phonetic variations for tech/app names in Hinglish speech
_NORMALIZATION_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bjarvish\b|\bjarves\b|\bjarviz\b|\bजार्विस\b", re.IGNORECASE), "JARVIS"),
    (re.compile(r"\byou\s*tube\b|\bयूट्यूब\b", re.IGNORECASE), "YouTube"),
    (re.compile(r"\bक्रोम\b|\bchrome\s+browser\b", re.IGNORECASE), "Chrome"),
    (re.compile(r"\bनोटपैड\b|\bnote\s*pad\b", re.IGNORECASE), "Notepad"),
    (re.compile(r"\bvs\s*code\b|\bvee\s*ess\s*code\b", re.IGNORECASE), "VS Code"),
    (re.compile(r"\bsearch\s*x\b|\bसर्चएक्स\b", re.IGNORECASE), "SearchX"),
    (re.compile(r"\bmr\.?\s*beast\b|\bmister\s+beast\b", re.IGNORECASE), "MrBeast"),
    (re.compile(r"\bडाउनलोड्स?\b", re.IGNORECASE), "Downloads"),
    (re.compile(r"\bडेस्कटॉप\b", re.IGNORECASE), "Desktop"),
    (re.compile(r"\bवॉल्यूम\b", re.IGNORECASE), "volume"),
    (re.compile(r"\bफाइल\b", re.IGNORECASE), "file"),
    (re.compile(r"\bफोल्डर\b", re.IGNORECASE), "folder"),
    (re.compile(r"\bवीडियो\b", re.IGNORECASE), "video"),
    (re.compile(r"\bखोलो\b", re.IGNORECASE), "kholo"),
    (re.compile(r"\bचलाओ\b", re.IGNORECASE), "chalao"),
    (re.compile(r"\bसुनो\b", re.IGNORECASE), "suno"),
    (re.compile(r"\bरुको\b", re.IGNORECASE), "ruko"),
]

# Initial vocabulary bias for multilingual faster-whisper (improves Hinglish noun recall)
MULTILINGUAL_INITIAL_PROMPT = (
    "Hey JARVIS, JARVIS suno. Chrome kholo, YouTube open karo, MrBeast ki latest video chalao, "
    "SearchX project, Notepad, Calculator, VS Code, Downloads folder, Desktop, "
    "volume thoda kam karo, band karo, ruko, bas karo, ye mat karo, tests run kar do, "
    "rename karo, organize karo, goodbye JARVIS."
)


@dataclass(frozen=True)
class TranscriptAnalysis:
    original_text: str
    normalized_text: str
    language_tag: str  # "en" | "hi" | "hinglish"
    script: str  # "latin" | "devanagari" | "mixed"
    is_interruption: bool
    is_wake_word: bool
    is_exit_phrase: bool
    command_after_wake: str | None


def detect_script(text: str) -> str:
    has_deva = bool(_DEVANAGARI_RE.search(text))
    has_latin = bool(_LATIN_WORD_RE.search(text))
    if has_deva and has_latin:
        return "mixed"
    if has_deva:
        return "devanagari"
    return "latin"


def detect_language_tag(text: str, whisper_language: str | None = None) -> str:
    """Classify transcript as 'en', 'hi', or 'hinglish'."""
    script = detect_script(text)
    if script == "devanagari":
        return "hi"
    if script == "mixed":
        return "hinglish"

    words = {w.lower() for w in _LATIN_WORD_RE.findall(text)}
    hinglish_hits = words & _HINGLISH_MARKERS
    # Single word like "ruko" or "kholo" is already unmistakably Hinglish
    if hinglish_hits:
        return "hinglish"
    if whisper_language and whisper_language.lower().startswith("hi"):
        return "hinglish"
    return "en"


def normalize_transcript(text: str) -> str:
    """Lightly normalize common app/tech names & phonetic drift without changing intent."""
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return ""
    for pattern, replacement in _NORMALIZATION_REPLACEMENTS:
        cleaned = pattern.sub(replacement, cleaned)
    return " ".join(cleaned.split())


def _compact(text: str) -> str:
    cleaned = text.lower().strip()
    cleaned = re.sub(r"[^\w\s\u0900-\u097F']", " ", cleaned)
    return " ".join(cleaned.split())


def match_wake_phrase(text: str, wake_phrases: list[str] | None = None) -> tuple[bool, str | None]:
    """Return (matched, trailing_command_if_any)."""
    phrases = wake_phrases or DEFAULT_WAKE_PHRASES
    norm = normalize_transcript(text)
    compact = _compact(norm)
    if not compact:
        return False, None

    for raw_phrase in phrases:
        phrase = _compact(normalize_transcript(raw_phrase))
        if not phrase:
            continue
        if compact == phrase:
            return True, None
        prefix = phrase + " "
        if compact.startswith(prefix):
            remainder = compact[len(prefix) :].strip(" ,.-!?")
            return True, remainder or None
    return False, None


def is_exit_phrase(text: str, exit_phrases: list[str] | None = None) -> bool:
    phrases = exit_phrases or DEFAULT_EXIT_PHRASES
    compact = _compact(normalize_transcript(text))
    if not compact:
        return False
    for raw_phrase in phrases:
        p = _compact(normalize_transcript(raw_phrase))
        if p and (compact == p or p in compact):
            return True
    return False


def is_interruption_command(text: str) -> bool:
    """Detect urgent stop/cancel/pause commands in English, Hindi, or Hinglish."""
    compact = _compact(text)
    norm_compact = _compact(normalize_transcript(text))
    if not compact:
        return False
    # Only treat as immediate interruption for short focused utterances (<= 7 words)
    if len(compact.split()) > 7:
        return False
    for phrase in _INTERRUPTION_PHRASES:
        p = _compact(phrase)
        if p and (compact == p or norm_compact == p or compact.startswith(p + " ")):
            return True
        if p and len(p.split()) >= 2 and (p in compact or p in norm_compact):
            return True
    return False


def analyze_transcript(
    raw_text: str,
    *,
    whisper_language: str | None = None,
    wake_phrases: list[str] | None = None,
    exit_phrases: list[str] | None = None,
) -> TranscriptAnalysis:
    normalized = normalize_transcript(raw_text)
    script = detect_script(raw_text)
    lang_tag = detect_language_tag(normalized or raw_text, whisper_language=whisper_language)
    woke, remainder = match_wake_phrase(raw_text, wake_phrases=wake_phrases)
    exiting = is_exit_phrase(raw_text, exit_phrases=exit_phrases)
    interrupting = is_interruption_command(raw_text)
    return TranscriptAnalysis(
        original_text=raw_text.strip(),
        normalized_text=normalized,
        language_tag=lang_tag,
        script=script,
        is_interruption=interrupting,
        is_wake_word=woke,
        is_exit_phrase=exiting,
        command_after_wake=remainder,
    )


def resolve_reply_language(user_language: str, preference: str = "auto") -> str:
    """Choose response language ('en', 'hi', or 'hinglish') from user input & setting."""
    if preference == "hi":
        return "hi"
    if preference == "en":
        return "en"
    return user_language if user_language in ("en", "hi", "hinglish") else "en"


def quick_reply(event: str, user_language: str, preference: str = "auto") -> str:
    """Return short natural spoken reply for lifecycle events."""
    lang = resolve_reply_language(user_language, preference)
    replies = {
        "wake": {
            "en": "Yes, I'm listening.",
            "hi": "जी, बताइए।",
            "hinglish": "Haan, bataiye.",
        },
        "interrupt": {
            "en": "Okay, stopped the task.",
            "hi": "ठीक है, काम रोक दिया।",
            "hinglish": "Theek hai, task rok diya.",
        },
        "exit": {
            "en": "Going back to standby. Say Hey JARVIS when you need me.",
            "hi": "ठीक है, अब स्टैंडबाय में जा रहा हूँ।",
            "hinglish": "Theek hai, standby mein ja raha hoon. Hey JARVIS bol kar bula lena.",
        },
        "timeout": {
            "en": "No command heard, returning to standby.",
            "hi": "कोई निर्देश नहीं मिला, स्टैंडबाय में जा रहा हूँ।",
            "hinglish": "Koi command nahi mila, standby mein ja raha hoon.",
        },
    }
    bucket = replies.get(event, {})
    return bucket.get(lang) or bucket.get("en", "")
