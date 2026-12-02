"""OCR — Windows Media.Ocr (winsdk) z fallbackiem na Tesseract.

Żaden obraz nie jest wysyłany do zewnętrznej usługi. Rozpoznanie odbywa się
wyłącznie lokalnie. Jeśli nie ma żadnego backendu, zwracamy jasny błąd.
"""

from __future__ import annotations

import asyncio
import io
import shutil
from dataclasses import dataclass
from typing import Any

from PIL import Image


class OCRUnavailable(RuntimeError):
    """Żaden lokalny silnik OCR nie jest dostępny."""


@dataclass
class OCRResult:
    text: str
    lines: list[str]
    engine: str
    language: str
    word_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "lines": self.lines,
            "engine": self.engine,
            "language": self.language,
            "word_count": self.word_count,
        }


def _to_png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    return buffer.getvalue()


async def _windows_ocr(png: bytes, language: str) -> OCRResult | None:
    try:
        from winsdk.windows.globalization import Language
        from winsdk.windows.graphics.imaging import BitmapDecoder
        from winsdk.windows.media.ocr import OcrEngine
        from winsdk.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    except ImportError:
        return None

    try:
        engine = None
        try:
            engine = OcrEngine.try_create_from_language(Language(language))
        except Exception:
            pass
        if engine is None:
            engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            return None

        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(png)
        await writer.store_async()
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        result = await engine.recognize_async(bitmap)
        lines = [line.text for line in result.lines if getattr(line, "text", "")]
        text = result.text or "\n".join(lines)
        return OCRResult(
            text=text,
            lines=lines,
            engine="windows-media-ocr",
            language=str(getattr(engine, "recognizer_language", None) and engine.recognizer_language.language_tag or language),
            word_count=len(text.split()),
        )
    except Exception:
        return None


def _tesseract_ocr(image: Image.Image, language: str) -> OCRResult | None:
    if not shutil.which("tesseract"):
        return None
    try:
        import pytesseract
    except ImportError:
        return None
    try:
        text = pytesseract.image_to_string(image, lang=language)
    except Exception:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    return OCRResult(
        text=text.strip(),
        lines=lines,
        engine="tesseract",
        language=language,
        word_count=len(text.split()),
    )


def recognize_image(image: Image.Image, language: str = "en-US") -> OCRResult:
    """Lokalne rozpoznanie tekstu. Podnosi OCRUnavailable, gdy brak backendu."""
    png = _to_png_bytes(image)
    result = None
    try:
        result = asyncio.run(_windows_ocr(png, language))
    except RuntimeError:
        # już działająca pętla zdarzeń (np. wywołanie z async endpointu)
        try:
            loop = asyncio.new_event_loop()
            result = loop.run_until_complete(_windows_ocr(png, language))
        finally:
            loop.close()
    if result:
        return result

    result = _tesseract_ocr(image, language)
    if result:
        return result

    raise OCRUnavailable(
        "Brak lokalnego silnika OCR. Zainstaluj 'pip install winsdk' (Windows OCR) "
        "albo Tesseract OCR i 'pip install pytesseract'."
    )


def available_engines() -> list[str]:
    engines = []
    try:
        import winsdk  # noqa: F401

        engines.append("windows-media-ocr")
    except ImportError:
        pass
    if shutil.which("tesseract"):
        engines.append("tesseract")
    return engines
