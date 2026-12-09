"""CPF - xAI Grok client (9 Dec 2026, Steve approved). Used to read parts-catalogue pages.

Grok 4.20 (non-reasoning): $1.25 in / $2.50 out (4.1 Fast was not offered on Steve's key) per million tokens (xAI prepaid credit, so it can never spend more
than the credit Steve loaded). OpenAI-style chat API at https://api.x.ai/v1. Returns JSON text, or raises
XaiUnavailable so the caller can fall back to the free Gemini key.
  XAI_API_KEY   the key (GitHub secret)
  XAI_MODEL     default grok-4.20-0309-non-reasoning (falls back to grok-4.3)
  XAI_RUN_USD   most one run may spend (default 5)
"""
import json
import os
import time
import urllib.error
import urllib.request

MODELS = [os.environ.get("XAI_MODEL") or "grok-4.20-0309-non-reasoning", "grok-4.3"]
PRICE = (1.25, 2.50)
CAP = float(os.environ.get("XAI_RUN_USD") or 5)
STATS = {"calls": 0, "ok": 0, "in": 0, "out": 0, "model": None}


class XaiUnavailable(Exception):
    pass


def enabled():
    return bool(os.environ.get("XAI_API_KEY"))


def spent():
    return (STATS["in"] * PRICE[0] + STATS["out"] * PRICE[1]) / 1e6


def message(system, user, max_tokens=8000):
    if spent() >= CAP:
        raise XaiUnavailable(f"run cap ${CAP:.2f} reached")
    STATS["calls"] += 1
    last = None
    for model in ([STATS["model"]] if STATS["model"] else MODELS):
        body = {"model": model, "temperature": 0, "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        req = urllib.request.Request("https://api.x.ai/v1/chat/completions", data=json.dumps(body).encode(),
                                     method="POST", headers={"Content-Type": "application/json",
                                                             "Authorization": "Bearer " + os.environ["XAI_API_KEY"]})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    out = json.loads(r.read())
                u = out.get("usage") or {}
                STATS["in"] += u.get("prompt_tokens", 0)
                STATS["out"] += u.get("completion_tokens", 0) + (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
                STATS["ok"] += 1
                STATS["model"] = model
                return out["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as e:
                last = f"HTTP {e.code}: {e.read()[:150]!r}"
                if e.code in (404, 400) and not STATS["model"]:
                    break                          # model name not available: try the next one
                if e.code in (429, 500, 502, 503) and attempt < 2:
                    time.sleep(5 * (attempt + 1))
                    continue
                raise XaiUnavailable(last)
            except Exception as e:
                last = str(e)[:150]
                if attempt < 2:
                    time.sleep(5)
                    continue
                raise XaiUnavailable(last)
    raise XaiUnavailable(last or "no model answered")


def summary():
    if not STATS["calls"]:
        return ""
    return (f"[Grok {STATS['model']}] {STATS['ok']} pages read | {STATS['in']:,} in / {STATS['out']:,} out tokens "
            f"= ${spent():.3f}")
