import json
import logging
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)
if not logger.handlers and not logging.getLogger().handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:%(name)s:%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

TRANSLATION_PROVIDER = os.getenv("TRANSLATION_PROVIDER", "auto").strip().lower()
MYMEMORY_API_URL = os.getenv(
    "MYMEMORY_API_URL", "https://api.mymemory.translated.net/get"
).strip()
MYMEMORY_EMAIL = os.getenv("MYMEMORY_EMAIL", "").strip()
LIBRETRANSLATE_URL = os.getenv("LIBRETRANSLATE_URL", "").strip().rstrip("/")
LIBRETRANSLATE_API_KEY = os.getenv("LIBRETRANSLATE_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip() or "gemini-2.0-flash"
AZURE_TRANSLATOR_KEY = os.getenv("AZURE_TRANSLATOR_KEY", "").strip()
AZURE_TRANSLATOR_REGION = os.getenv("AZURE_TRANSLATOR_REGION", "").strip()

MAX_CHUNK_CHARS = 450
RATE_LIMIT_COOLDOWN_SECONDS = 60
_rate_limited_until: dict[str, float] = {}
_KEY_PATTERN = re.compile(r"\b(?:AQ\.[A-Za-z0-9._-]+|AIza[A-Za-z0-9_-]+)\b")
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

LANGUAGE_NAMES = {
    "en": "English",
    "te": "Telugu",
    "hi": "Hindi",
    "ta": "Tamil",
    "kn": "Kannada",
    "ml": "Malayalam",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ja": "Japanese",
    "zh": "Chinese (Simplified)",
    "zh-cn": "Chinese (Simplified)",
}


class TranslationError(RuntimeError):
    """Raised when translation fails or all providers are unavailable."""


def _normalize_lang(code: str, provider: str) -> str:
    cleaned = (code or "").strip()
    lower = cleaned.lower()
    if lower == "zh":
        if provider == "azure":
            return "zh-Hans"
        return "zh-CN" if provider in {"google", "google_clients5", "mymemory"} else "zh"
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


def _classify_url_error(provider: str, exc: urllib.error.URLError) -> str:
    reason = exc.reason
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return f"provider={provider} error=timeout"
    return f"provider={provider} error=connection_error reason={type(reason).__name__}"


def _extract_safe_error_detail(exc: urllib.error.HTTPError) -> str:
    """Read a short, key-redacted error summary from an HTTP error response."""
    try:
        raw = exc.read(2048)
    except Exception:
        return ""
    if not raw:
        return ""
    text = raw.decode("utf-8", errors="replace").strip()
    detail = ""
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            err_obj = parsed.get("error")
            if isinstance(err_obj, dict):
                status = err_obj.get("status") or ""
                msg = err_obj.get("message") or ""
                detail = f"{status}: {msg}".strip(": ")
            elif parsed.get("detail") or parsed.get("message"):
                detail = str(parsed.get("detail") or parsed.get("message"))
    except json.JSONDecodeError:
        detail = ""

    if not detail:
        return ""
    redacted = _KEY_PATTERN.sub("[REDACTED]", detail)
    return redacted[:180].replace("\n", " ")


def _perform_request(provider: str, req: urllib.request.Request, timeout: int = 15) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            http_status = getattr(resp, "status", 200)
            raw_body = resp.read().decode("utf-8", errors="replace")
            return http_status, raw_body
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            _rate_limited_until[provider] = time.monotonic() + RATE_LIMIT_COOLDOWN_SECONDS
        safe_detail = _extract_safe_error_detail(exc)
        if safe_detail:
            logger.warning(
                "Translation failed: provider=%s http_status=%s detail=%s",
                provider,
                exc.code,
                safe_detail,
            )
        else:
            logger.warning("Translation failed: provider=%s http_status=%s", provider, exc.code)
        raise TranslationError(f"{provider} returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        logger.warning("Translation failed: %s", _classify_url_error(provider, exc))
        raise TranslationError(f"Unable to reach {provider}.") from exc
    except (TimeoutError, socket.timeout) as exc:
        logger.warning("Translation failed: provider=%s error=timeout", provider)
        raise TranslationError(f"{provider} request timed out.") from exc
    except Exception as exc:
        logger.warning("Translation failed: provider=%s error=%s", provider, type(exc).__name__)
        raise TranslationError(f"{provider} request failed.") from exc


def _parse_json(provider: str, http_status: int, raw_body: str):
    try:
        return json.loads(raw_body)
    except json.JSONDecodeError as exc:
        logger.warning(
            "Translation failed: provider=%s http_status=%s error=invalid_json",
            provider,
            http_status,
        )
        raise TranslationError(f"Invalid JSON response from {provider}.") from exc


def _translate_gemini(text: str, source_lang: str, target_lang: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY", GEMINI_API_KEY).strip()
    if not api_key:
        raise TranslationError("GEMINI_API_KEY is not configured.")

    if source_lang.lower() == target_lang.lower():
        return text

    model_id = os.getenv("GEMINI_MODEL", GEMINI_MODEL).strip() or "gemini-2.0-flash"
    is_vertex_express = api_key.startswith("AQ.")
    mode = "vertex_express" if is_vertex_express else "ai_studio"

    src_name = LANGUAGE_NAMES.get(source_lang.lower(), source_lang)
    tgt_name = LANGUAGE_NAMES.get(target_lang.lower(), target_lang)
    prompt = (
        f"Translate the following text from {src_name} to {tgt_name}. "
        "Return only the translated text with no extra commentary or quotes.\n\n"
        f"{text}"
    )

    if is_vertex_express:
        url = (
            f"https://aiplatform.googleapis.com/v1/publishers/google/models/"
            f"{model_id}:generateContent"
        )
    else:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_id}:generateContent"
        )

    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        http_status, raw_body = _perform_request("gemini", req, timeout=20)
    except TranslationError:
        logger.warning("Gemini request failed: mode=%s model=%s", mode, model_id)
        raise

    payload = _parse_json("gemini", http_status, raw_body)

    try:
        translated = payload["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        logger.warning(
            "Translation failed: provider=gemini mode=%s http_status=%s error=invalid_payload_structure",
            mode,
            http_status,
        )
        raise TranslationError("Unexpected response format from gemini.") from exc

    if not translated:
        logger.warning(
            "Translation failed: provider=gemini mode=%s http_status=%s error=empty_translation",
            mode,
            http_status,
        )
        raise TranslationError("gemini returned an empty translation.")
    return translated


def _translate_azure(text: str, source_lang: str, target_lang: str) -> str:
    api_key = os.getenv("AZURE_TRANSLATOR_KEY", AZURE_TRANSLATOR_KEY).strip()
    if not api_key:
        raise TranslationError("AZURE_TRANSLATOR_KEY is not configured.")

    src = _normalize_lang(source_lang, "azure")
    tgt = _normalize_lang(target_lang, "azure")
    if src.lower() == tgt.lower():
        return text

    params = urllib.parse.urlencode({"api-version": "3.0", "from": src, "to": tgt})
    url = f"https://api.cognitive.microsofttranslator.com/translate?{params}"
    headers = {
        "Ocp-Apim-Subscription-Key": api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    region = os.getenv("AZURE_TRANSLATOR_REGION", AZURE_TRANSLATOR_REGION).strip()
    if region:
        headers["Ocp-Apim-Subscription-Region"] = region

    req = urllib.request.Request(
        url,
        data=json.dumps([{"Text": text}]).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    http_status, raw_body = _perform_request("azure", req, timeout=15)
    payload = _parse_json("azure", http_status, raw_body)

    try:
        translated = payload[0]["translations"][0]["text"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        logger.warning(
            "Translation failed: provider=azure http_status=%s error=invalid_payload_structure",
            http_status,
        )
        raise TranslationError("Unexpected response format from azure.") from exc

    if not translated:
        logger.warning(
            "Translation failed: provider=azure http_status=%s error=empty_translation",
            http_status,
        )
        raise TranslationError("azure returned an empty translation.")
    return translated


def _translate_google(text: str, source_lang: str, target_lang: str) -> str:
    src = _normalize_lang(source_lang, "google")
    tgt = _normalize_lang(target_lang, "google")
    if src.lower() == tgt.lower():
        return text

    translated_parts = []
    for chunk in _chunk_text(text, max_len=1500):
        params = urllib.parse.urlencode(
            {
                "client": "gtx",
                "sl": src,
                "tl": tgt,
                "dt": "t",
                "q": chunk,
            }
        )
        url = f"https://translate.googleapis.com/translate_a/single?{params}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": BROWSER_USER_AGENT, "Accept": "application/json"},
        )
        http_status, raw_body = _perform_request("google", req)
        payload = _parse_json("google", http_status, raw_body)

        if not isinstance(payload, list) or not payload or not isinstance(payload[0], list):
            logger.warning(
                "Translation failed: provider=google http_status=%s error=invalid_payload_structure",
                http_status,
            )
            raise TranslationError("Unexpected response format from google.")

        part = "".join(seg[0] for seg in payload[0] if isinstance(seg, list) and seg and seg[0])
        if not part:
            logger.warning(
                "Translation failed: provider=google http_status=%s error=empty_translation",
                http_status,
            )
            raise TranslationError("google returned an empty translation.")
        translated_parts.append(part)

    return " ".join(translated_parts)


def _translate_google_clients5(text: str, source_lang: str, target_lang: str) -> str:
    src = _normalize_lang(source_lang, "google_clients5")
    tgt = _normalize_lang(target_lang, "google_clients5")
    if src.lower() == tgt.lower():
        return text

    translated_parts = []
    for chunk in _chunk_text(text, max_len=1500):
        params = urllib.parse.urlencode(
            {
                "client": "dict-chrome-ex",
                "sl": src,
                "tl": tgt,
                "q": chunk,
            }
        )
        url = f"https://clients5.google.com/translate_a/t?{params}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": BROWSER_USER_AGENT, "Accept": "application/json"},
        )
        http_status, raw_body = _perform_request("google_clients5", req)
        payload = _parse_json("google_clients5", http_status, raw_body)

        if not isinstance(payload, list) or not payload:
            logger.warning(
                "Translation failed: provider=google_clients5 http_status=%s error=invalid_payload_structure",
                http_status,
            )
            raise TranslationError("Unexpected response format from google_clients5.")

        first = payload[0]
        if isinstance(first, str):
            part = first
        elif isinstance(first, list) and first and isinstance(first[0], str):
            part = first[0]
        else:
            logger.warning(
                "Translation failed: provider=google_clients5 http_status=%s error=invalid_payload_structure",
                http_status,
            )
            raise TranslationError("Unexpected response format from google_clients5.")

        if not part.strip():
            logger.warning(
                "Translation failed: provider=google_clients5 http_status=%s error=empty_translation",
                http_status,
            )
            raise TranslationError("google_clients5 returned an empty translation.")
        translated_parts.append(part.strip())

    return " ".join(translated_parts)


def _translate_mymemory(text: str, source_lang: str, target_lang: str) -> str:
    src = _normalize_lang(source_lang, "mymemory")
    tgt = _normalize_lang(target_lang, "mymemory")
    if src.lower() == tgt.lower():
        return text

    translated_parts = []
    for chunk in _chunk_text(text, max_len=MAX_CHUNK_CHARS):
        params = {
            "q": chunk,
            "langpair": f"{src}|{tgt}",
        }
        if MYMEMORY_EMAIL:
            params["de"] = MYMEMORY_EMAIL

        url = f"{MYMEMORY_API_URL}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "speech-to-text-service/1.0", "Accept": "application/json"},
        )
        http_status, raw_body = _perform_request("mymemory", req)
        payload = _parse_json("mymemory", http_status, raw_body)

        if not isinstance(payload, dict):
            logger.warning(
                "Translation failed: provider=mymemory http_status=%s error=invalid_payload_structure",
                http_status,
            )
            raise TranslationError("Unexpected response format from mymemory.")

        if payload.get("quotaFinished"):
            logger.warning(
                "Translation failed: provider=mymemory http_status=%s error=quota_finished",
                http_status,
            )
            raise TranslationError("mymemory daily quota reached.")

        api_status = payload.get("responseStatus")
        if api_status != 200:
            logger.warning(
                "Translation failed: provider=mymemory http_status=%s api_status=%s",
                http_status,
                api_status,
            )
            raise TranslationError(f"mymemory error ({api_status}).")

        translated = payload.get("responseData", {}).get("translatedText")
        if not translated:
            logger.warning(
                "Translation failed: provider=mymemory http_status=%s error=empty_translation",
                http_status,
            )
            raise TranslationError("mymemory returned an empty translation.")

        translated_parts.append(translated)

    return " ".join(translated_parts)


def _translate_libretranslate(text: str, source_lang: str, target_lang: str) -> str:
    if not LIBRETRANSLATE_URL:
        raise TranslationError("LIBRETRANSLATE_URL is not configured.")

    src = _normalize_lang(source_lang, "libretranslate")
    tgt = _normalize_lang(target_lang, "libretranslate")
    if src.lower() == tgt.lower():
        return text

    body = {
        "q": text,
        "source": src,
        "target": tgt,
        "format": "text",
    }
    if LIBRETRANSLATE_API_KEY:
        body["api_key"] = LIBRETRANSLATE_API_KEY

    req = urllib.request.Request(
        f"{LIBRETRANSLATE_URL}/translate",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    http_status, raw_body = _perform_request("libretranslate", req)
    payload = _parse_json("libretranslate", http_status, raw_body)

    if not isinstance(payload, dict):
        logger.warning(
            "Translation failed: provider=libretranslate http_status=%s error=invalid_payload_structure",
            http_status,
        )
        raise TranslationError("Unexpected response format from libretranslate.")

    translated = payload.get("translatedText")
    if not translated:
        logger.warning(
            "Translation failed: provider=libretranslate http_status=%s error=empty_translation",
            http_status,
        )
        raise TranslationError("libretranslate returned an empty translation.")
    return translated


PROVIDERS = {
    "gemini": _translate_gemini,
    "azure": _translate_azure,
    "google": _translate_google,
    "google_clients5": _translate_google_clients5,
    "mymemory": _translate_mymemory,
    "libretranslate": _translate_libretranslate,
}


def _get_provider_chain() -> list[str]:
    provider_setting = os.getenv("TRANSLATION_PROVIDER", TRANSLATION_PROVIDER).strip().lower()
    if provider_setting == "auto":
        chain = []
        if os.getenv("GEMINI_API_KEY", GEMINI_API_KEY).strip():
            chain.append("gemini")
        if os.getenv("AZURE_TRANSLATOR_KEY", AZURE_TRANSLATOR_KEY).strip():
            chain.append("azure")
        chain.extend(["google", "google_clients5", "mymemory"])
        if os.getenv("LIBRETRANSLATE_URL", LIBRETRANSLATE_URL).strip():
            chain.append("libretranslate")
        return chain

    if provider_setting in PROVIDERS:
        return [provider_setting]

    raise TranslationError(f"Unsupported translation provider: {provider_setting}")


def translate_text(text: str, source_language: str, target_language: str) -> dict:
    cleaned_text = (text or "").strip()
    if not cleaned_text:
        raise ValueError("Transcript text cannot be empty.")

    src = (source_language or "").strip()
    tgt = (target_language or "").strip()
    if not src or not tgt:
        raise ValueError("Both source_language and target_language are required.")

    chain = _get_provider_chain()
    now = time.monotonic()
    active_chain = [
        p for p in chain if _rate_limited_until.get(p, 0.0) <= now
    ]
    if not active_chain:
        active_chain = chain

    for idx, provider_name in enumerate(active_chain):
        try:
            translated = PROVIDERS[provider_name](cleaned_text, src, tgt)
            _rate_limited_until.pop(provider_name, None)
            logger.info(
                "Translation succeeded: provider=%s pair=%s->%s",
                provider_name,
                src,
                tgt,
            )
            return {
                "translated_text": translated,
                "source_language": src,
                "target_language": tgt,
                "provider": provider_name,
            }
        except TranslationError:
            if idx + 1 < len(active_chain):
                logger.warning(
                    "Triggering translation fallback: failed_provider=%s next_provider=%s",
                    provider_name,
                    active_chain[idx + 1],
                )
            continue

    logger.error(
        "All translation providers failed: providers=%s pair=%s->%s",
        ",".join(active_chain),
        src,
        tgt,
    )
    raise TranslationError(
        "Translation service is temporarily unavailable or rate-limited. Please try again in a moment."
    )
