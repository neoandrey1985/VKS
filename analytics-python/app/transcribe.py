"""Local speech recognition for a meeting recording.

Default engine is GigaAM v3 (ONNX, CPU, int8). Audio stays on this server.
faster-whisper remains the fallback when GigaAM is not installed or fails to load.
If neither model is available, the caller keeps the browser draft.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading

_lock = threading.Lock()
_giga = None
_whisper = None
_engine = ""


class ModelUnavailable(RuntimeError):
    pass


def engine_name() -> str:
    raw = (os.getenv("ASR_ENGINE", "gigaam") or "gigaam").strip().lower()
    return raw if raw in ("gigaam", "whisper") else "gigaam"


def model_name() -> str:
    if engine_name() == "whisper" or _engine == "whisper":
        return os.getenv("WHISPER_MODEL", "base").strip() or "base"
    return os.getenv("GIGAAM_MODEL", "gigaam-v3-e2e-ctc").strip() or "gigaam-v3-e2e-ctc"


def cache_dir() -> str:
    return os.getenv("WHISPER_CACHE", "/tmp/whisper").strip() or "/tmp/whisper"


def _hf_home() -> None:
    cache = cache_dir()
    os.makedirs(cache, exist_ok=True)
    os.environ.setdefault("HF_HOME", cache)
    os.environ.setdefault("HUGGINGFACE_HUB_CACHE", cache)


def _load_gigaam():
    global _giga, _engine
    if _giga is not None:
        return _giga
    with _lock:
        if _giga is not None:
            return _giga
        try:
            import onnx_asr
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailable("GigaAM не установлена") from exc
        _hf_home()
        name = os.getenv("GIGAAM_MODEL", "gigaam-v3-e2e-ctc").strip() or "gigaam-v3-e2e-ctc"
        quant = os.getenv("GIGAAM_QUANT", "int8").strip() or "int8"
        try:
            asr = onnx_asr.load_model(name, quantization=quant, providers=["CPUExecutionProvider"])
            vad = onnx_asr.load_vad("silero-vad")
            _giga = asr.with_vad(vad)
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailable("GigaAM не загрузилась") from exc
        _engine = "gigaam"
        return _giga


def _load_whisper():
    global _whisper, _engine
    if _whisper is not None:
        return _whisper
    with _lock:
        if _whisper is not None:
            return _whisper
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailable("модель распознавания не установлена") from exc
        name = os.getenv("WHISPER_MODEL", "base").strip() or "base"
        cache = cache_dir()
        os.makedirs(cache, exist_ok=True)
        device = os.getenv("WHISPER_DEVICE", "cpu").strip() or "cpu"
        compute = os.getenv("WHISPER_COMPUTE", "int8").strip() or "int8"
        try:
            _whisper = WhisperModel(name, device=device, compute_type=compute, download_root=cache)
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailable("модель распознавания не загрузилась") from exc
        _engine = "whisper"
        return _whisper


def _load():
    if engine_name() == "whisper":
        return ("whisper", _load_whisper())
    try:
        return ("gigaam", _load_gigaam())
    except ModelUnavailable:
        return ("whisper", _load_whisper())


def _to_wav(src: str, dst: str) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ModelUnavailable("ffmpeg не установлен")
    proc = subprocess.run(
        [ffmpeg, "-y", "-i", src, "-ac", "1", "-ar", "16000", "-f", "wav", dst],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if proc.returncode != 0 or not os.path.isfile(dst) or os.path.getsize(dst) < 44:
        raise ModelUnavailable("запись не удалось прочитать")


def _gigaam_segments(model, wav: str) -> list[dict]:
    out = []
    for seg in model.recognize(wav):
        text = str(getattr(seg, "text", "") or "").strip()
        if not text:
            continue
        out.append({
            "start": round(float(getattr(seg, "start", 0) or 0), 2),
            "end": round(float(getattr(seg, "end", 0) or 0), 2),
            "text": text[:500],
        })
    return out


def _whisper_segments(model, path: str, language: str) -> list[dict]:
    segments, _info = model.transcribe(path, language=language or "ru", vad_filter=True)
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


def transcribe_bytes(data: bytes, language: str = "ru") -> list[dict]:
    """Return [{start, end, text}] for one recording. Raises ModelUnavailable."""
    if not data:
        return []
    kind, model = _load()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "rec.webm")
        with open(src, "wb") as fh:
            fh.write(data)
        if kind == "gigaam":
            wav = os.path.join(tmp, "rec.wav")
            _to_wav(src, wav)
            return _gigaam_segments(model, wav)
        return _whisper_segments(model, src, language)
