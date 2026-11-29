"""Signal extraction from rep call notes.

Reps write notes in a loose but repetitive structure ("Context: ... budget ...
who signs ... timeline ... competitor ... Next step: ...").  A phrase dictionary
captures the buying signals deterministically, for free, and is validated by
checking each signal's win rate on closed deals.  Only notes that match no
known phrase are candidates for the (optional) LLM extractor in llm.py.
"""
from __future__ import annotations

import re

import pandas as pd

SIGNALS: dict[str, dict[str, list[str]]] = {
    "budget": {
        "approved": [r"cfo has signed off", r"budget is approved", r"funds earmarked", r"close to our quote"],
        "not_approved": [r"budget not approved", r"no budget line", r"money is tight", r"needs a business case"],
    },
    "authority": {
        "decision_maker_engaged": [r"person who signs was on the call", r"decision sits with them", r"is the approver"],
        "unclear": [r"could not find out who approves", r"needs to take it to their boss", r"final call is with someone who was not on"],
    },
    "timeline": {
        "urgent": [r"close this quarter", r"po out before quarter end", r"audit date is fixed", r"needs to start in \d"],
        "vague": [r"timeline is vague", r"no urgency", r"next fy project", r"after diwali"],
    },
    "friction": {
        "price_pushback": [r"pushed back on price", r"asked for a discount"],
        "procurement_drag": [r"vendor onboarding takes", r"needs 3 quotes"],
        "competitor": [r"also talking to", r"incumbent is"],
    },
}
LOW_INFO = re.compile(r"^(rnr|call not picked|sent mail|follow up done|as discussed|good call|call back|-|\s*)", re.I)


def extract(text: str | None) -> dict[str, str]:
    t = "" if text is None or pd.isna(text) else str(text).lower()
    out = {}
    for dim, vals in SIGNALS.items():
        hits = [v for v, pats in vals.items() if any(re.search(p, t) for p in pats)]
        out[dim] = "|".join(hits)
    out["matched_any"] = any(out[d] for d in SIGNALS)
    out["low_information"] = bool(LOW_INFO.match(t)) and len(t) < 30
    return out


def extract_all(notes: pd.DataFrame) -> pd.DataFrame:
    s = notes["note_text"].map(extract).apply(pd.Series)
    return pd.concat([notes[["note_id", "deal_id", "rep_id", "note_date"]], s], axis=1)


def validate(sig: pd.DataFrame, deals: pd.DataFrame) -> pd.DataFrame:
    """Win rate of closed deals whose notes carry each signal."""
    closed = deals[~deals["is_excluded"] & (deals["is_won"] | deals["is_lost"])][["deal_id", "is_won"]]
    m = sig.merge(closed, on="deal_id")
    rows = [{"signal": "(all closed deals with notes)", "deals": m["deal_id"].nunique(), "win_rate": m.groupby("deal_id")["is_won"].first().mean()}]
    for dim, vals in SIGNALS.items():
        for v in vals:
            ids = m.loc[m[dim].str.contains(v, na=False), "deal_id"].unique()
            g = closed[closed["deal_id"].isin(ids)]
            rows.append({"signal": f"{dim}: {v}", "deals": len(g), "win_rate": g["is_won"].mean() if len(g) else float("nan")})
    return pd.DataFrame(rows)


def latest_by_account(sig: pd.DataFrame, deals: pd.DataFrame) -> pd.DataFrame:
    s = sig[sig["matched_any"]].merge(deals[["deal_id", "account_id"]], on="deal_id")
    s = s.sort_values("note_date").groupby("account_id").tail(1)
    s["note_signal_summary"] = s.apply(lambda r: "; ".join(f"{d}={r[d]}" for d in SIGNALS if r[d]), axis=1)
    return s[["account_id", "note_date", "note_signal_summary"]]
