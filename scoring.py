"""
Deterministic success scoring for startup ideas.

The LLM is good at estimating the *ingredients* (market size, growth, difficulty,
monetization) but anchors to a flat ~60% when asked for the headline success
number. So we ignore its likelihood guess and compute the verdict ourselves from
the sub-scores. Same inputs -> same output, and it genuinely varies per idea.
"""

import math
import re


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def parse_dollars(value):
    """Pull a dollar amount out of messy LLM text like '$5.2 billion' or '4B'.

    Returns a float number of dollars, or None if nothing usable is found.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).lower().replace(',', '')
    match = re.search(r'(\d+(?:\.\d+)?)', text)
    if not match:
        return None

    amount = float(match.group(1))

    # Scale by magnitude word / suffix
    if re.search(r'\btrillion\b|\bt\b', text):
        amount *= 1e12
    elif re.search(r'\bbillion\b|\bbn\b|\bb\b', text):
        amount *= 1e9
    elif re.search(r'\bmillion\b|\bmm\b|\bm\b', text):
        amount *= 1e6
    elif re.search(r'\bthousand\b|\bk\b', text):
        amount *= 1e3

    return amount


def parse_percent(value):
    """Pull a percentage number out of text like '12.5% CAGR'. Returns float or None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r'(\d+(?:\.\d+)?)', str(value))
    return float(match.group(1)) if match else None


def parse_score(value, default=5.0):
    """Pull a 1-10 rating out of text like '7/10' or '7'. Falls back to default."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r'(\d+(?:\.\d+)?)', str(value))
    return float(match.group(1)) if match else default


# --- Individual signal normalizers (each returns 0..1) ---

def market_score(tam_dollars):
    """Log-scale: $10M -> 0.0, $100M -> 0.5, $1B -> 0.75, $100B -> 1.0."""
    if not tam_dollars or tam_dollars <= 0:
        return 0.4  # unknown market -> neutral-low
    return clamp((math.log10(tam_dollars) - 7) / 4)


def growth_score(cagr_percent):
    """30%+ annual growth is maxed out."""
    if cagr_percent is None:
        return 0.4
    return clamp(cagr_percent / 30.0)


def money_score(mon_1to10):
    return clamp(mon_1to10 / 10.0)


def feasibility_score(difficulty_1to10):
    """Invert difficulty: 1 -> 1.0 (easy), 10 -> 0.0 (very hard)."""
    return clamp((10 - difficulty_1to10) / 9.0)


def _count_curve(n_competitors):
    """Inverted-U: no competitors is a red flag, a swarm means saturation."""
    n = n_competitors
    if n == 0:
        return 0.40
    if n <= 3:
        return 0.90
    if n <= 6:
        return 0.70
    if n <= 9:
        return 0.50
    return 0.30


def competition_score(n_competitors, saturation=None, moat_difficulty=None):
    """Blend the competitor-count curve with the model's explicit read.

    Count alone is a weak signal (the LLM tends to return a similar-length list
    regardless of the market), so saturation and moat difficulty carry most of
    the weight when they are available.
    """
    count = _count_curve(n_competitors)
    if saturation is None and moat_difficulty is None:
        return count

    parts = [(0.40, count)]
    if saturation is not None:
        parts.append((0.35, clamp((10 - saturation) / 9.0)))
    if moat_difficulty is not None:
        parts.append((0.25, clamp((10 - moat_difficulty) / 9.0)))

    total_w = sum(w for w, _ in parts)
    return sum(w * v for w, v in parts) / total_w


def risk_score(n_weaknesses, severity=None):
    """Blend how many weaknesses there are with how bad the worst one is.

    Severity dominates: one fatal flaw sinks an idea that has few other issues.
    """
    count = clamp(1 - (n_weaknesses / 10.0), 0.1, 1.0)
    if severity is None:
        return count
    sev = clamp((10 - severity) / 9.0)
    return clamp(0.4 * count + 0.6 * sev, 0.05, 1.0)


def reach_multiplier(reach_1to10):
    """Discount a big TAM by how much of it this idea can actually serve.

    A dog-walking app for one town cannot address the global pet-services
    market. reach=1 -> 0.37x, reach=10 -> 1.0x.
    """
    if reach_1to10 is None:
        return 1.0
    r = clamp(reach_1to10 / 10.0)
    return 0.3 + 0.7 * r


# --- Composite ---

WEIGHTS = {
    "market_opportunity": 0.30,
    "monetization": 0.20,
    "competition": 0.20,
    "feasibility": 0.15,
    "risk": 0.15,
}


def compute_success(analysis):
    """Compute a deterministic success percentage from an analysis dict.

    Returns (percent:int, breakdown:dict) where breakdown holds the 0..1
    sub-scores so the UI can show the 'why' behind the verdict.
    """
    market_size = analysis.get("market_size", {}) or {}
    monetization = analysis.get("monetization_score", {}) or {}
    technical = analysis.get("technical_difficulty", {}) or {}
    competition = analysis.get("competition", {}) or {}
    risk_block = analysis.get("risk", {}) or {}
    reach_block = analysis.get("reach", {}) or {}

    # Prefer explicit numeric fields if the prompt provides them, else parse text.
    tam = parse_dollars(market_size.get("value_usd") or market_size.get("value"))
    cagr = parse_percent(market_size.get("growth_rate_pct") or market_size.get("growth_rate"))
    mon = parse_score(monetization.get("score"))
    diff = parse_score(technical.get("score"))
    n_comp = len(analysis.get("competitors", []) or [])
    n_weak = len(analysis.get("weaknesses", []) or [])

    # Optional signals — None means "not supplied", so the scorer falls back.
    saturation = parse_score(competition.get("saturation"), None) if competition.get("saturation") is not None else None
    moat = parse_score(competition.get("moat_difficulty"), None) if competition.get("moat_difficulty") is not None else None
    severity = parse_score(risk_block.get("severity"), None) if risk_block.get("severity") is not None else None
    reach = parse_score(reach_block.get("score"), None) if reach_block.get("score") is not None else None

    # A huge TAM means nothing if the idea can only serve a sliver of it.
    reach_mult = reach_multiplier(reach)
    market = market_score(tam) * reach_mult
    growth = growth_score(cagr)
    market_opportunity = 0.6 * market + 0.4 * growth

    factors = {
        "market_opportunity": market_opportunity,
        "monetization": money_score(mon),
        "competition": competition_score(n_comp, saturation, moat),
        "feasibility": feasibility_score(diff),
        "risk": risk_score(n_weak, severity),
    }

    raw = sum(WEIGHTS[k] * factors[k] for k in WEIGHTS)

    # Logistic sharpening centered at 0.5 so verdicts are decisive, not clustered.
    percent = round(100 / (1 + math.exp(-6 * (raw - 0.5))))

    breakdown = {
        "market": round(market, 2),
        "growth": round(growth, 2),
        "market_opportunity": round(market_opportunity, 2),
        "monetization": round(factors["monetization"], 2),
        "competition": round(factors["competition"], 2),
        "feasibility": round(factors["feasibility"], 2),
        "risk": round(factors["risk"], 2),
        "composite": round(raw, 3),
        "weights": WEIGHTS,
        "reach_multiplier": round(reach_mult, 2),
        "inputs": {
            "tam_usd": tam,
            "growth_pct": cagr,
            "monetization_10": mon,
            "difficulty_10": diff,
            "competitors": n_comp,
            "weaknesses": n_weak,
            "saturation_10": saturation,
            "moat_difficulty_10": moat,
            "risk_severity_10": severity,
            "reach_10": reach,
        },
    }

    return percent, breakdown
