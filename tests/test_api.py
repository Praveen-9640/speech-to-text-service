import io
import json
import logging
import struct
import urllib.error
import wave
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import MAX_FILE_SIZE, app
from app.translator import _rate_limited_until

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_rate_limit_cooldown():
    _rate_limited_until.clear()
    yield
    _rate_limited_until.clear()


def make_wav(duration_sec: int = 1, sample_rate: int = 16000) -> bytes:
    """Build a minimal silent WAV in memory."""
    buf = io.BytesIO()
    n_frames = sample_rate * duration_sec
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * n_frames, *([0] * n_frames)))
    return buf.getvalue()


def test_health_check():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "message": "Whisper API is running"}


def test_rejects_unsupported_format():
    response = client.post(
        "/transcribe",
        files={"file": ("document.pdf", b"fake content", "application/pdf")},
    )
    assert response.status_code == 400
    assert "Unsupported format" in response.json()["detail"]


def test_rejects_empty_file():
    response = client.post(
        "/transcribe",
        files={"file": ("audio.wav", b"", "audio/wav")},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"]


def test_rejects_oversized_file():
    oversized = b"0" * (MAX_FILE_SIZE + 1)
    response = client.post(
        "/transcribe",
        files={"file": ("audio.wav", oversized, "audio/wav")},
    )
    assert response.status_code == 413
    assert "25 MB" in response.json()["detail"]


def test_transcription_success():
    audio = make_wav()
    mock_result = {
        "text": "hello world",
        "language": "en",
        "duration_seconds": 1.0,
    }
    with patch("app.main.transcribe_audio", return_value=mock_result):
        response = client.post(
            "/transcribe",
            files={"file": ("audio.wav", audio, "audio/wav")},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["text"] == "hello world"
    assert body["language"] == "en"
    assert "duration_seconds" in body


def test_transcription_error_returns_500():
    audio = make_wav()
    with patch("app.main.transcribe_audio", side_effect=RuntimeError("model crash")):
        response = client.post(
            "/transcribe",
            files={"file": ("audio.wav", audio, "audio/wav")},
        )
    assert response.status_code == 500
    assert "Transcription failed" in response.json()["detail"]


def test_translate_success():
    mock_translation = {
        "translated_text": "హలో",
        "source_language": "en",
        "target_language": "te",
        "provider": "google",
    }
    with patch("app.main.translate_text", return_value=mock_translation):
        response = client.post(
            "/translate",
            json={"text": "Hello", "source_language": "en", "target_language": "te"},
        )
    assert response.status_code == 200
    assert response.json() == mock_translation


def test_translate_rejects_empty_text():
    response = client.post(
        "/translate",
        json={"text": "   ", "source_language": "en", "target_language": "te"},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_translate_handles_provider_429_gracefully(caplog):
    err_429 = urllib.error.HTTPError(
        url="https://example.com",
        code=429,
        msg="Too Many Requests",
        hdrs=None,
        fp=None,
    )
    with caplog.at_level(logging.WARNING, logger="app.translator"):
        with patch("app.translator.urllib.request.urlopen", side_effect=err_429):
            response = client.post(
                "/translate",
                json={"text": "SecretUserTranscript", "source_language": "en", "target_language": "te"},
            )
    assert response.status_code == 502
    assert "temporarily unavailable or rate-limited" in response.json()["detail"].lower()
    assert "provider=google http_status=429" in caplog.text
    assert "provider=google_clients5 http_status=429" in caplog.text
    assert "provider=mymemory http_status=429" in caplog.text
    assert "Triggering translation fallback: failed_provider=google next_provider=google_clients5" in caplog.text
    assert "SecretUserTranscript" not in caplog.text


def test_translate_falls_back_to_google_clients5(caplog):
    err_429 = urllib.error.HTTPError(
        url="https://translate.googleapis.com",
        code=429,
        msg="Too Many Requests",
        hdrs=None,
        fp=None,
    )
    clients5_resp = MagicMock()
    clients5_resp.status = 200
    clients5_resp.read.return_value = json.dumps(["హలో"]).encode("utf-8")
    clients5_cm = MagicMock()
    clients5_cm.__enter__.return_value = clients5_resp

    with caplog.at_level(logging.INFO, logger="app.translator"):
        with patch(
            "app.translator.urllib.request.urlopen",
            side_effect=[err_429, clients5_cm],
        ):
            response = client.post(
                "/translate",
                json={"text": "Hello", "source_language": "en", "target_language": "te"},
            )

    assert response.status_code == 200
    body = response.json()
    assert body["translated_text"] == "హలో"
    assert body["provider"] == "google_clients5"
    assert "provider=google http_status=429" in caplog.text
    assert "Translation succeeded: provider=google_clients5" in caplog.text


def test_translate_falls_back_to_mymemory_after_timeout(caplog):
    err_429 = urllib.error.HTTPError(
        url="https://translate.googleapis.com",
        code=429,
        msg="Too Many Requests",
        hdrs=None,
        fp=None,
    )
    mymemory_resp = MagicMock()
    mymemory_resp.status = 200
    mymemory_resp.read.return_value = json.dumps(
        {
            "responseStatus": 200,
            "quotaFinished": False,
            "responseData": {"translatedText": "హలో"},
        }
    ).encode("utf-8")
    mymemory_cm = MagicMock()
    mymemory_cm.__enter__.return_value = mymemory_resp

    with caplog.at_level(logging.INFO, logger="app.translator"):
        with patch(
            "app.translator.urllib.request.urlopen",
            side_effect=[err_429, TimeoutError("timed out"), mymemory_cm],
        ):
            response = client.post(
                "/translate",
                json={"text": "Hello", "source_language": "en", "target_language": "te"},
            )

    assert response.status_code == 200
    body = response.json()
    assert body["translated_text"] == "హలో"
    assert body["provider"] == "mymemory"
    assert "provider=google_clients5 error=timeout" in caplog.text
    assert "Translation succeeded: provider=mymemory" in caplog.text


def test_translate_handles_invalid_json_without_crashing(caplog):
    bad_resp = MagicMock()
    bad_resp.status = 200
    bad_resp.read.return_value = b"<html>CAPTCHA</html>"
    bad_cm = MagicMock()
    bad_cm.__enter__.return_value = bad_resp

    with caplog.at_level(logging.WARNING, logger="app.translator"):
        with patch("app.translator.urllib.request.urlopen", return_value=bad_cm):
            response = client.post(
                "/translate",
                json={"text": "Hello", "source_language": "en", "target_language": "te"},
            )

    assert response.status_code == 502
    assert "error=invalid_json" in caplog.text


def test_translate_uses_gemini_when_key_configured(monkeypatch, caplog):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-secret-gemini-key-123")
    gemini_resp = MagicMock()
    gemini_resp.status = 200
    gemini_resp.read.return_value = json.dumps(
        {
            "candidates": [
                {"content": {"parts": [{"text": "హలో"}]}}
            ]
        }
    ).encode("utf-8")
    gemini_cm = MagicMock()
    gemini_cm.__enter__.return_value = gemini_resp

    with caplog.at_level(logging.INFO, logger="app.translator"):
        with patch("app.translator.urllib.request.urlopen", return_value=gemini_cm) as mock_open:
            response = client.post(
                "/translate",
                json={"text": "Hello", "source_language": "en", "target_language": "te"},
            )

    req_obj = mock_open.call_args[0][0]
    assert req_obj.full_url.startswith("https://generativelanguage.googleapis.com/v1beta/models/")
    assert req_obj.get_header("X-goog-api-key") == "AIza-secret-gemini-key-123"
    assert response.status_code == 200
    assert response.json()["translated_text"] == "హలో"
    assert response.json()["provider"] == "gemini"
    assert "AIza-secret-gemini-key-123" not in caplog.text


def test_translate_uses_vertex_express_when_aq_key_configured(monkeypatch, caplog):
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.secret-vertex-express-key-789")
    gemini_resp = MagicMock()
    gemini_resp.status = 200
    gemini_resp.read.return_value = json.dumps(
        {
            "candidates": [
                {"content": {"parts": [{"text": "హలో"}]}}
            ]
        }
    ).encode("utf-8")
    gemini_cm = MagicMock()
    gemini_cm.__enter__.return_value = gemini_resp

    with caplog.at_level(logging.INFO, logger="app.translator"):
        with patch("app.translator.urllib.request.urlopen", return_value=gemini_cm) as mock_open:
            response = client.post(
                "/translate",
                json={"text": "Hello", "source_language": "en", "target_language": "te"},
            )

    req_obj = mock_open.call_args[0][0]
    req_body = json.loads(req_obj.data.decode("utf-8"))
    assert req_obj.full_url.startswith("https://aiplatform.googleapis.com/v1/publishers/google/models/")
    assert req_obj.get_header("X-goog-api-key") == "AQ.secret-vertex-express-key-789"
    assert req_body["contents"][0]["role"] == "user"
    assert response.status_code == 200
    assert response.json()["translated_text"] == "హలో"
    assert response.json()["provider"] == "gemini"
    assert "AQ.secret-vertex-express-key-789" not in caplog.text


@pytest.mark.parametrize("status_code", [400, 401, 403, 429])
def test_translate_gemini_http_errors_fall_back_and_log_safely(monkeypatch, caplog, status_code):
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.secret-vertex-express-key-789")
    http_err = urllib.error.HTTPError(
        url="https://aiplatform.googleapis.com",
        code=status_code,
        msg="Error",
        hdrs=None,
        fp=None,
    )
    google_resp = MagicMock()
    google_resp.status = 200
    google_resp.read.return_value = json.dumps([[["హలో", "Hello"]]]).encode("utf-8")
    google_cm = MagicMock()
    google_cm.__enter__.return_value = google_resp

    with caplog.at_level(logging.WARNING, logger="app.translator"):
        with patch("app.translator.urllib.request.urlopen", side_effect=[http_err, google_cm]):
            response = client.post(
                "/translate",
                json={"text": "SecretTranscriptText", "source_language": "en", "target_language": "te"},
            )

    assert response.status_code == 200
    assert response.json()["provider"] == "google"
    assert f"provider=gemini http_status={status_code}" in caplog.text
    assert "mode=vertex_express" in caplog.text
    assert "AQ.secret-vertex-express-key-789" not in caplog.text
    assert "SecretTranscriptText" not in caplog.text


def test_translate_uses_azure_when_key_configured(monkeypatch, caplog):
    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "secret-azure-key-456")
    azure_resp = MagicMock()
    azure_resp.status = 200
    azure_resp.read.return_value = json.dumps(
        [{"translations": [{"text": "హలో"}]}]
    ).encode("utf-8")
    azure_cm = MagicMock()
    azure_cm.__enter__.return_value = azure_resp

    with caplog.at_level(logging.INFO, logger="app.translator"):
        with patch("app.translator.urllib.request.urlopen", return_value=azure_cm):
            response = client.post(
                "/translate",
                json={"text": "Hello", "source_language": "en", "target_language": "te"},
            )

    assert response.status_code == 200
    assert response.json()["translated_text"] == "హలో"
    assert response.json()["provider"] == "azure"
    assert "secret-azure-key-456" not in caplog.text


def test_translate_403_logs_redacted_error_detail(monkeypatch, caplog):
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.secret-vertex-key-999")
    err_body = io.BytesIO(
        json.dumps(
            {
                "error": {
                    "code": 403,
                    "status": "PERMISSION_DENIED",
                    "message": "API key AQ.secret-vertex-key-999 lacks permission on aiplatform.googleapis.com",
                }
            }
        ).encode("utf-8")
    )
    err_403 = urllib.error.HTTPError(
        url="https://aiplatform.googleapis.com",
        code=403,
        msg="Forbidden",
        hdrs=None,
        fp=err_body,
    )
    google_resp = MagicMock()
    google_resp.status = 200
    google_resp.read.return_value = json.dumps([[["హలో", "Hello"]]]).encode("utf-8")
    google_cm = MagicMock()
    google_cm.__enter__.return_value = google_resp

    with caplog.at_level(logging.WARNING, logger="app.translator"):
        with patch("app.translator.urllib.request.urlopen", side_effect=[err_403, google_cm]):
            response = client.post(
                "/translate",
                json={"text": "Hello", "source_language": "en", "target_language": "te"},
            )

    assert response.status_code == 200
    assert "detail=PERMISSION_DENIED:" in caplog.text
    assert "[REDACTED]" in caplog.text
    assert "AQ.secret-vertex-key-999" not in caplog.text


def test_translate_skips_rate_limited_provider_during_cooldown():
    err_429 = urllib.error.HTTPError(
        url="https://translate.googleapis.com",
        code=429,
        msg="Too Many Requests",
        hdrs=None,
        fp=None,
    )
    clients5_resp = MagicMock()
    clients5_resp.status = 200
    clients5_resp.read.return_value = json.dumps(["హలో"]).encode("utf-8")
    clients5_cm = MagicMock()
    clients5_cm.__enter__.return_value = clients5_resp

    with patch(
        "app.translator.urllib.request.urlopen",
        side_effect=[err_429, clients5_cm, clients5_cm],
    ) as mock_open:
        r1 = client.post(
            "/translate",
            json={"text": "Hello", "source_language": "en", "target_language": "te"},
        )
        r2 = client.post(
            "/translate",
            json={"text": "Hello", "source_language": "en", "target_language": "te"},
        )

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["provider"] == "google_clients5"
    assert r2.json()["provider"] == "google_clients5"
    assert mock_open.call_count == 3
