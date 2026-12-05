"""LLM providers behind one small interface: Gemini (cloud) and Ollama (local).

The application stays offline by default. A cloud provider is used only when
``LKS_GENERATOR=gemini`` and ``GEMINI_API_KEY`` are set by the owner. What is
sent: the learner's question (after input guardrails) and the retrieved concept
notes or problem metadata. Personal accepted code is never part of a prompt.

Both providers use plain HTTP (``urllib``) so no vendor SDK is required.
"""

import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

# Chosen on the free tier, 4 December 2026: Flash-Lite answers in about 1 s.
# gemini-3.8-flash returned 503s and gemini-3.6-flash took about 33 s per call.
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_JUDGE_MODEL = "gemini-3.6-flash"
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta"
_RETRYABLE = {429, 500, 502, 503, 504}
# Some APIs sit behind Cloudflare, which rejects urllib's default agent (error 1010).
USER_AGENT = "leetcode-knowledge-system/1.0 (+https://github.com/sachin2967/leetcode-knowledge-system)"


class ProviderError(RuntimeError):
    """The configured provider is unavailable or returned an unusable response."""


@dataclass(frozen=True)
class Completion:
    text: str
    provider: str
    model: str
    cached: bool = False


class Provider(Protocol):
    name: str
    model: str

    def complete(
        self, system: str, prompt: str, *, json_schema: dict | None = None
    ) -> Completion: ...


Transport = Callable[[Request, float], bytes]


def _urlopen_transport(request: Request, timeout: float) -> bytes:
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def _retry_delay(exc: HTTPError, attempt: int) -> float:
    """Honour Retry-After (seconds) when the server sends it; else exponential backoff."""
    header = exc.headers.get("retry-after") if exc.headers else None
    try:
        hinted = float(header) if header is not None else None
    except ValueError:
        hinted = None
    backoff = min(60.0, 2.0 * 2**attempt)
    return min(120.0, max(hinted + 0.5, backoff)) if hinted is not None else backoff


def _error_detail(exc: HTTPError) -> str:
    """Status and message from a Google API error body (it never echoes the key)."""
    try:
        error = json.loads(exc.read() or b"{}").get("error", {})
    except (OSError, ValueError, AttributeError):
        return ""
    status, message = error.get("status", ""), str(error.get("message", ""))[:200]
    return f" {status}: {message}".rstrip(": ") if status or message else ""


def to_gemini_schema(schema: dict) -> dict:
    """Gemini's responseSchema uses upper-case OpenAPI type names."""
    converted = dict(schema)
    if isinstance(schema.get("type"), str):
        converted["type"] = schema["type"].upper()
    if "properties" in schema:
        converted["properties"] = {
            name: to_gemini_schema(sub) for name, sub in schema["properties"].items()
        }
    if "items" in schema:
        converted["items"] = to_gemini_schema(schema["items"])
    return converted


class GeminiProvider:
    """Gemini ``generateContent`` over REST, with retries for rate limits."""

    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        *,
        temperature: float = 0.0,
        max_output_tokens: int = 1024,
        timeout: float = 120.0,
        retries: int = 4,
        transport: Transport = _urlopen_transport,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not api_key.strip():
            raise ProviderError("GEMINI_API_KEY is empty")
        self.model = model
        self._api_key = api_key.strip()
        self._temperature = temperature
        self._max_tokens = max_output_tokens
        self._timeout = timeout
        self._retries = retries
        self._transport = transport
        self._sleep = sleep

    def complete(
        self, system: str, prompt: str, *, json_schema: dict | None = None
    ) -> Completion:
        config: dict = {
            "temperature": self._temperature,
            "maxOutputTokens": self._max_tokens,
        }
        if json_schema is not None:
            config["responseMimeType"] = "application/json"
            config["responseSchema"] = to_gemini_schema(json_schema)
        body = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": config,
            }
        ).encode("utf-8")
        request = Request(
            f"{GEMINI_ENDPOINT}/models/{self.model}:generateContent",
            data=body,
            # Key goes in a header, never in the URL, so it cannot leak into logs.
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self._api_key,
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        for attempt in range(self._retries + 1):
            try:
                payload = json.loads(self._transport(request, self._timeout))
                break
            except HTTPError as exc:
                if exc.code in _RETRYABLE and attempt < self._retries:
                    self._sleep(_retry_delay(exc, attempt))
                    continue
                raise ProviderError(
                    f"Gemini request failed with HTTP {exc.code}{_error_detail(exc)}"
                ) from exc
            except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                if attempt < self._retries:
                    self._sleep(min(60.0, 2.0 * 2**attempt))
                    continue
                raise ProviderError("Gemini is unreachable") from exc
        try:
            candidate = payload["candidates"][0]
            text = "".join(part.get("text", "") for part in candidate["content"]["parts"])
        except (KeyError, IndexError, TypeError) as exc:
            reason = payload.get("promptFeedback", {}).get("blockReason", "no candidates")
            raise ProviderError(f"Gemini returned no text ({reason})") from exc
        if not text.strip():
            raise ProviderError("Gemini returned empty text")
        return Completion(text.strip(), self.name, self.model)


GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_JUDGE_MODEL = "openai/gpt-oss-120b"


class OpenAICompatibleProvider:
    """Any OpenAI-style ``/chat/completions`` API (Groq, Nebius, Qwen Cloud, ...).

    JSON is requested with ``response_format: json_object`` and the schema is
    given in the system prompt, which works across more hosts than strict
    ``json_schema`` mode.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        name: str = "openai-compatible",
        temperature: float = 0.0,
        max_tokens: int = 2048,
        timeout: float = 120.0,
        retries: int = 8,
        transport: Transport = _urlopen_transport,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if urlsplit(base_url).scheme != "https":
            raise ValueError("Remote providers must use HTTPS")
        if not api_key.strip():
            raise ProviderError(f"{name} API key is empty")
        self.name = name
        self.model = model
        self._endpoint = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key.strip()
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._retries = retries
        self._transport = transport
        self._sleep = sleep

    def complete(
        self, system: str, prompt: str, *, json_schema: dict | None = None
    ) -> Completion:
        body: dict = {
            "model": self.model,
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        if json_schema is not None:
            body["response_format"] = {"type": "json_object"}
            body["messages"][0]["content"] = (
                f"{system}\nRespond with one JSON object matching this JSON Schema:\n"
                f"{json.dumps(json_schema)}"
            )
        request = Request(
            self._endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        for attempt in range(self._retries + 1):
            try:
                payload = json.loads(self._transport(request, self._timeout))
                break
            except HTTPError as exc:
                if exc.code in _RETRYABLE and attempt < self._retries:
                    self._sleep(_retry_delay(exc, attempt))
                    continue
                raise ProviderError(
                    f"{self.name} request failed with HTTP {exc.code}{_error_detail(exc)}"
                ) from exc
            except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                if attempt < self._retries:
                    self._sleep(min(60.0, 2.0 * 2**attempt))
                    continue
                raise ProviderError(f"{self.name} is unreachable") from exc
        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"{self.name} returned no message") from exc
        if not isinstance(text, str) or not text.strip():
            raise ProviderError(f"{self.name} returned empty text")
        return Completion(text.strip(), self.name, self.model)


def groq_provider(api_key: str, model: str = DEFAULT_GROQ_JUDGE_MODEL) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(GROQ_BASE_URL, api_key, model, name="groq")


class OllamaProvider:
    """Local Ollama chat model; the URL must point at this machine."""

    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        timeout: float = 60.0,
        num_gpu: int | None = None,
        transport: Transport = _urlopen_transport,
    ):
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
            "host.docker.internal",
        }:
            raise ValueError("Ollama must be reachable on this machine")
        if not model.strip():
            raise ValueError("Ollama model name is required")
        self.model = model
        self._endpoint = base_url.rstrip("/") + "/api/chat"
        self._timeout = timeout
        # Layers to place on the GPU. Ollama's default can split a model that would
        # fit in VRAM when system RAM is low, which leaves the GPU idle.
        self._num_gpu = num_gpu
        self._transport = transport

    def complete(
        self, system: str, prompt: str, *, json_schema: dict | None = None
    ) -> Completion:
        options: dict = {"temperature": 0}
        if self._num_gpu is not None:
            options["num_gpu"] = self._num_gpu
        body: dict = {
            "model": self.model,
            "stream": False,
            "options": options,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        if json_schema is not None:
            body["format"] = json_schema
        request = Request(
            self._endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            payload = json.loads(self._transport(request, self._timeout))
            text = payload.get("message", {}).get("content")
        except (OSError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ProviderError("Local Ollama model is unavailable") from exc
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("Ollama returned empty text")
        return Completion(text.strip(), self.name, self.model)


class ThrottledProvider:
    """Keep at least ``min_interval`` seconds between calls (free-tier rate limits)."""

    def __init__(
        self,
        inner: Provider,
        min_interval: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self._min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def complete(
        self, system: str, prompt: str, *, json_schema: dict | None = None
    ) -> Completion:
        if self._last is not None:
            wait = self._min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        try:
            return self.inner.complete(system, prompt, json_schema=json_schema)
        finally:
            self._last = self._clock()


def list_gemini_models(api_key: str, transport: Transport = _urlopen_transport) -> list[str]:
    """Model IDs this key can call with generateContent."""
    request = Request(f"{GEMINI_ENDPOINT}/models?pageSize=200", headers={"x-goog-api-key": api_key})
    try:
        payload = json.loads(transport(request, 30.0))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ProviderError("Could not list Gemini models") from exc
    return sorted(
        m["name"].removeprefix("models/")
        for m in payload.get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
    )


class CachingProvider:
    """Disk cache keyed by model, system, prompt, and schema, for repeatable evals."""

    def __init__(self, inner: Provider, directory: Path):
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self._directory = directory
        directory.mkdir(parents=True, exist_ok=True)

    def complete(
        self, system: str, prompt: str, *, json_schema: dict | None = None
    ) -> Completion:
        key = hashlib.sha256(
            json.dumps([self.name, self.model, system, prompt, json_schema]).encode("utf-8")
        ).hexdigest()
        path = self._directory / f"{key}.json"
        if path.exists():
            return Completion(json.loads(path.read_text(encoding="utf-8"))["text"],
                              self.name, self.model, cached=True)
        completion = self.inner.complete(system, prompt, json_schema=json_schema)
        path.write_text(json.dumps({"text": completion.text}), encoding="utf-8")
        return completion


def provider_from_env(environ: dict[str, str] | None = None) -> Provider | None:
    """Build the provider named by LKS_GENERATOR; None means deterministic hints."""
    env = os.environ if environ is None else environ
    choice = env.get("LKS_GENERATOR", "").strip().casefold()
    if choice in {"", "none", "deterministic"}:
        return None
    if choice == "gemini":
        return GeminiProvider(
            env.get("GEMINI_API_KEY", ""), env.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        )
    if choice == "ollama":
        num_gpu = env.get("LKS_OLLAMA_NUM_GPU", "").strip()
        return OllamaProvider(
            env.get("LKS_OLLAMA_URL", "http://127.0.0.1:11434"),
            env.get("LKS_OLLAMA_MODEL", ""),
            num_gpu=int(num_gpu) if num_gpu else None,
        )
    raise ValueError("LKS_GENERATOR must be gemini, ollama, or empty")


def load_dotenv(path: Path) -> None:
    """Minimal KEY=VALUE loader; existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
