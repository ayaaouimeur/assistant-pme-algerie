"""Appel à l'API Gemini (offre gratuite), avec des modèles de secours si le premier est saturé."""
from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Iterator

import httpx

log = logging.getLogger(__name__)
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:{method}"
MODELS = tuple(
    m.strip() for m in os.environ.get("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.8-flash").split(",") if m.strip()
)
THINKING = os.environ.get("GEMINI_THINKING", "low")


class LLMError(Exception):
    """Message destiné à l'utilisateur, sans détail technique."""


class QuotaError(LLMError):
    pass


class ModelBusy(Exception):
    """Ce modèle ne répond pas : essayer le suivant."""

    def __init__(self, quota: bool = False) -> None:
        super().__init__("modèle indisponible")
        self.quota = quota


def gave_up(quota: bool) -> LLMError:
    return QuotaError("La limite gratuite du modèle est atteinte pour le moment.") if quota else LLMError("Le modèle de langage ne répond pas pour le moment.")


class Gemini:
    def __init__(self, key: str, models: tuple[str, ...] = MODELS, client: httpx.Client | None = None, thinking: str = THINKING) -> None:
        self.key, self.all_models, self.thinking = key, models, thinking
        self.paused: dict[str, float] = {}  # modèle → moment où sa limite gratuite sera oubliée
        self.client = client or httpx.Client(timeout=httpx.Timeout(9, connect=5))

    def _config(self, **extra) -> dict:
        return {"maxOutputTokens": 4096, "thinkingConfig": {"thinkingLevel": self.thinking}, **extra}

    def _check(self, model: str, status: int, text: str) -> None:
        if status in (400, 401, 403) and "API key" in text:
            raise LLMError("La clé Gemini est refusée. Vérifiez GEMINI_API_KEY.")
        log.warning("%s : erreur %s", model, status)

    @property
    def models(self) -> tuple[str, ...]:
        """Les modèles à essayer, dans l'ordre. Celui qui vient d'atteindre sa limite passe en dernier pendant une minute."""
        now = time.monotonic()
        return tuple(sorted(self.all_models, key=lambda m: self.paused.get(m, 0) > now))

    def stream(self, model: str, system: str, contents: list[dict], tools: list[dict] | None = None) -> Iterator[dict]:
        """Renvoie les morceaux de la réponse au fil de l'eau : texte ou demande d'outil."""
        body = {"system_instruction": {"parts": [{"text": system}]}, "contents": contents, "generationConfig": self._config()}
        if tools:
            body["tools"] = [{"functionDeclarations": tools}]
        for attempt in range(2):
            started = False
            try:
                # La clé passe dans un en-tête, jamais dans l'adresse : elle n'apparaît donc pas dans les journaux.
                with self.client.stream("POST", URL.format(model=model, method="streamGenerateContent?alt=sse"), headers={"x-goog-api-key": self.key}, json=body) as r:
                    if r.status_code != 200:
                        self._check(model, r.status_code, r.read().decode("utf-8", "replace"))
                        if r.status_code >= 500 and attempt == 0:
                            time.sleep(1)
                            continue
                        if r.status_code == 429:
                            self.paused[model] = time.monotonic() + 60
                        raise ModelBusy(quota=r.status_code == 429)
                    for line in r.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        for candidate in json.loads(line[5:]).get("candidates", []):
                            for part in candidate.get("content", {}).get("parts", []):
                                started = True
                                yield part
                    return
            except httpx.TimeoutException as error:  # l'offre gratuite a des lenteurs : le modèle suivant répond plus vite
                log.warning("%s : trop lent", model)
                raise ModelBusy from error
            except (httpx.HTTPError, ValueError) as error:
                log.warning("%s : flux interrompu (%s)", model, type(error).__name__)
                if started or attempt:
                    raise ModelBusy from error
        raise ModelBusy

    def json(self, system: str, user: str, schema: dict) -> tuple[dict, str]:
        """Réponse unique au format demandé, et nom du modèle qui a répondu. Sert aux tests de comparaison."""
        body = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": self._config(responseMimeType="application/json", responseJsonSchema=schema),
        }
        quota = False
        for model in self.models:
            for attempt in range(2):
                try:
                    r = self.client.post(URL.format(model=model, method="generateContent"), headers={"x-goog-api-key": self.key}, json=body)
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
                self._check(model, r.status_code, r.text)
                quota = quota or r.status_code == 429
                if r.status_code < 500:
                    break
                if attempt == 0:
                    time.sleep(1)
        raise gave_up(quota)
