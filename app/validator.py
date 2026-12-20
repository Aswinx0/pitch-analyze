"""Deterministic consistency checks over extracted metrics.

The LLM only *reads* the deck; every judgement below is plain Python so it is testable
and explainable. Ungrounded metrics (quote not found in the PDF) are ignored.
"""
from __future__ import annotations

from itertools import combinations
from typing import Callable, Optional

from .schemas import DeckExtraction, Flag, Metric

TOL = 0.05          # general relative tolerance for "same number"
ARPU_TOL = 0.15     # ARPU definitions vary, so be more lenient
RUNWAY_TOL = 0.25   # burn changes after funding, so be lenient
RETURN_TOL = 0.10
SEV_ORDER = {"high": 0, "medium": 1, "low": 2}


def money(v: float) -> str:
    a = abs(v)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if a >= div:
            return f"${v / div:,.2f}".rstrip("0").rstrip(".") + suf
    return f"${v:,.0f}"


def rel_diff(a: float, b: float) -> float:
    m = max(abs(a), abs(b))
    return 0.0 if m == 0 else abs(a - b) / m


def _norm_period(p: Optional[str]) -> Optional[str]:
    return p.strip().lower() if p else None


def _periods_compatible(a: Optional[str], b: Optional[str]) -> bool:
    pa, pb = _norm_period(a), _norm_period(b)
    return pa is None or pb is None or pa == pb


def _numeric(ms: list[Metric], kind: str) -> list[Metric]:
    return [m for m in ms if m.kind == kind and m.value is not None]


def _dedupe(ms: list[Metric]) -> list[Metric]:
    seen, out = set(), []
    for m in ms:
        key = (m.kind, m.label.lower(), m.value, _norm_period(m.period), m.basis, m.unit)
        if key not in seen:
            seen.add(key)
            out.append(m)
    return out


# ---------- rules ----------

def missing_core(ms, ext):
    flags = []
    for kind, name in (("revenue", "Revenue"), ("users", "Users"), ("funding_ask", "Funding ask")):
        if _numeric(ms, kind):
            continue
        vague = [m for m in ms if m.kind == kind]
        if kind == "funding_ask" and vague:
            flags.append(Flag(rule="funding_ask_not_quantified", severity="medium",
                              message="Funding ask is mentioned but no amount is stated.", evidence=vague))
        else:
            flags.append(Flag(rule="not_disclosed", severity="low",
                              message=f"{name} is not disclosed anywhere in the deck."))
    return flags


def revenue_forecast_only(ms, ext):
    rev = _numeric(ms, "revenue")
    if rev and all(m.is_forecast for m in rev):
        return [Flag(rule="revenue_forecast_only", severity="low",
                     message="All revenue figures are forecasts; no actual or current revenue (ARR/MRR) is stated.",
                     evidence=_dedupe(rev)[:4])]
    return []


def funding_ask_conflict(ms, ext):
    asks = _dedupe(_numeric(ms, "funding_ask"))
    if len(asks) > 1:
        lo, hi = min(a.value for a in asks), max(a.value for a in asks)
        if rel_diff(lo, hi) > TOL:
            return [Flag(rule="funding_ask_conflict", severity="high",
                         message=f"Funding ask differs across the deck: {money(lo)} vs {money(hi)}.", evidence=asks)]
    return []


def use_of_funds_sum(ms, ext):
    items = _dedupe(_numeric(ms, "use_of_funds"))
    flags = []
    pct = [i for i in items if i.unit == "percent"]
    if len(pct) >= 2:
        total = sum(i.value for i in pct)
        if abs(total - 100) > 1:
            flags.append(Flag(rule="use_of_funds_percent_sum",
                              severity="high" if abs(total - 100) > 5 else "medium",
                              message=f"Use-of-funds percentages add up to {total:g}%, not 100%.", evidence=pct))
    usd = [i for i in items if i.unit == "usd"]
    asks = {a.value for a in _numeric(ms, "funding_ask")}
    if len(usd) >= 2 and len(asks) == 1:
        total, ask = sum(i.value for i in usd), next(iter(asks))
        if rel_diff(total, ask) > TOL:
            flags.append(Flag(rule="use_of_funds_amount_sum", severity="high",
                              message=f"Use-of-funds amounts total {money(total)} but the ask is {money(ask)}.",
                              evidence=usd))
    return flags


def revenue_arr_vs_mrr(ms, ext):
    rev = _dedupe(_numeric(ms, "revenue"))
    arrs = [m for m in rev if m.basis == "arr"]
    mrrs = [m for m in rev if m.basis == "mrr"]
    flags = []
    for a in arrs:
        for m in mrrs:
            if _periods_compatible(a.period, m.period) and rel_diff(a.value, m.value * 12) > TOL:
                flags.append(Flag(rule="arr_vs_mrr", severity="high",
                                  message=f"ARR {money(a.value)} does not match MRR {money(m.value)} x 12 = {money(m.value * 12)}.",
                                  evidence=[a, m]))
    return flags


def revenue_conflict(ms, ext):
    rev = _dedupe(_numeric(ms, "revenue"))
    flags = []
    for a, b in combinations(rev, 2):
        if a.basis == b.basis and a.is_forecast == b.is_forecast and _norm_period(a.period) \
                and _norm_period(a.period) == _norm_period(b.period) and rel_diff(a.value, b.value) > TOL:
            flags.append(Flag(rule="revenue_conflict", severity="high",
                              message=f"Revenue for {a.period} is stated as both {money(a.value)} and {money(b.value)}.",
                              evidence=[a, b]))
    return flags


def users_conflict(ms, ext):
    users = _dedupe(_numeric(ms, "users"))
    flags = []
    for a, b in combinations(users, 2):
        if a.basis == b.basis and a.is_forecast == b.is_forecast and _periods_compatible(a.period, b.period) \
                and rel_diff(a.value, b.value) > TOL:
            flags.append(Flag(rule="users_conflict", severity="high",
                              message=f"User count ({a.basis or 'unspecified'}) is stated as both {a.value:,.0f} and {b.value:,.0f}.",
                              evidence=[a, b]))
    return flags


def arpu_mismatch(ms, ext):
    arpus = _numeric(ms, "arpu")
    users = [u for u in _numeric(ms, "users") if u.basis in ("mau", "paying") and not u.is_forecast]
    rev = [r for r in _numeric(ms, "revenue") if r.basis in ("arr", "mrr") and not r.is_forecast]
    flags = []
    for a in arpus:
        stated = a.value / 12 if a.basis == "annual" else a.value
        for u in users:
            for r in rev:
                if not (_periods_compatible(u.period, r.period)):
                    continue
                arr = r.value * 12 if r.basis == "mrr" else r.value
                implied = arr / u.value / 12
                if rel_diff(stated, implied) > ARPU_TOL:
                    flags.append(Flag(rule="arpu_mismatch", severity="medium",
                                      message=f"Stated ARPU ${stated:,.2f}/month vs implied ${implied:,.2f}/month "
                                              f"({money(arr)} ARR / {u.value:,.0f} {u.basis} users). Check how ARPU is defined.",
                                      evidence=[a, u, r]))
                    return flags  # one is enough
    return flags


def valuation_vs_equity(ms, ext):
    asks = {a.value for a in _numeric(ms, "funding_ask")}
    eq = {e.value for e in _numeric(ms, "equity_offered")}
    vals = _dedupe(_numeric(ms, "valuation"))
    if len(asks) != 1 or len(eq) != 1 or not vals:
        return []
    ask, pct = next(iter(asks)), next(iter(eq))
    if pct <= 0 or pct >= 100:
        return []
    post = ask / (pct / 100)
    pre = post - ask
    flags = []
    for v in vals:
        if rel_diff(v.value, post) > TOL and rel_diff(v.value, pre) > TOL:
            flags.append(Flag(rule="valuation_vs_equity", severity="medium",
                              message=f"Stated valuation {money(v.value)} does not match {money(ask)} for {pct:g}% "
                                      f"(implied post-money {money(post)}, pre-money {money(pre)}).",
                              evidence=[v]))
    return flags


def investor_return_conflict(ms, ext):
    rets = _dedupe(_numeric(ms, "investor_return"))
    if len(rets) > 1:
        lo, hi = min(r.value for r in rets), max(r.value for r in rets)
        if rel_diff(lo, hi) > RETURN_TOL:
            return [Flag(rule="investor_return_conflict", severity="high",
                         message=f"Investor return multiple is {lo:g}x in one place and {hi:g}x in another.",
                         evidence=rets)]
    return []


def opex_breakdown(ms, ext):
    opex = _dedupe(_numeric(ms, "opex"))
    totals = [o for o in opex if o.basis == "total"]
    cats = [o for o in opex if o.basis == "category"]
    if len(totals) < 2 or len(cats) < 2:
        return []
    t, c = sum(o.value for o in totals), sum(o.value for o in cats)
    if rel_diff(t, c) > TOL:
        return [Flag(rule="opex_breakdown_sum", severity="low",
                     message=f"Opex categories add up to {money(c)} but yearly opex totals {money(t)} "
                             f"({c / t:.0%} covered).", evidence=totals + cats)]
    return []


def runway_check(ms, ext):
    asks = {a.value for a in _numeric(ms, "funding_ask")}
    burn = [b for b in _numeric(ms, "burn") if b.unit == "usd"]
    run = _numeric(ms, "runway_months")
    if len(asks) != 1 or not burn or not run:
        return []
    implied = next(iter(asks)) / burn[0].value
    if rel_diff(implied, run[0].value) > RUNWAY_TOL:
        return [Flag(rule="runway_mismatch", severity="low",
                     message=f"Ask / monthly burn gives about {implied:.1f} months of runway but the deck says {run[0].value:g}.",
                     evidence=[burn[0], run[0]])]
    return []


RULES: list[Callable] = [
    missing_core, revenue_forecast_only, funding_ask_conflict, use_of_funds_sum, revenue_arr_vs_mrr,
    revenue_conflict, users_conflict, arpu_mismatch, valuation_vs_equity, investor_return_conflict,
    opex_breakdown, runway_check,
]


def analyze(ext: DeckExtraction) -> list[Flag]:
    ms = [m for m in ext.metrics if m.grounded]
    flags: list[Flag] = []
    for rule in RULES:
        flags.extend(rule(ms, ext))
    return sorted(flags, key=lambda f: SEV_ORDER[f.severity])
