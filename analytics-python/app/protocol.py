"""Meeting protocol from a transcript.

When LLM_API_KEY is set, the text goes to the configured cloud model
(YandexGPT, GigaChat or an OpenAI-compatible endpoint). Without a key, or if
the cloud call fails, a local template is built from the same transcript.
The recording itself is never sent to the cloud.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

ACTION_RE = re.compile(r"(нужно|сделать|action|задач|поручен|возьм[её]м|договорились)", re.I)
MAX_CHARS = 24000


def provider() -> str:
    raw = (os.getenv("LLM_PROVIDER", "yandex") or "yandex").strip().lower()
    return raw if raw in ("yandex", "gigachat", "openai") else "yandex"


def configured() -> bool:
    return bool((os.getenv("LLM_API_KEY") or "").strip())


def model_name() -> str:
    custom = (os.getenv("LLM_MODEL") or "").strip()
    if custom:
        return custom
    kind = provider()
    if kind == "gigachat":
        return "GigaChat"
    if kind == "openai":
        return "gpt-4o-mini"
    folder = (os.getenv("LLM_FOLDER_ID") or "").strip()
    return f"gpt://{folder}/yandexgpt-lite/latest" if folder else "yandexgpt-lite"


def _clip(text: str) -> str:
    text = (text or "").strip()
    if len(text) <= MAX_CHARS:
        return text
    return text[-MAX_CHARS:]


def template(title: str, transcript: str, draft: str = "") -> str:
    title = (title or "встреча").strip() or "встреча"
    body = _clip(transcript) or _clip(draft)
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    spoken = [ln for ln in lines if not ln.lower().startswith("транскрипт")]
    actions = [ln[:180] for ln in spoken if ACTION_RE.search(ln)][:8]
    tail = spoken[-6:]
    out = [f"Протокол: {title}", "", "Источник: расшифровка на сервере ВКС."]
    if actions:
        out += ["", "Поручения:"]
        out += [f"- {a}" for a in actions]
    if tail:
        out += ["", "Итог:"]
        out += tail
    if not actions and not tail:
        out += ["", "В расшифровке пока нет реплик для итога."]
    return "\n".join(out)


def _prompt(title: str, transcript: str, draft: str) -> str:
    return (
        "Составь протокол встречи на русском языке. "
        "Пиши только по расшифровке, ничего не выдумывай. "
        "Структура: участники, повестка если она звучала, решения, поручения "
        "(кто и что, если имя есть), открытые вопросы, краткий итог.\n\n"
        f"Название: {title or 'встреча'}\n\n"
        f"Черновик протокола:\n{_clip(draft) or 'нет'}\n\n"
        f"Расшифровка:\n{_clip(transcript) or 'нет'}"
    )


def _post_json(url: str, payload: dict, headers: dict, timeout: int = 60) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as res:
        return json.loads(res.read().decode("utf-8"))


def _chat_text(body: dict) -> str:
    choices = body.get("choices") or []
    if choices:
        msg = choices[0].get("message") or {}
        text = str(msg.get("content") or "").strip()
        if text:
            return text
    result = body.get("result") or {}
    alts = result.get("alternatives") or []
    if alts:
        text = str((alts[0].get("message") or {}).get("text") or "").strip()
        if text:
            return text
    raise RuntimeError("пустой ответ модели")


def _yandex(prompt: str) -> str:
    key = os.getenv("LLM_API_KEY", "").strip()
    base = (os.getenv("LLM_BASE_URL") or "https://llm.api.cloud.yandex.net/v1").rstrip("/")
    body = _post_json(
        base + "/chat/completions",
        {
            "model": model_name(),
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "Ты секретарь встречи. Отвечай только текстом протокола."},
                {"role": "user", "content": prompt},
            ],
        },
        {"Authorization": f"Api-Key {key}", "Content-Type": "application/json"},
    )
    return _chat_text(body)


def _openai(prompt: str) -> str:
    key = os.getenv("LLM_API_KEY", "").strip()
    base = (os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    body = _post_json(
        base + "/chat/completions",
        {
            "model": model_name(),
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "Ты секретарь встречи. Отвечай только текстом протокола."},
                {"role": "user", "content": prompt},
            ],
        },
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    return _chat_text(body)


def _gigachat_token() -> str:
    key = os.getenv("LLM_API_KEY", "").strip()
    auth = key if key.lower().startswith("basic ") else f"Basic {key}"
    data = urllib.parse.urlencode({"scope": os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")}).encode("utf-8")
    req = urllib.request.Request(
        "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
        data=data,
        headers={
            "Authorization": auth,
            "Content-Type": "application/x-www-form-urlencoded",
            "RqUID": os.getenv("GIGACHAT_RQUID", "6f0b1291-c7f3-43c6-bb2e-9f3efb2dc98e"),
        },
        method="POST",
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=30, context=ctx) as res:
        body = json.loads(res.read().decode("utf-8"))
    token = str(body.get("access_token") or "").strip()
    if not token:
        raise RuntimeError("GigaChat не выдал токен")
    return token


def _gigachat(prompt: str) -> str:
    token = _gigachat_token()
    base = (os.getenv("LLM_BASE_URL") or "https://gigachat.devices.sberbank.ru/api/v1").rstrip("/")
    body = _post_json(
        base + "/chat/completions",
        {
            "model": model_name(),
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "Ты секретарь встречи. Отвечай только текстом протокола."},
                {"role": "user", "content": prompt},
            ],
        },
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    return _chat_text(body)


def generate(title: str, transcript: str, draft: str = "") -> dict:
    """Return {text, model, source}. source is cloud or template."""
    local = template(title, transcript, draft)
    if not configured():
        return {"text": local, "model": "template", "source": "template"}
    prompt = _prompt(title, transcript, draft)
    try:
        kind = provider()
        if kind == "gigachat":
            text = _gigachat(prompt)
        elif kind == "openai":
            text = _openai(prompt)
        else:
            text = _yandex(prompt)
        text = (text or "").strip()
        if not text:
            raise RuntimeError("пустой протокол")
        return {"text": text[:20000], "model": model_name(), "source": "cloud"}
    except (urllib.error.URLError, TimeoutError, RuntimeError, ValueError, KeyError, json.JSONDecodeError):
        return {"text": local, "model": "template", "source": "template"}
