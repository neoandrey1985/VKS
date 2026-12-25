#!/usr/bin/env python3
"""Protocol builder stays on a local template until a cloud key is set.
Run: python analytics-python/tests/test_protocol.py
"""
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analytics-python"))

from app import protocol as P  # noqa: E402


def main():
    os.environ.pop("LLM_API_KEY", None)
    assert not P.configured()
    text = (
        "Транскрипт: планёрка\n"
        "Анна: начинаем\n"
        "Борис: нужно подготовить отчёт к пятнице\n"
        "Анна: договорились\n"
    )
    built = P.generate("Планёрка", text, "черновик")
    assert built["source"] == "template", built
    assert "Планёрка" in built["text"]
    assert "отчёт" in built["text"]
    assert "договорились" in built["text"]
    empty = P.generate("Планёрка", "", "")
    assert "нет реплик" in empty["text"]
    print("protocol module ok", built["source"])


if __name__ == "__main__":
    main()
