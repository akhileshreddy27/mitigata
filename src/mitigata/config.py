"""Central configuration: dates, stage model, canonical mappings and thresholds.

Every business rule that the cleaning layer applies is declared here so that a
reviewer can read the rules without reading the code, and so a new export only
needs this file touched if the CRM configuration itself changes.
"""
from __future__ import annotations

import pandas as pd

# --------------------------------------------------------------------------- dates
SNAPSHOT_DATE = pd.Timestamp("2026-10-31")
FY_START = pd.Timestamp("2026-04-01")
FY_END = pd.Timestamp("2027-03-31")
REMAINING_MONTHS = pd.date_range("2026-11-01", "2027-03-01", freq="MS")
BOARD_TARGET_INR = 398_0000000  # INR 398 Cr

CR = 1e7  # 1 crore
LAKH = 1e5

# --------------------------------------------------------------------------- pods
SELLING_PODS = ["Enterprise Pod", "Mid-Market Pod", "SMB Pod", "International Pod", "Partnerships Pod"]

# --------------------------------------------------------------------------- stages
STAGE_ORDER = [
    "Lead", "Meeting Fixed", "Demo & Requirements", "Questionnaire", "Scoping (Sales Ops)",
    "Procurement", "Negotiation", "Signed PO Received", "Invoice Request", "Invoice Sent", "Closed Won",
]
EXIT_STAGES = ["Closed Lost", "Cold"]
OPEN_STAGES = STAGE_ORDER[:-1]
LATE_STAGES = ["Signed PO Received", "Invoice Request", "Invoice Sent"]  # PO in hand, paperwork only
STAGE_RANK = {s: i for i, s in enumerate(STAGE_ORDER)}
STAGE_RANK.update({"Closed Lost": -1, "Cold": -2})

# CRM default probability per stage (the modal value in the export).  Used to
# detect overridden probabilities and to reproduce the "CRM weighted" number.
CRM_STAGE_PROBABILITY = {
    "Lead": 0.10, "Meeting Fixed": 0.20, "Demo & Requirements": 0.20, "Questionnaire": 0.30,
    "Scoping (Sales Ops)": 0.50, "Procurement": 0.70, "Negotiation": 0.90,
    "Signed PO Received": 0.90, "Invoice Request": 0.90, "Invoice Sent": 0.90,
    "Closed Won": 1.0, "Closed Lost": 0.0, "Cold": 0.10,
}

# --------------------------------------------------------------------------- canonical maps
LEAD_SOURCE_MAP = {
    "outbound calling": "Outbound Calling", "ob": "Outbound Calling", "cold call": "Outbound Calling",
    "outbound": "Outbound Calling", "tele-calling": "Outbound Calling", "cold calling": "Outbound Calling",
    "sdr call": "Outbound Calling",
    "linkedin": "LinkedIn", "sales navigator": "LinkedIn", "linkedin ads": "LinkedIn", "li": "LinkedIn",
    "linkedin inbound": "LinkedIn", "linkedin dm": "LinkedIn",
    "partner": "Partner", "broker": "Partner", "channel": "Partner", "partner referral": "Partner",
    "referral": "Referral", "ref": "Referral", "word of mouth": "Referral", "customer referral": "Referral",
    "existing client": "Existing Client", "upsell": "Existing Client", "cross-sell": "Existing Client",
    "crq": "Existing Client", "account mining": "Existing Client",
    "event": "Event", "events": "Event", "conference": "Event", "expo": "Event",
    "other": "Other",
}
# campaign type -> channel, used to back-fill a missing lead source
CAMPAIGN_TYPE_TO_CHANNEL = {
    "LinkedIn Ads": "LinkedIn", "LinkedIn Organic": "LinkedIn", "LinkedIn Live": "LinkedIn",
    "Outbound Calling": "Outbound Calling", "Event": "Event", "Partner": "Partner",
    "Referral": "Referral", "Existing Client": "Existing Client",
}

LOST_REASON_MAP = {
    "no decision / went dark": "No decision / went dark", "no response": "No decision / went dark",
    "not responding": "No decision / went dark", "ghosted": "No decision / went dark", "nr": "No decision / went dark",
    "price": "Price", "price too high": "Price", "pricing": "Price", "commercials": "Price", "too expensive": "Price",
    "no budget": "No budget", "budget issue": "No budget", "no budgets this fy": "No budget", "budget": "No budget",
    "lost to competitor": "Lost to competitor", "competition": "Lost to competitor",
    "went with competitor": "Lost to competitor",
    "timing": "Timing", "not now": "Timing", "next year": "Timing",
    "procurement or legal blocked": "Procurement or legal blocked", "vendor onboarding issue": "Procurement or legal blocked",
    "legal": "Procurement or legal blocked", "procurement": "Procurement or legal blocked",
    "chose in-house": "Chose in-house", "poor fit": "Poor fit", "other": "Other",
}

COUNTRY_MAP = {
    "india": "India", "bharat": "India", "in": "India", "ind": "India",
    "usa": "USA", "us": "USA", "u.s.a.": "USA", "united states": "USA",
    "uae": "UAE", "u.a.e": "UAE", "united arab emirates": "UAE", "dubai": "UAE",
    "uk": "UK", "gb": "UK", "england": "UK", "united kingdom": "UK",
    "singapore": "Singapore", "sgp": "Singapore", "sg": "Singapore",
    "nigeria": "Nigeria", "bangladesh": "Bangladesh",
}

INDUSTRY_MAP = {
    "bfsi": "BFSI", "banking & financial services": "BFSI", "financial services": "BFSI",
    "it/ites": "IT/ITES", "information technology": "IT/ITES", "it": "IT/ITES",
    "manufacturing": "Manufacturing", "mfg": "Manufacturing",
    "healthcare": "Healthcare", "health care": "Healthcare",
    "retail/e-commerce": "Retail/E-commerce", "retail": "Retail/E-commerce", "ecommerce": "Retail/E-commerce",
    "logistics": "Logistics", "media/telecom": "Media/Telecom", "education": "Education",
    "energy/utilities": "Energy/Utilities", "government/psu": "Government/PSU",
}

CITY_MAP = {
    "madras": "Chennai", "chennai": "Chennai",
    "pune": "Pune", "pimpri-chinchwad": "Pune",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad", "secunderabad": "Hyderabad",
    "blr": "Bengaluru", "bengaluru urban": "Bengaluru", "bangalore": "Bengaluru", "bengaluru": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai", "mumbai suburban": "Mumbai", "navi mumbai": "Mumbai",
    "new delhi": "Delhi NCR", "delhi": "Delhi NCR", "gurgaon": "Delhi NCR", "gurugram": "Delhi NCR",
    "noida": "Delhi NCR", "delhi ncr": "Delhi NCR",
}

EMPLOYEE_BAND_TO_SEGMENT = {
    "1-10": "SMB", "11-50": "SMB", "51-200": "SMB", "201-500": "Mid-Market", "501-1000": "Mid-Market",
    "1001-5000": "Enterprise", "5001+": "Enterprise",
}

TEST_ACCOUNT_PATTERN = r"\btest\b|\bdummy\b|\bsample\b"

# --------------------------------------------------------------------------- amount repair
# Deal amount vs. line-item truth (sum of list x (1 - discount)).  Ratios that
# identify a known entry error.
GST_RATE = 0.18
AMOUNT_TOLERANCE = 0.01          # within 1% = agrees with line items
PLACEHOLDER_AMOUNTS = {1, 10, 100, 1000, 100000, 1000000}

# --------------------------------------------------------------------------- pipeline hygiene
STALE_NO_ACTIVITY_DAYS = 45      # open deal with no logged activity in this window
MAX_PUSHES_HEALTHY = 3           # close date pushed out this many times or more = slipped
DUPLICATE_WINDOW_DAYS = 30       # two deals on the same account+SKU+amount created within this window

# Junk-lead signals (LinkedIn form fills)
JUNK_TITLES = {"student", "job seeker", "freelancer"}
JUNK_MESSAGE_PATTERNS = [
    r"final year student", r"internship", r"job openings", r"resume", r"antivirus for a home",
    r"business proposal of mutual benefit", r"website design and lead generation",
]
FREE_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "rediffmail.com"}
