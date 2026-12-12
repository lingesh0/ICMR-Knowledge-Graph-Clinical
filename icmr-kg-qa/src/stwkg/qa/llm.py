"""Minimal OpenAI-compatible chat client (Groq / OpenRouter / Ollama / OpenAI / vLLM).

No SDK lock-in: set STWKG_LLM_BASE_URL, STWKG_LLM_API_KEY, STWKG_LLM_MODEL.
  Groq (free tier):  https://api.groq.com/openai/v1   llama-3.3-70b-versatile
  Ollama (local):    http://localhost:11434/v1          llama3.1:8b / qwen2.5:7b
"""
from __future__ import annotations

import json
import re
import time

import httpx

from ..config import settings


class LLMClient:
    def __init__(self, base_url=None, api_key=None, model=None):
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.llm_api_key
        self.model = model or settings.llm_model

    @property
    def available(self) -> bool:
        return bool(self.api_key) or "localhost" in self.base_url or "127.0.0.1" in self.base_url

    def chat(self, messages: list[dict], max_tokens: int = 900, json_mode: bool = False, retries: int = 3) -> str:
        body = {"model": self.model, "messages": messages, "temperature": settings.llm_temperature,
                "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        for attempt in range(retries):
            try:
                r = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers,
                               timeout=settings.llm_timeout_s)
                if r.status_code == 429 and attempt < retries - 1:   # free-tier rate limits
                    time.sleep(float(r.headers.get("retry-after", 2 ** (attempt + 1))))
                    continue
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"]
            except httpx.HTTPError:
                if attempt == retries - 1:
                    raise
                time.sleep(2 ** attempt)
        return ""

    def chat_json(self, messages: list[dict], max_tokens: int = 1500) -> dict:
        txt = self.chat(messages, max_tokens=max_tokens, json_mode=True)
        m = re.search(r"\{.*\}", txt, re.S)
        return json.loads(m.group(0)) if m else {}
