"""Outreach asset generator: call script + 3-step LinkedIn sequence per account.

Deterministic by design.  Every sentence is a template whose slots are filled
from the account's own data (CRQ answers, what it already buys, its owner, peer
purchases in its industry).  Nothing is invented: if a fact is missing the
sentence that needs it is dropped.  An optional LLM pass (llm.py) may rewrite the
wording for tone, but a validator rejects any rewrite that changes a number or
breaks LinkedIn's 300-character connection-note limit, and the template version
is kept instead.  No email copy is produced: Mitigata does not run email.
"""
from __future__ import annotations

import re
import textwrap

import pandas as pd

from .. import config as C

SKU_PITCH = {
    "cyber_excess": ("an excess (top-up) cyber layer sized to your modelled loss",
                     "we place the excess layer with our insurer panel on top of your current policy; indicative terms in about 10 working days"),
    "cyber_ins": ("your cyber policy renewal",
                  "we re-market the renewal across our insurer panel using your CRQ controls as underwriting evidence, so you see terms before the renewal date"),
    "dno_ins": ("Directors & Officers cover",
                "D&O is the policy boards ask about straight after cyber; we benchmark limits against peers and place it alongside your existing cover"),
    "gpa": ("Group Personal Accident cover", "we add GPA to the employee-benefits programme you already run through us"),
    "business_int": ("business-interruption cover", "we size BI cover to the downtime scenario in your CRQ"),
    "ransomware_recovery": ("a ransomware recovery readiness engagement",
                            "a 3-week engagement that tests restore times, tightens playbooks and leaves you with a recovery runbook"),
    "dpdpa": ("a DPDPA 2023 readiness programme",
              "gap assessment in 2-3 weeks, then consent, notice and breach-reporting workflows mapped to the Act"),
    "gdpr": ("a GDPR readiness review", "records of processing, DPIAs and cross-border transfer checks, delivered as an evidence pack"),
    "hipaa": ("a HIPAA readiness review", "safeguard gap assessment and remediation plan for the PHI you hold"),
    "rbi_cyber": ("an RBI Cyber Security Framework assessment",
                  "control-by-control gap assessment against the RBI framework, remediation tracker and inspection support"),
    "sebi_cyber": ("a SEBI CSCRF readiness assessment", "gap assessment against SEBI's cyber framework with an audit-ready evidence pack"),
    "irdai_cyber": ("an IRDAI cyber guidelines assessment", "gap assessment and audit support against the IRDAI guidelines"),
    "pci_dss": ("PCI DSS v4.0 readiness", "scoping, gap assessment and QSA-ready evidence for the card data you process"),
    "soc2_type2": ("a SOC 2 Type II programme", "readiness assessment, control design and auditor coordination through the observation window"),
    "iso_27001": ("ISO 27001 certification", "ISMS build, internal audit and certification-body coordination"),
    "vapt": ("a VAPT cycle", "external and internal testing with a CERT-In aligned report"),
    "gordon_risk": ("Gordon AI cyber risk quantification", "turns your CRQ into a rupee loss number the board can track quarter on quarter"),
    "managed_edr": ("managed EDR / MDR", "deployment to the uncovered endpoints with 24x7 detection and response"),
    "vendor_risk": ("a third-party risk assessment", "tiering of your critical vendors and assessment of the top tier"),
}

DISCOVERY = {
    "underinsured": [
        "When the cyber limit was last set, was it based on a loss scenario or on last year's premium?",
        "Does the current policy carry a ransomware or business-interruption sub-limit?",
        "Who signs off the renewal: the CFO, risk, or the board?",
    ],
    "regulator": [
        "When is the next inspection or audit, and is the date fixed?",
        "What did the last audit or inspection flag that is still open?",
        "Who owns the remediation tracker today, and how is evidence collected?",
    ],
    "pillar_expansion": [
        "How has the work we already do for you landed with your leadership?",
        "What is the next risk your board or customers are asking about?",
        "Is there budget left this financial year, or does this need to be planned for April?",
    ],
}
OBJECTIONS = {
    "underinsured": [
        ("\"Our premium is already high.\"",
         "Excess layers are priced well below the primary layer, and your CRQ controls evidence gives underwriters a reason to price you better. Let us show you the number before you decide."),
        ("\"We will look at it at renewal.\"",
         "Underwriting usually needs 4 to 6 weeks. Starting now means terms are in hand before the renewal, not after it."),
    ],
    "regulator": [
        ("\"Our internal team handles compliance.\"",
         "We work alongside them: the gap assessment gives your team a control-by-control list and the evidence pack the inspector expects, so their time goes on fixing, not documenting."),
        ("\"The budget is for next financial year.\"",
         "We can split it: a fixed-fee gap assessment now, so you know your exposure before the inspection, and remediation in the new budget."),
    ],
    "pillar_expansion": [
        ("\"We are happy with what we have.\"",
         "Good, and that is why I am calling. Clients like you usually add the next layer once the first one is working. A 30-minute review costs you nothing and you keep the findings."),
        ("\"Send me something to read.\"",
         "Happy to, on LinkedIn. It is more useful after 20 minutes with your team, so the note reflects your setup and not a brochure."),
    ],
}

MANDATE_NAME = {
    "rbi_cyber": "RBI", "sebi_cyber": "SEBI", "irdai_cyber": "IRDAI", "dpdpa": "DPDPA", "pci_dss": "PCI DSS",
    "hipaa": "HIPAA", "gdpr": "GDPR", "soc2_type2": "SOC 2", "vapt": "CERT-In", "iso_27001": "ISO 27001",
}


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def _first(name: str | None) -> str:
    return (name or "").split(" ")[0] or "there"


def _cr(v) -> str:
    return f"INR {v:.1f} Cr" if v >= 1 else f"INR {v * 100:.0f} lakh"


def _lakh(v_inr) -> str:
    return f"INR {v_inr / 1e5:,.1f} lakh" if v_inr < 1e7 else f"INR {v_inr / 1e7:,.2f} Cr"


def peer_count(account_row, wins_li: pd.DataFrame, accounts: pd.DataFrame) -> tuple[int, str]:
    """How many clients in the same industry bought the lead SKU in the last 12 months."""
    ind = accounts.set_index("account_id")["industry"]
    recent = wins_li[(wins_li["booking_date"] > C.SNAPSHOT_DATE - pd.DateOffset(months=12)) & (wins_li["sku_code"] == account_row["lead_sku"])]
    same = recent[recent["account_id"].map(ind) == account_row["industry"]]["account_id"].nunique()
    if same >= 3:
        return same, f"{same} other {account_row['industry']} clients"
    return recent["account_id"].nunique(), f"{recent['account_id'].nunique()} other clients"


def build_assets(r: pd.Series, contact: pd.Series | None, owned_names: list[str], peers: tuple[int, str]) -> dict:
    rep = r["owner_name"] or "your Mitigata account manager"
    rep_first = _first(rep)
    who = contact["first_name"] if contact is not None else "there"
    title = contact["job_title"] if contact is not None else "the security lead"
    play = r["lead_play"]
    pitch, how = SKU_PITCH.get(r["lead_sku"], (r["lead_sku_name"], f"scoped to what your CRQ shows"))
    crq_month = pd.Timestamp(r["crq_submitted"]).strftime("%B %Y")
    trig = r["trigger_signal"]
    owned = ", ".join(owned_names[:2]) if owned_names else "our services"
    n_peers, peer_txt = peers
    mandate = MANDATE_NAME.get(r["lead_sku"], "")

    if play == "underinsured":
        reason = f"In the CRQ your team completed in {crq_month}, the {trig}. That gap is what a single bad incident would leave on your balance sheet."
        hook = f"your CRQ shows the {trig}"
    elif play == "regulator":
        reason = f"In the CRQ your team completed in {crq_month}, you {trig}. Auditors and regulators under {mandate or 'that mandate'} now ask for evidence that controls run, not just a policy document."
        hook = f"your CRQ {trig}"
    else:
        reason = f"You already work with us on {owned}. Clients at that stage usually look at {pitch} next, and your CRQ from {crq_month} gives us most of the scoping already."
        hook = f"you already work with us on {owned}"
    renews = r.get("why_now") if isinstance(r.get("why_now"), str) and r.get("why_now") else ""
    if renews and r["lead_sku"] in ("cyber_excess", "cyber_ins"):
        why_now = f" Your {renews}, so this is the right time to look at it."
    elif renews:
        why_now = f" Separately, your {renews}; our insurance desk can review it in the same conversation."
    else:
        why_now = ""
    proof = f"{peer_txt} added {pitch} with us in the last 12 months." if n_peers >= 2 else ""

    disc = DISCOVERY.get(play, DISCOVERY["pillar_expansion"])
    objs = OBJECTIONS.get(play, OBJECTIONS["pillar_expansion"])
    concern = r.get("top_concern")
    concern_line = f"I also noted your team's top concern is \"{concern.lower()}\"; happy to cover that briefly too." if isinstance(concern, str) and concern else ""

    script = textwrap.dedent(f"""\
    CALL SCRIPT: {r['account_name']}  (rank {r['rank']}, {r['segment']}, {r['industry']})
    Call: {who} ({title})   Owner: {rep} ({r['owner_pod']})
    Lead with: {r['lead_sku_name']} [{r['lead_sku']}]   Play: {r['lead_play_label']} (historical win rate {r['play_win_rate']:.0%})
    Typical deal size: {_lakh(r['lead_sku_typical_value_inr'])}   Discount ceiling without pod-manager approval: 10%
    {('Open deals on this account: ' + str(r['open_deals_now']) + ' (check with the owner before calling).') if r['open_deals_now'] else 'No open deals on this account.'}
    Do not lead with: {r['do_not_lead_with'] or 'n/a'}

    1. OPENER (15 seconds)
       "Hi {who}, this is {rep_first} from Mitigata. {('We work with you on ' + owned + '. ') if owned_names else ''}I am calling about something specific in your CRQ. Do you have two minutes?"

    2. REASON FOR THE CALL
       "{reason}{why_now}"
       {('"' + concern_line + '"') if concern_line else ''}

    3. DISCOVERY (ask, then listen)
       a. {disc[0]}
       b. {disc[1]}
       c. {disc[2]}

    4. WHAT WE WOULD DO
       "{_cap(how)}."
       {('"' + proof + '"') if proof else ''}

    5. OBJECTIONS
       {objs[0][0]}  ->  "{objs[0][1]}"
       {objs[1][0]}  ->  "{objs[1][1]}"

    6. CLOSE
       "Can we put 30 minutes in the diary this week with you and whoever signs off, so we can walk through the numbers from your CRQ?"
       If yes: book it, log the meeting, move the deal to Meeting Fixed.  If not now: agree the LinkedIn follow-up and a date to call back.
    """)
    script = re.sub(r"\n\s*\n\s*\n", "\n\n", script)

    li1 = f"Hi {who}, {rep_first} from Mitigata here. {_cap(hook)}. Happy to share what peers did about it, if useful."
    if len(li1) > 300:
        li1 = f"Hi {who}, {rep_first} from Mitigata. Your CRQ flagged something worth a short conversation. Happy to share what peers did."
    li2 = (f"Thanks for connecting, {who}. Quick context: {reason} {proof} "
           f"If it helps, I can walk you through the numbers in 20 minutes.").replace("  ", " ")
    li3 = (f"Hi {who}, following up on {pitch}. {_cap(how)}. "
           f"Would Tuesday or Thursday this week work for 20 minutes? If now is not the time, tell me when to come back.")
    return {
        "account_id": r["account_id"], "account_name": r["account_name"], "rank": r["rank"],
        "contact_name": f"{contact['first_name']} {contact['last_name']}" if contact is not None else "",
        "contact_title": title, "owner": rep, "lead_sku": r["lead_sku"], "lead_play": play,
        "call_script": script, "linkedin_1_connection_note": li1, "linkedin_2_day3": li2, "linkedin_3_day8": li3,
        "li1_chars": len(li1),
    }


TEXT_FIELDS = ["call_script", "linkedin_1_connection_note", "linkedin_2_day3", "linkedin_3_day8"]


def validate_asset(a: dict) -> list[str]:
    """Hard rules every asset must pass before it is released to a rep."""
    issues = []
    if len(a["linkedin_1_connection_note"]) > 300:
        issues.append("connection note over 300 characters")
    for k in TEXT_FIELDS:
        if re.search(r"\b(e-?mail|newsletter)\b", a[k], re.I):
            issues.append(f"{k} mentions email")
        if "{" in a[k] or "nan" in a[k].split():
            issues.append(f"{k} has an unfilled slot")
    return issues


def validate_rewrite(original: dict, rewritten: dict) -> list[str]:
    """An LLM rewrite may change wording only: every number it contains must
    already be in the template version, and the hard rules still apply."""
    issues = validate_asset(rewritten)
    allowed = " ".join(original[k] for k in TEXT_FIELDS)
    for k in TEXT_FIELDS:
        for num in re.findall(r"\d+(?:\.\d+)?", rewritten[k]):
            if num not in allowed:
                issues.append(f"{k}: number {num} is not in the source facts")
    return issues


def to_markdown(a: dict) -> str:
    lines = [
        f"# {a.get('queue_position', a['rank']):02d}. {a['account_name']} ({a['account_id']}), priority rank {a['rank']}", "",
        f"**Contact:** {a['contact_name']}, {a['contact_title']}  |  **Owner:** {a['owner']}  |  "
        f"**Lead SKU:** `{a['lead_sku']}`  |  **Play:** {a['lead_play']}  |  **Text source:** {a.get('text_source', 'template')}", "",
        "## Call script", "```", a["call_script"].rstrip(), "```", "",
        "## LinkedIn sequence (no email)",
        f"**Day 0, connection note** ({len(a['linkedin_1_connection_note'])} / 300 chars)", f"> {a['linkedin_1_connection_note']}", "",
        "**Day 3, after they accept**", f"> {a['linkedin_2_day3']}", "",
        "**Day 8, follow-up**", f"> {a['linkedin_3_day8']}", "",
    ]
    return "\n".join(lines)
