"""Ovozli va matnli TTS (Text-to-Speech) xizmati — Edge-TTS + O'zbekcha talaffuz normalizatori."""

from __future__ import annotations

import io
import re
import edge_tts

from app.config import Settings

_ONES = ["", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz"]
_TENS = ["", "o'n", "yigirma", "o'ttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "to'qson"]


def _under_1000_uz(n: int) -> str:
    parts: list[str] = []
    hundreds, rem = divmod(n, 100)
    if hundreds:
        parts.append("yuz" if hundreds == 1 else f"{_ONES[hundreds]} yuz")
    tens, ones = divmod(rem, 10)
    if tens:
        parts.append(_TENS[tens])
    if ones:
        parts.append(_ONES[ones])
    return " ".join(parts)


def number_to_uzbek_words(n: int) -> str:
    """Butun sonni o'zbek tilidagi so'zlarga o'giradi (masalan: 12000 -> o'n ikki ming)."""
    if n == 0:
        return "nol"
    if n < 0:
        return f"minus {number_to_uzbek_words(-n)}"

    parts: list[str] = []
    millions, rem = divmod(n, 1_000_000)
    if millions:
        parts.append(f"{number_to_uzbek_words(millions)} million")
    thousands, rem = divmod(rem, 1000)
    if thousands:
        parts.append(f"{_under_1000_uz(thousands)} ming")
    if rem:
        parts.append(_under_1000_uz(rem))
    return " ".join(parts)


def _uzbek_ordinal(n: int) -> str:
    word = number_to_uzbek_words(n)
    if word.endswith(("i", "a", "o", "u", "e")):
        return f"{word}nchi"
    return f"{word}inchi"


def prepare_text_for_tts(text: str, language: str = "uz") -> str:
    """TTS dvigateli raqam va belgilarni g'alati o'qimasligi uchun matnni tozalaydi."""
    clean = text.strip()
    # Emojilar va markdown belgilarini olib tashlash
    clean = re.sub(r"[*_`~|]+", " ", clean)
    clean = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]+", " ", clean)
    clean = clean.replace("‘", "'").replace("’", "'").replace("ʻ", "'")

    if language == "uz":
        # Qisqartmalar va birliklar
        clean = re.sub(r"\b0[.,]5\s*L\b", "yarim litr", clean, flags=re.IGNORECASE)
        clean = re.sub(
            r"\b(\d+)[.,]5\s*L\b",
            lambda m: f"{number_to_uzbek_words(int(m.group(1)))} yarim litr",
            clean,
            flags=re.IGNORECASE,
        )
        clean = re.sub(
            r"\b(\d+)\s*L\b",
            lambda m: f"{number_to_uzbek_words(int(m.group(1)))} litr",
            clean,
            flags=re.IGNORECASE,
        )
        clean = re.sub(r"\b(\d+)\s*ml\b", lambda m: f"{number_to_uzbek_words(int(m.group(1)))} millilitr", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\bAI-ofitsiant\b", "sun'iy intellekt ofitsiant", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\bAI\b", "Ey Ay", clean)
        clean = clean.replace("×", " ta ")

        # "#12" -> "raqam o'n ikki"
        clean = re.sub(r"#(\d+)", lambda m: f"raqam {number_to_uzbek_words(int(m.group(1)))}", clean)

        # "5-stol", "95-sonli" -> "beshinchi stol", "to'qson beshinchi sonli"
        clean = re.sub(r"\b(\d+)-(stol|sonli|raqam)\b", lambda m: f"{_uzbek_ordinal(int(m.group(1)))} {m.group(2)}", clean)

        # Son diapazonlari: "15-20" -> "15 20" (minus deb o'qilmasligi uchun)
        clean = re.sub(r"\b(\d+)\s*[-–]\s*(\d+)\b", r"\1 \2", clean)

        # Bo'shliq bilan ajratilgan katta sonlar: "12 000", "1 250 000"
        clean = re.sub(
            r"\b\d{1,3}(?:\s\d{3})+\b",
            lambda m: number_to_uzbek_words(int(m.group(0).replace(" ", ""))),
            clean,
        )

        # O'nlik kasrlar: "1.5" -> "bir butun besh"
        clean = re.sub(
            r"\b(\d+)[.,](\d+)\b",
            lambda m: f"{number_to_uzbek_words(int(m.group(1)))} butun {number_to_uzbek_words(int(m.group(2)))}",
            clean,
        )

        # Oddiy butun sonlar: "48000", "2", "15"
        clean = re.sub(
            r"\b\d+\b",
            lambda m: number_to_uzbek_words(int(m.group(0))),
            clean,
        )

    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def get_voice_candidates(language: str, settings: Settings) -> list[str]:
    """Til uchun asosiy va zaxira Edge-TTS ovozlar ro'yxatini qaytaradi."""
    primary_map = {
        "uz": settings.tts_voice_uz,
        "ru": settings.tts_voice_ru,
        "en": settings.tts_voice_en,
    }
    fallback_map = {
        "uz": ["uz-UZ-MadinaNeural", "uz-UZ-SardorNeural", "en-US-AvaMultilingualNeural"],
        "ru": ["ru-RU-SvetlanaNeural", "ru-RU-DmitryNeural", "en-US-AvaMultilingualNeural", "en-US-AndrewMultilingualNeural"],
        "en": ["en-US-JennyNeural", "en-US-AvaNeural", "en-US-AvaMultilingualNeural"],
    }
    primary = primary_map.get(language, settings.tts_voice_uz)
    candidates: list[str] = []
    for v in [primary, *fallback_map.get(language, [])]:
        if v and v not in candidates:
            candidates.append(v)
    return candidates


async def synthesize_speech_mp3(text: str, language: str, settings: Settings) -> bytes:
    """Matnni tabiiy MP3 ovozga aylantiradi (asosiy ovoz ishlamasa zaxira ovozga o'tadi)."""
    spoken_text = prepare_text_for_tts(text, language)
    if not spoken_text:
        return b""

    last_exc: Exception | None = None
    for voice in get_voice_candidates(language, settings):
        try:
            communicate = edge_tts.Communicate(text=spoken_text, voice=voice, rate="+0%")
            buffer = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    buffer.write(chunk["data"])
            data = buffer.getvalue()
            if data:
                return data
        except Exception as exc:
            last_exc = exc
            continue

    if last_exc is not None:
        raise last_exc
    return b""
