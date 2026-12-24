"""Appel à l'API Gemini (offre gratuite), avec des modèles de secours si le premier est saturé."""
from __future__ import annotations

import json
import logging
import os
import time

import httpx

log = logging.getLogger(__name__)
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MODELS = tuple(
    m.strip() for m in os.environ.get("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.8-flash").split(",") if m.strip()
)


THINKING = os.environ.get("GEMINI_THINKING", "low")


class LLMError(Exception):
    """Message destiné à l'utilisateur, sans détail technique."""


class QuotaError(LLMError):
    pass


class Gemini:
    def __init__(self, key: str, models: tuple[str, ...] = MODELS, client: httpx.Client | None = None, thinking: str = THINKING) -> None:
        self.key, self.models, self.thinking = key, models, thinking
        self.client = client or httpx.Client(timeout=httpx.Timeout(20, connect=8))

    def json(self, system: str, user: str, schema: dict) -> tuple[dict, str]:
        """Renvoie la réponse au format demandé et le nom du modèle qui a répondu."""
        body = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "maxOutputTokens": 4096,
                "thinkingConfig": {"thinkingLevel": self.thinking},
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            },
        }
        quota = False
        for model in self.models:
            for attempt in range(2):
                try:
                    # La clé passe dans un en-tête, jamais dans l'adresse : elle n'apparaît donc pas dans les journaux.
                    r = self.client.post(URL.format(model=model), headers={"x-goog-api-key": self.key}, json=body)
                except httpx.HTTPError as error:
                    log.warning("%s injoignable : %s", model, type(error).__name__)
                    break
                if r.status_code == 200:
                    try:
                        parts = r.json()["candidates"][0]["content"]["parts"]
                        return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought"))), model
                    except (KeyError, IndexError, ValueError):
                        log.warning("%s : réponse illisible", model)
                        continue
                if r.status_code in (400, 401, 403) and "API key" in r.text:
                    raise LLMError("La clé Gemini est refusée. Vérifiez GEMINI_API_KEY.")
                log.warning("%s : erreur %s", model, r.status_code)
                if r.status_code == 429:
                    quota = True
                    break
                if r.status_code < 500:
                    break
                if attempt == 0:
                    time.sleep(1)
        if quota:
            raise QuotaError("La limite gratuite du modèle est atteinte pour le moment.")
        raise LLMError("Le modèle de langage ne répond pas pour le moment.")
