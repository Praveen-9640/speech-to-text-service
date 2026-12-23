import gc
import os
import tempfile
import threading

import torch
import whisper

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base").strip() or "base"
USE_FP16 = torch.cuda.is_available()

if not USE_FP16:
    torch.set_num_threads(int(os.getenv("TORCH_NUM_THREADS", "1")))

_model = None
_model_lock = threading.Lock()


def get_model():
    """Load and cache the Whisper model once in a thread-safe manner."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                _model = whisper.load_model(WHISPER_MODEL)
    return _model


def transcribe_audio(audio_bytes: bytes, suffix: str = ".wav") -> dict:
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        model = get_model()
        with torch.inference_mode():
            result = model.transcribe(tmp_path, fp16=USE_FP16)
        segments = result.get("segments", [])
        duration = round(segments[-1]["end"], 2) if segments else 0.0
        return {
            "text": result["text"].strip(),
            "language": result["language"],
            "duration_seconds": duration,
        }
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        gc.collect()
