"""Unified LLM client with deterministic SHA-256 cache and replay/manual/live backends."""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx

BackendType = Literal["replay", "manual", "anthropic", "openai"]


class CacheMissError(RuntimeError):
    """Raised when replay backend cannot find a cached response for a prompt."""


class ManualResponseRequired(RuntimeError):
    """Raised when manual backend writes a prompt file and awaits human/external answer."""


@dataclass
class LLMResponse:
    text: str
    model: str
    cache_key: str
    from_cache: bool
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


def compute_cache_key(
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    seed: int = 42,
    schema_version: str = "1.4",
) -> str:
    payload = json.dumps(
        {
            "model": model,
            "system": system_prompt,
            "user": user_prompt,
            "temperature": round(temperature, 4),
            "seed": seed,
            "schema_version": schema_version,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


class LLMClient:
    """Supports deterministic replay, manual file exchange, Anthropic, and OpenAI-compatible APIs."""

    def __init__(
        self,
        backend: BackendType = "replay",
        cache_dir: Path | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        seed: int = 42,
        schema_version: str = "1.4",
    ) -> None:
        self.backend: BackendType = backend
        self.cache_dir = Path(cache_dir or "llm_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.temperature = temperature
        self.seed = seed
        self.schema_version = schema_version
        self.model = model or self._default_model(backend)

    @staticmethod
    def _default_model(backend: BackendType) -> str:
        if backend == "anthropic":
            return os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        if backend == "openai":
            return (
                os.environ.get("LLM_MODEL")
                or os.environ.get("COVEXCODE_MODEL")
                or "deepseek-v4-flash"
            )
        return "replay-cached"

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        tag: str = "call",
        model_override: str | None = None,
    ) -> LLMResponse:
        model = model_override or self.model
        key = compute_cache_key(
            model, system_prompt, user_prompt, self.temperature, self.seed, self.schema_version
        )
        entry_path = self.cache_dir / f"{key}.json"

        if entry_path.exists():
            data = json.loads(entry_path.read_text(encoding="utf-8"))
            return LLMResponse(
                text=data["response_text"],
                model=data.get("model", model),
                cache_key=key,
                from_cache=True,
                input_tokens=int(data.get("input_tokens", 0)),
                output_tokens=int(data.get("output_tokens", 0)),
                latency_ms=int(data.get("latency_ms", 0)),
            )

        if self.backend == "replay":
            raise CacheMissError(
                f"Replay cache miss for tag={tag}, key={key} in {self.cache_dir}. "
                "Run with --backend openai/anthropic or place response in cache."
            )

        if self.backend == "manual":
            pending_dir = self.cache_dir / "pending"
            pending_dir.mkdir(parents=True, exist_ok=True)
            prompt_file = pending_dir / f"{key}.{tag}.prompt.md"
            response_file = pending_dir / f"{key}.{tag}.response.md"
            if response_file.exists():
                text = response_file.read_text(encoding="utf-8")
                self._write_cache(entry_path, tag, model, system_prompt, user_prompt, text, 0, 0, 0)
                return LLMResponse(text=text, model=model, cache_key=key, from_cache=False)
            prompt_file.write_text(
                f"# System\n\n{system_prompt}\n\n# User\n\n{user_prompt}\n",
                encoding="utf-8",
            )
            raise ManualResponseRequired(
                f"Wrote manual prompt to {prompt_file}. Save answer to {response_file} and re-run."
            )

        started = time.perf_counter()
        if self.backend == "anthropic":
            text, in_tok, out_tok = self._call_anthropic(model, system_prompt, user_prompt)
        elif self.backend == "openai":
            text, in_tok, out_tok = self._call_openai_compat(model, system_prompt, user_prompt)
        else:
            raise ValueError(f"Unsupported backend: {self.backend}")
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        self._write_cache(
            entry_path, tag, model, system_prompt, user_prompt, text, in_tok, out_tok, elapsed_ms
        )
        return LLMResponse(
            text=text,
            model=model,
            cache_key=key,
            from_cache=False,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=elapsed_ms,
        )

    def _write_cache(
        self,
        entry_path: Path,
        tag: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_text: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
    ) -> None:
        record = {
            "tag": tag,
            "model": model,
            "temperature": self.temperature,
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "response_text": response_text,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "latency_ms": latency_ms,
        }
        entry_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")

    def _call_anthropic(self, model: str, system_prompt: str, user_prompt: str) -> tuple[str, int, int]:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY environment variable is not set.")
        base_url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
        resp = httpx.post(
            f"{base_url}/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 4096,
                "temperature": self.temperature,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        body = resp.json()
        blocks = [b["text"] for b in body.get("content", []) if b.get("type") == "text"]
        usage = body.get("usage", {})
        return "\n".join(blocks), int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))

    def _call_openai_compat(
        self, model: str, system_prompt: str, user_prompt: str
    ) -> tuple[str, int, int]:
        api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("COVEXCODE_API_KEY")
        if not api_key:
            raise RuntimeError("Set OPENAI_API_KEY or COVEXCODE_API_KEY before calling openai backend.")
        base_url = (
            os.environ.get("OPENAI_BASE_URL")
            or os.environ.get("COVEXCODE_ENDPOINT")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        resp = httpx.post(
            f"{base_url}/chat/completions",
            headers={
                "authorization": f"Bearer {api_key}",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "temperature": self.temperature,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        body = resp.json()
        text = body["choices"][0]["message"]["content"]
        usage = body.get("usage", {})
        return (
            text,
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
        )
