"""Call a free LLM API (any OpenAI-compatible provider), with a cache and a simple rate limiter.

Every response is saved under runs/responses/, so re-running never calls the model twice for the same request,
and anyone can re-score the summaries without an API key.
"""

import hashlib
import json
import os
import re
import time
from collections import deque
from pathlib import Path

from summariser.data import RESPONSES

PROVIDERS: dict[str, dict] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "key_env": "GROQ_API_KEY",
        "model": "openai/gpt-oss-120b",
        "tpm": 7000,  # free tier is about 8,000 tokens/minute for this model; stay a little under
        "rpm": 25,
        "extra": {"reasoning_effort": "low"},
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "key_env": "GEMINI_API_KEY",
        "model": "gemini-flash-latest",
        "tpm": 200_000,
        "rpm": 8,
        "extra": {"reasoning_effort": "low"},
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "key_env": "OPENROUTER_API_KEY",
        "model": "openai/gpt-oss-120b:free",
        "tpm": 100_000,
        "rpm": 15,
        "extra": {},
    },
    "ollama": {  # free models on your own computer: https://ollama.com (no key, no limits, slower)
        "base_url": "http://localhost:11434/v1",
        "key_env": "OLLAMA_API_KEY",  # not needed; any value works
        "model": "llama3.1",
        "tpm": 10**9,
        "rpm": 10**6,
        "extra": {},
    },
}

_window: deque[tuple[float, int]] = deque()  # (time, tokens) of recent calls, for the rate limiter


def _wait_for_budget(cfg: dict, est_tokens: int) -> None:
    while True:
        now = time.time()
        while _window and now - _window[0][0] > 60:
            _window.popleft()
        used = sum(t for _, t in _window)
        if used + est_tokens <= cfg["tpm"] and len(_window) < cfg["rpm"]:
            return
        wait = 61 - (now - _window[0][0]) if _window else 1
        print(f"    rate limit: waiting {wait:.0f}s ...", flush=True)
        time.sleep(max(wait, 1))


def _key(provider: str, model: str, messages: list[dict], temperature: float, sample: int) -> str:
    blob = json.dumps(
        {"provider": provider, "model": model, "messages": messages, "temperature": temperature, "sample": sample},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


def _clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)  # some models print their reasoning
    text = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", text.strip())  # a few wrap the answer in a code block
    return text.strip()


def chat(
    messages: list[dict],
    provider: str = "groq",
    model: str | None = None,
    temperature: float = 0.0,
    sample: int = 0,
    tag: str = "",
) -> dict:
    """Return {"text", "usage", "cached", "model"}. `sample` lets you ask the same thing several times (consistency test)."""
    cfg = PROVIDERS[provider]
    model = model or os.environ.get(f"{provider.upper()}_MODEL") or cfg["model"]
    key = _key(provider, model, messages, temperature, sample)
    path: Path = RESPONSES / provider / f"{key}.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        return {"text": saved["text"], "usage": saved["usage"], "cached": True, "model": model}

    api_key = os.environ.get(cfg["key_env"]) or ("ollama" if provider == "ollama" else None)
    base_url = os.environ.get(f"{provider.upper()}_BASE_URL") or cfg["base_url"]
    if not api_key:
        raise SystemExit(
            f"Set {cfg['key_env']} in your .env file (see HOW_TO_RUN.md), or use --version v0 for no-AI summaries."
        )

    from openai import APIConnectionError, APIStatusError, BadRequestError, OpenAI, RateLimitError

    client = OpenAI(base_url=base_url, api_key=api_key, max_retries=0, timeout=300)
    est = sum(len(m["content"]) for m in messages) // 3 + 1200
    extra = dict(cfg["extra"])
    for attempt in range(8):
        _wait_for_budget(cfg, est)
        started = time.time()
        try:
            r = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=4000,
                **extra,  # type: ignore[arg-type]
            )
        except RateLimitError as e:
            retry = e.response.headers.get("retry-after")
            wait = float(retry) if retry and retry.replace(".", "").isdigit() else min(10 * 2**attempt, 120)
            print(f"    429 rate limited, retrying in {wait:.0f}s", flush=True)
            _window.append((time.time(), est))
            time.sleep(wait)
            continue
        except BadRequestError as e:
            if extra and "reasoning" in str(e).lower():  # this model doesn't accept reasoning_effort: drop it and retry
                extra = {}
                continue
            raise
        except (APIConnectionError, APIStatusError) as e:
            if isinstance(e, APIStatusError) and e.status_code < 500:
                raise
            print(f"    connection/server error ({e}), retrying", flush=True)
            time.sleep(5 * (attempt + 1))
            continue

        text = _clean(r.choices[0].message.content or "")
        usage = {
            "prompt_tokens": r.usage.prompt_tokens if r.usage else None,
            "completion_tokens": r.usage.completion_tokens if r.usage else None,
            "total_tokens": r.usage.total_tokens if r.usage else None,
        }
        _window.append((time.time(), usage["total_tokens"] or est))
        if not text:
            print("    empty answer, retrying", flush=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "provider": provider,
                    "model": model,
                    "tag": tag,
                    "temperature": temperature,
                    "sample": sample,
                    "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "seconds": round(time.time() - started, 2),
                    "usage": usage,
                    "messages": messages,
                    "text": text,
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return {"text": text, "usage": usage, "cached": False, "model": model}
    raise RuntimeError("The model kept failing; try again later or with another provider.")
