import json
import os
import urllib.error
import urllib.parse
import urllib.request

TRANSLATION_PROVIDER = os.getenv("TRANSLATION_PROVIDER", "mymemory").strip().lower()
MYMEMORY_API_URL = os.getenv(
    "MYMEMORY_API_URL", "https://api.mymemory.translated.net/get"
).strip()
MYMEMORY_EMAIL = os.getenv("MYMEMORY_EMAIL", "").strip()

MAX_CHUNK_CHARS = 450


class TranslationError(RuntimeError):
    """Raised when translation fails or the provider returns an error."""


def _normalize_lang(code: str) -> str:
    cleaned = (code or "").strip()
    if cleaned.lower() == "zh":
        return "zh-CN"
    return cleaned


def _chunk_text(text: str, max_len: int = MAX_CHUNK_CHARS) -> list[str]:
    if len(text) <= max_len:
        return [text]

    chunks = []
    remaining = text
    while remaining:
        if len(remaining) <= max_len:
            chunks.append(remaining)
            break
        split_at = remaining.rfind(" ", 0, max_len)
        if split_at <= 0:
            split_at = max_len
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    return [c for c in chunks if c]


def _translate_mymemory(text: str, source_lang: str, target_lang: str) -> str:
    src = _normalize_lang(source_lang)
    tgt = _normalize_lang(target_lang)
    if src.lower() == tgt.lower():
        return text

    translated_parts = []
    for chunk in _chunk_text(text):
        params = {
            "q": chunk,
            "langpair": f"{src}|{tgt}",
        }
        if MYMEMORY_EMAIL:
            params["de"] = MYMEMORY_EMAIL

        url = f"{MYMEMORY_API_URL}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "speech-to-text-service/1.0"},
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise TranslationError(
                f"Translation provider returned HTTP {exc.code}."
            ) from exc
        except urllib.error.URLError as exc:
            raise TranslationError(
                f"Unable to reach translation provider: {exc.reason}"
            ) from exc
        except Exception as exc:
            raise TranslationError(f"Translation request failed: {exc}") from exc

        if payload.get("quotaFinished"):
            raise TranslationError(
                "Free translation daily quota has been reached. Please try again later."
            )

        status = payload.get("responseStatus")
        if status != 200:
            details = payload.get("responseDetails") or "Unknown provider error."
            raise TranslationError(f"Translation failed ({status}): {details}")

        translated = payload.get("responseData", {}).get("translatedText")
        if not translated:
            raise TranslationError("Translation provider returned an empty response.")

        translated_parts.append(translated)

    return " ".join(translated_parts)


def translate_text(text: str, source_language: str, target_language: str) -> dict:
    cleaned_text = (text or "").strip()
    if not cleaned_text:
        raise ValueError("Transcript text cannot be empty.")

    src = (source_language or "").strip()
    tgt = (target_language or "").strip()
    if not src or not tgt:
        raise ValueError("Both source_language and target_language are required.")

    if TRANSLATION_PROVIDER == "mymemory":
        translated = _translate_mymemory(cleaned_text, src, tgt)
    else:
        raise TranslationError(
            f"Unsupported translation provider: {TRANSLATION_PROVIDER}"
        )

    return {
        "translated_text": translated,
        "source_language": src,
        "target_language": tgt,
        "provider": TRANSLATION_PROVIDER,
    }
