"""Клиент языковой модели через OpenAI-совместимый API.

Подходит для Google Gemini (бесплатный уровень), Groq, OpenRouter и OpenAI —
меняются только LLM_BASE_URL, LLM_MODEL и LLM_API_KEY.
Если ключа нет, приложение работает в офлайн-режиме (поиск + правила без генерации текста).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

PRESETS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.5-flash"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
}


@dataclass
class LLMConfig:
    api_key: str | None = None
    base_url: str | None = None
    model: str | None = None
    temperature: float = 0.1

    @classmethod
    def from_env(cls, secrets: dict | None = None) -> "LLMConfig":
        def get(name: str) -> str | None:
            if secrets and secrets.get(name):
                return str(secrets[name])
            return os.environ.get(name) or None

        provider = (get("LLM_PROVIDER") or "gemini").lower()
        base, model = PRESETS.get(provider, PRESETS["gemini"])
        return cls(
            api_key=get("LLM_API_KEY"),
            base_url=get("LLM_BASE_URL") or base,
            model=get("LLM_MODEL") or model,
        )


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, config: LLMConfig):
        self.config = config
        self._client = None
        if config.api_key:
            from openai import OpenAI

            self._client = OpenAI(api_key=config.api_key, base_url=config.base_url, timeout=60)

    @property
    def available(self) -> bool:
        return self._client is not None

    @property
    def label(self) -> str:
        return self.config.model if self.available else "офлайн-режим"

    def chat(self, system: str, user: str, json_mode: bool = False, max_tokens: int = 4000) -> str:
        if not self.available:
            raise LLMError("API-ключ модели не задан (LLM_API_KEY)")
        kwargs = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._client.chat.completions.create(
                model=self.config.model,
                temperature=self.config.temperature,
                max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                **kwargs,
            )
        except Exception as e:  # сеть, лимиты, неверный ключ
            raise LLMError(f"Ошибка обращения к модели: {e}") from e
        return (resp.choices[0].message.content or "").strip()

    def chat_image_json(self, system: str, text: str, image: bytes, mime: str = "image/png",
                        max_tokens: int = 8000) -> dict:
        """Запрос с изображением (чертёж). Нужна модель с поддержкой картинок, например Gemini."""
        import base64

        if not self.available:
            raise LLMError("API-ключ модели не задан (LLM_API_KEY)")
        url = f"data:{mime};base64," + base64.b64encode(image).decode("ascii")
        try:
            resp = self._client.chat.completions.create(
                model=self.config.model,
                temperature=0.0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": [{"type": "text", "text": text},
                                                       {"type": "image_url", "image_url": {"url": url}}]}],
            )
        except Exception as e:
            raise LLMError(f"Ошибка обращения к модели: {e}") from e
        return parse_json((resp.choices[0].message.content or "").strip())

    def chat_json(self, system: str, user: str, max_tokens: int = 8000) -> dict:
        text = self.chat(system, user, json_mode=True, max_tokens=max_tokens)
        return parse_json(text)


def _close_truncated(text: str) -> str:
    """Закрывает JSON, оборванный на середине (ответ модели упёрся в лимит токенов).

    Отбрасывает недописанный последний элемент и дописывает недостающие скобки.
    """
    stack, in_str, esc, last_ok = [], False, False, 0
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if stack:
                stack.pop()
            last_ok = i + 1
        elif ch == ",":
            last_ok = i
    # заново считаем открытые скобки в обрезанной части
    head = text[:last_ok].rstrip().rstrip(",")
    stack, in_str, esc = [], False, False
    for ch in head:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]" and stack:
            stack.pop()
    return head + "".join("}" if c == "{" else "]" for c in reversed(stack))


def parse_json(text: str) -> dict:
    """Достаёт JSON из ответа модели, даже если он обёрнут в ```json ...``` или оборван."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)(?:```|$)", text, re.S)
    if m:
        text = m.group(1)
    start = text.find("{")
    if start == -1:
        raise LLMError("Модель не вернула JSON")
    body = text[start:]
    end = body.rfind("}")
    for candidate in (body[: end + 1] if end != -1 else body, _close_truncated(body)):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            continue
    raise LLMError("Некорректный JSON от модели")
