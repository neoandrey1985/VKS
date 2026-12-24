#!/usr/bin/env python3
"""Speech module stays local and fails closed when the model is absent.
Run: python analytics-python/tests/test_transcribe.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analytics-python"))

from app import transcribe as T  # noqa: E402


def main():
    assert T.model_name()
    assert T.transcribe_bytes(b"") == []
    try:
        import faster_whisper  # noqa: F401
        installed = True
    except Exception:
        installed = False
    if not installed:
        try:
            T.transcribe_bytes(b"not-a-recording")
            raise SystemExit("expected ModelUnavailable")
        except T.ModelUnavailable:
            pass
    print("transcribe module ok", "model" if installed else "no-model")


if __name__ == "__main__":
    main()
