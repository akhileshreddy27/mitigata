"""Optional LLM layer (off by default).

Where the LLM earns its keep in this workflow, and where it does not:

  deterministic (always on, free)          LLM (opt-in, --llm)
  ------------------------------------     ------------------------------------------
  cleaning, FX, dedupe, exclusions          rewriting template copy so it reads like
  CRQ triggers, play choice, SKU, value       a person wrote it (tone only)
  propensity model and ranking              extracting signals from call notes that
  contact selection, owner routing            match none of the known phrases
  facts in every sentence (numbers, dates)
  validators (300-char limit, no email,
    no new numbers)

The LLM never decides who to call or what to sell, and never sees anything but
the facts already in the template asset.  Its output is accepted only if
outreach.validate_rewrite passes; otherwise the template text ships.

Data note: only the account's own facts for the top accounts are sent, never
the workbook.  Check that your organisation's API data-retention settings meet
the assignment's confidentiality terms before switching this on.
"""
from __future__ import annotations

import json
import os

MODEL = os.environ.get("MITIGATA_LLM_MODEL", "claude-opus-5-5")
# USD per million tokens (input, output), Anthropic first-party list prices
PRICES = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}
USD_INR = 84.0

SYSTEM = (
    "You edit B2B sales outreach for Mitigata, a cyber insurance, security and compliance company in India. "
    "Rewrite the four fields so they sound like a thoughtful account manager wrote them. Keep every fact, name, "
    "number and date exactly as given; do not add any number, claim, statistic, discount, price or promise that is "
    "not already in the input. Keep the call script's numbered structure and headings. The LinkedIn connection note "
    "must stay under 300 characters. Never mention email. Indian business English, plain and direct, no hype."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "call_script": {"type": "string"},
        "linkedin_1_connection_note": {"type": "string"},
        "linkedin_2_day3": {"type": "string"},
        "linkedin_3_day8": {"type": "string"},
    },
    "required": ["call_script", "linkedin_1_connection_note", "linkedin_2_day3", "linkedin_3_day8"],
    "additionalProperties": False,
}


def available() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def rewrite(asset: dict, client=None) -> tuple[dict | None, dict]:
    """Return (rewritten fields or None, usage dict)."""
    import anthropic

    client = client or anthropic.Anthropic()
    payload = {k: asset[k] for k in SCHEMA["required"]}
    try:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=4000,
            system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
    except anthropic.RateLimitError:
        return None, {"error": "rate_limited"}
    except anthropic.APIStatusError as e:
        return None, {"error": f"api_status_{e.status_code}"}
    except anthropic.APIConnectionError:
        return None, {"error": "connection"}
    usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens, "model": resp.model}
    if resp.stop_reason == "refusal":
        return None, {**usage, "error": "refusal"}
    text = next((b.text for b in resp.content if b.type == "text"), None)
    if not text:
        return None, {**usage, "error": "empty"}
    return json.loads(text), usage


def cost_usd(input_tokens: int, output_tokens: int, model: str = MODEL) -> float:
    pin, pout = PRICES.get(model, PRICES["claude-opus-5-5"])
    return input_tokens / 1e6 * pin + output_tokens / 1e6 * pout


def estimate_run_cost(assets: list[dict], model: str = MODEL) -> dict:
    """Pre-run estimate without calling the API (about 4 characters per token)."""
    chars_in = sum(len(SYSTEM) + sum(len(a[k]) for k in SCHEMA["required"]) + 200 for a in assets)
    tin = chars_in / 4
    tout = sum(sum(len(a[k]) for k in SCHEMA["required"]) for a in assets) / 4 * 1.1 + 300 * len(assets)  # + reasoning allowance
    usd = cost_usd(tin, tout, model)
    return {"model": model, "accounts": len(assets), "est_input_tokens": int(tin), "est_output_tokens": int(tout),
            "est_cost_usd": round(usd, 3), "est_cost_inr": round(usd * USD_INR, 1),
            "est_cost_usd_haiku_5_5": round(cost_usd(tin, tout, "claude-haiku-5-5"), 4)}
