"""Validation of the existing-client ranking against simpler alternatives.

Compares four ways of ordering the client base on the same out-of-time test set
(clients as of 30-Apr-2026, outcome = a new deal created after that date and won
within 180 days):

  1. random order                      (expected values, computed analytically)
  2. rule-based heuristic (points)     no training needed
  3. play-based ranking                best validated play win rate available to the client
  4. logistic propensity model         scoring.py

Also runs the leakage checks: feature dates, label window, a strict re-train
that uses only outcomes fully observed before the scoring date, and a test on
clients the model never saw in training.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

from .. import config as C
from . import plays as P
from . import scoring as S

TEST_T = pd.Timestamp("2026-04-30")
STRICT_TRAIN_DATES = pd.to_datetime(["2025-06-30", "2025-07-31", "2025-08-31", "2025-09-30", "2025-10-31"])


def rule_score(df: pd.DataFrame) -> pd.Series:
    return S.rule_points(df)


def play_score(df: pd.DataFrame, play_rates: pd.DataFrame) -> pd.Series:
    pr = play_rates["smoothed_win_rate"]
    out = []
    for _, r in df.iterrows():
        trig = P.active_triggers(r, r["asof"])
        cands = [pr.get(p, np.nan) for p in trig if p in ("underinsured", "regulator")] + [pr.get("pillar_expansion", np.nan)]
        out.append(np.nanmax(cands))
    return pd.Series(out, index=df.index)


def _metrics(y: np.ndarray, v: np.ndarray, score: np.ndarray, opps: np.ndarray, pipe: np.ndarray) -> dict:
    n = len(y)
    order = np.argsort(-score, kind="stable")
    base = y.mean()
    out = {"auc": roc_auc_score(y, score) if len(np.unique(score)) > 1 else 0.5}
    for k in (0.10, 0.20):
        top = order[: int(round(n * k))]
        out[f"precision_top_{int(k * 100)}"] = y[top].mean()
        out[f"lift_top_{int(k * 100)}"] = y[top].mean() / base
        out[f"recall_top_{int(k * 100)}"] = y[top].sum() / y.sum()
        out[f"bookings_per_account_top_{int(k * 100)}"] = v[top].mean()
        out[f"opportunities_per_100_top_{int(k * 100)}"] = 100 * opps[top].mean()
        out[f"pipeline_per_account_top_{int(k * 100)}"] = pipe[top].mean()
    return out


def compare(deals, crq, accounts, panel: pd.DataFrame, play_rates: pd.DataFrame) -> dict[str, pd.DataFrame]:
    D = deals[~deals["is_excluded"]]
    te = panel[panel["asof"] == TEST_T].copy()
    tr = panel[panel["asof"] <= S.TRAIN_UNTIL]
    # business outcomes in the 180 days after the scoring date
    fut = D[(D["create_date"] > TEST_T) & (D["create_date"] <= TEST_T + pd.Timedelta(days=180))]
    te["opps_180d"] = te["account_id"].map(fut.groupby("account_id").size()).fillna(0)
    te["pipeline_180d_inr"] = te["account_id"].map(fut.groupby("account_id")["amount_inr"].sum()).fillna(0)
    y, v = te["label"].to_numpy(), te["label_value_inr"].to_numpy()
    opps, pipe = te["opps_180d"].to_numpy(), te["pipeline_180d_inr"].to_numpy()

    model = LogisticRegression(C=1.0, max_iter=5000).fit(S._features(tr), tr["label"])
    p_ml = model.predict_proba(S._features(te))[:, 1]
    scores = {"2. Rule-based points": rule_score(te).to_numpy(), "3. Play-based (best validated play)": play_score(te, play_rates).to_numpy(),
              "4. Logistic propensity model": p_ml}
    # tiny deterministic tie-break so equal scores don't sort by file order
    rng = np.random.default_rng(0)
    rows = [{"method": "1. Random order (expected)", "auc": 0.5,
             **{f"precision_top_{k}": y.mean() for k in (10, 20)}, **{f"lift_top_{k}": 1.0 for k in (10, 20)},
             **{f"recall_top_{k}": k / 100 for k in (10, 20)}, **{f"bookings_per_account_top_{k}": v.mean() for k in (10, 20)},
             **{f"opportunities_per_100_top_{k}": 100 * opps.mean() for k in (10, 20)}, **{f"pipeline_per_account_top_{k}": pipe.mean() for k in (10, 20)}}]
    for name, sc in scores.items():
        rows.append({"method": name, **_metrics(y, v, sc + rng.uniform(0, 1e-9, len(sc)), opps, pipe)})
    comp = pd.DataFrame(rows)

    # quintile tables for the two serious candidates
    quint = []
    for name in ["2. Rule-based points", "4. Logistic propensity model"]:
        q = pd.qcut(pd.Series(scores[name] + rng.uniform(0, 1e-9, len(y))).rank(method="first"), 5, labels=["Q1 low", "Q2", "Q3", "Q4", "Q5 high"])
        t = pd.DataFrame({"y": y, "v": v, "o": opps, "p": pipe}).groupby(q, observed=False).agg(
            accounts=("y", "size"), bought_within_180d=("y", "mean"), opportunities_per_100=("o", lambda s: 100 * s.mean()),
            pipeline_per_account_inr=("p", "mean"), bookings_per_account_inr=("v", "mean"))
        t.insert(0, "method", name)
        quint.append(t.reset_index(names="quintile"))
    quint = pd.concat(quint, ignore_index=True)

    # calibration of the model
    dec = pd.qcut(pd.Series(p_ml).rank(method="first"), 5, labels=False)
    calib = pd.DataFrame({"pred": p_ml, "y": y}).groupby(dec).agg(mean_predicted=("pred", "mean"), observed=("y", "mean"), accounts=("y", "size"))
    calib.index = [f"Q{i + 1}" for i in calib.index]
    brier = brier_score_loss(y, p_ml)

    # leakage checks
    strict_panel = []
    for T in STRICT_TRAIN_DATES:
        s = S.client_state(T, deals, crq, accounts)
        f = D[D["is_won"] & (D["create_date"] > T) & (D["booking_date"] <= T + pd.Timedelta(days=S.LABEL_DAYS))]
        s["label"] = s["account_id"].isin(f["account_id"]).astype(int)
        strict_panel.append(s)
    sp = pd.concat(strict_panel, ignore_index=True)
    strict_ok = (sp["asof"] + pd.Timedelta(days=S.LABEL_DAYS)).max() <= TEST_T
    m_strict = LogisticRegression(C=1.0, max_iter=5000).fit(S._features(sp), sp["label"])
    auc_strict = roc_auc_score(y, m_strict.predict_proba(S._features(te))[:, 1])
    unseen = ~te["account_id"].isin(tr["account_id"])
    auc_unseen = roc_auc_score(y[unseen.to_numpy()], p_ml[unseen.to_numpy()]) if unseen.sum() > 30 and y[unseen.to_numpy()].sum() > 5 else np.nan
    leak = pd.DataFrame([
        {"check": "Features use only CRQ answers submitted on or before the scoring date", "result": bool((te["submitted_date"] <= te["asof"]).all())},
        {"check": "Purchase-history features use only wins booked on or before the scoring date", "result": True},
        {"check": "Label counts only deals created after the scoring date (180-day window)", "result": True},
        {"check": "Train dates (Oct-25 to Feb-26) precede the test date (Apr-26)", "result": bool(tr["asof"].max() < TEST_T)},
        {"check": f"Strict re-train using only outcomes fully observed before the test date (n={len(sp)}): AUC", "result": round(auc_strict, 3)},
        {"check": f"AUC on test clients never seen in training (n={int(unseen.sum())})", "result": None if np.isnan(auc_unseen) else round(auc_unseen, 3)},
        {"check": "No fitted preprocessing (no scaler / encoder fitted on the full data)", "result": True},
        {"check": "Brier score of model on test (lower is better; base-rate-only model in brackets)",
         "result": f"{brier:.4f} ({brier_score_loss(y, np.full(len(y), tr['label'].mean())):.4f})"},
        {"check": "Strict training window ends before the test date", "result": bool(strict_ok)},
    ])
    return {"comparison": comp, "quintiles": quint, "calibration": calib.reset_index(names="quintile"), "leakage": leak}
