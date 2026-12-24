"""Local speech recognition for a meeting recording.

The model stays on this server. faster-whisper is loaded on the first request
and cached under WHISPER_CACHE. If the package or the model is missing, the
caller keeps the browser draft.
"""
from __future__ import annotations

import os
import tempfile
import threading

_lock = threading.Lock()
_model = None


class ModelUnavailable(RuntimeError):
    pass


def model_name() -> str:
    return os.getenv("WHISPER_MODEL", "base").strip() or "base"


def cache_dir() -> str:
    return os.getenv("WHISPER_CACHE", "/tmp/whisper").strip() or "/tmp/whisper"


def _load():
    global _model
    if _model is not None:
        return _model
    with _lock:
        if _model is not None:
            return _model
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailable("модель распознавания не установлена") from exc
        name = model_name()
        cache = cache_dir()
        os.makedirs(cache, exist_ok=True)
        device = os.getenv("WHISPER_DEVICE", "cpu").strip() or "cpu"
        compute = os.getenv("WHISPER_COMPUTE", "int8").strip() or "int8"
        try:
            _model = WhisperModel(name, device=device, compute_type=compute, download_root=cache)
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailable("модель распознавания не загрузилась") from exc
        return _model


def transcribe_bytes(data: bytes, language: str = "ru") -> list[dict]:
    """Return [{start, end, text}] for one recording. Raises ModelUnavailable."""
    if not data:
        return []
    model = _load()
    suffix = ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
        tmp.write(data)
        tmp.flush()
        segments, _info = model.transcribe(tmp.name, language=language or "ru", vad_filter=True)
        out = []
        for seg in segments:
            text = (seg.text or "").strip()
            if not text:
                continue
            out.append({
                "start": round(float(seg.start or 0), 2),
                "end": round(float(seg.end or 0), 2),
                "text": text[:500],
            })
        return out
