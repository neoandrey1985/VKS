#!/usr/bin/env python3
"""Speech module stays local and fails closed when the model is absent.
Run: python analytics-python/tests/test_transcribe.py
"""
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analytics-python"))

from app import transcribe as T  # noqa: E402


def main():
    os.environ["ASR_ENGINE"] = "gigaam"
    assert T.engine_name() == "gigaam"
    assert T.model_name().startswith("gigaam-v3")
    assert T.transcribe_bytes(b"") == []
    try:
        import onnx_asr  # noqa: F401
        giga = True
    except Exception:
        giga = False
    try:
        import faster_whisper  # noqa: F401
        whisper = True
    except Exception:
        whisper = False
    if not giga and not whisper:
        try:
            T.transcribe_bytes(b"not-a-recording")
            raise SystemExit("expected ModelUnavailable")
        except T.ModelUnavailable:
            pass
    print("transcribe module ok", "gigaam" if giga else ("whisper" if whisper else "no-model"))


if __name__ == "__main__":
    main()
