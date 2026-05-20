"""Binomial discrimination analysis + Thurstonian d' for all discrimination tests.

d' formulas per test type (Thurstonian signal-detection model, σ=1):
  triangle      numerical inversion of 2∫φ(u-d')Φ(u)(1-Φ(u)) du  (chance=1/3)
  duo_trio      closed-form d' = √2 · Φ⁻¹(p_c)                    (chance=1/2)
  tetrad        numerical inversion of 2∫φ(u)Φ(u+d')(1-Φ(u)) du   (chance=1/3)
  two_afc       closed-form d' = √2 · Φ⁻¹(p_c)                    (chance=1/2)
  three_afc     numerical inversion of ∫φ(u)Φ(u+d')² du            (chance=1/3)

References:
  Macmillan & Creelman (2005) Detection Theory, 2nd ed.
  Ennis, D.M. (1993) J. Sensory Studies.
  Bi, J. (2006) Sensory Discrimination Tests and Measurements.
  sensR R package (Christensen et al.)
"""
import math
from typing import Any

from scipy import integrate, optimize, stats


def binomial_discrimination(
    n_correct: int,
    n_total: int,
    chance_level: float = 1 / 3,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Binomial test for discrimination experiments.

    H0: p = chance_level  (e.g., 1/3 for triangle, 1/2 for duo-trio)
    H1: p > chance_level  (one-sided, greater)

    Returns proportion correct, p-value, CI, and summary.
    """
    result = stats.binomtest(n_correct, n_total, chance_level, alternative="greater")
    proportion = n_correct / n_total if n_total > 0 else 0.0

    # Wilson confidence interval (better than normal approx for small n)
    ci_low, ci_high = _wilson_ci(n_correct, n_total, alpha)

    return {
        "method": "binomial_discrimination",
        "n_correct": n_correct,
        "n_total": n_total,
        "chance_level": chance_level,
        "proportion_correct": round(proportion, 4),
        "p_value": round(float(result.pvalue), 6),
        "significant": float(result.pvalue) < alpha,
        "alpha": alpha,
        "ci_lower": round(ci_low, 4),
        "ci_upper": round(ci_high, 4),
        "ci_level": 1 - alpha,
    }


def _wilson_ci(k: int, n: int, alpha: float) -> tuple[float, float]:
    """Wilson score confidence interval for a proportion."""
    if n == 0:
        return 0.0, 1.0
    z = stats.norm.ppf(1 - alpha / 2)
    p_hat = k / n
    denom = 1 + z**2 / n
    centre = (p_hat + z**2 / (2 * n)) / denom
    margin = z * (p_hat * (1 - p_hat) / n + z**2 / (4 * n**2)) ** 0.5 / denom
    return max(0.0, centre - margin), min(1.0, centre + margin)


# --------------------------------------------------------------------------
# Thurstonian d' for triangle test
# --------------------------------------------------------------------------

def _pc_triangle(d_prime: float) -> float:
    """
    P(correct) in triangle test as a function of Thurstonian d'.

    Formula (Macmillan & Creelman, 2005, p.133):
      Pc = 2 * integral_{-inf}^{inf} phi(u - d') * Phi(u) * [1 - Phi(u)] du

    Verification: Pc(0) = 2 * integral phi(u)*Phi(u)*[1-Phi(u)] du
                       = 2 * [Phi²/2 - Phi³/3]_{-inf}^{inf}
                       = 2 * (1/2 - 1/3) = 1/3  ✓
    """
    if d_prime <= 0:
        return 1 / 3

    def integrand(u: float) -> float:
        return stats.norm.pdf(u - d_prime) * stats.norm.cdf(u) * (1 - stats.norm.cdf(u))

    result, _ = integrate.quad(integrand, -10, 10)
    return float(2 * result)


def dprime_triangle(p_correct: float) -> float | None:
    """
    Invert _pc_triangle: given proportion correct, return Thurstonian d'.
    Returns None if p_correct <= 1/3 (no discrimination detected).
    """
    if p_correct <= 1 / 3:
        return None
    if p_correct >= 1.0:
        return None  # degenerate

    def objective(d: float) -> float:
        return _pc_triangle(d) - p_correct

    try:
        return float(optimize.brentq(objective, 0.0, 10.0, xtol=1e-6))
    except ValueError:
        return None


# ── Duo-trio & 2-AFC d' (closed form) ────────────────────────────────────────

def _pc_duo_trio(d_prime: float) -> float:
    """P(correct|duo_trio) = Φ(d'/√2).  Chance = 1/2 at d'=0."""
    return float(stats.norm.cdf(d_prime / math.sqrt(2)))


def dprime_duo_trio(p_correct: float) -> float | None:
    """Invert _pc_duo_trio: d' = √2·Φ⁻¹(p_c).  Same formula for 2-AFC."""
    if p_correct <= 0.5:
        return None
    if p_correct >= 1.0:
        return None
    return float(math.sqrt(2) * stats.norm.ppf(p_correct))


# ── 3-AFC d' (N-AFC formula, 1-D numerical) ───────────────────────────────────

def _pc_three_afc(d_prime: float) -> float:
    """
    P(correct|3-AFC) = ∫φ(u)·Φ(u+d')² du  (chance=1/3).

    Standard N-AFC formula with N=3: panelist picks the sample highest on
    the attribute; correct if the target (odd) sample scores highest.
    """
    if d_prime <= 0:
        return 1 / 3

    def integrand(u: float) -> float:
        return stats.norm.pdf(u) * stats.norm.cdf(u + d_prime) ** 2

    result, _ = integrate.quad(integrand, -10, 10)
    return float(result)


def dprime_three_afc(p_correct: float) -> float | None:
    if p_correct <= 1 / 3:
        return None
    if p_correct >= 1.0:
        return None

    def objective(d: float) -> float:
        return _pc_three_afc(d) - p_correct

    try:
        return float(optimize.brentq(objective, 0.0, 10.0, xtol=1e-6))
    except ValueError:
        return None


# ── Tetrad d' (1-D numerical integration) ────────────────────────────────────

def _pc_tetrad(d_prime: float) -> float:
    """
    P(correct|tetrad, unspecified) = 2∫φ(u)·Φ(u+d')·(1-Φ(u)) du  (chance=1/3).

    At d'=0 reduces to 2∫φ(u)Φ(u)(1-Φ(u)) du = 1/3 ✓
    Monotonically increasing, approaches 1 as d'→∞ ✓
    Power > triangle for same d' and n ✓ (tetrad is more powerful)
    """
    if d_prime <= 0:
        return 1 / 3

    def integrand(u: float) -> float:
        return stats.norm.pdf(u) * stats.norm.cdf(u + d_prime) * (1 - stats.norm.cdf(u))

    result, _ = integrate.quad(integrand, -10, 10)
    return float(2 * result)


def dprime_tetrad(p_correct: float) -> float | None:
    if p_correct <= 1 / 3:
        return None
    if p_correct >= 1.0:
        return None

    def objective(d: float) -> float:
        return _pc_tetrad(d) - p_correct

    try:
        return float(optimize.brentq(objective, 0.0, 10.0, xtol=1e-6))
    except ValueError:
        return None


# ── Dispatcher ────────────────────────────────────────────────────────────────

def dprime_thurstonian(
    n_correct: int,
    n_total: int,
    test_type: str = "triangle",
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compute Thurstonian d' from discrimination test results."""
    _CHANCE = {"triangle": 1/3, "duo_trio": 1/2, "tetrad": 1/3, "two_afc": 1/2, "three_afc": 1/3}
    if test_type not in _CHANCE:
        return {"error": f"dprime not implemented for '{test_type}'"}

    proportion = n_correct / n_total if n_total > 0 else 0.0

    if test_type == "triangle":
        d_prime = dprime_triangle(proportion)
    elif test_type in ("duo_trio", "two_afc"):
        d_prime = dprime_duo_trio(proportion)
    elif test_type == "three_afc":
        d_prime = dprime_three_afc(proportion)
    elif test_type == "tetrad":
        d_prime = dprime_tetrad(proportion)
    else:
        d_prime = None

    return {
        "method": "dprime_thurstonian",
        "test_type": test_type,
        "n_correct": n_correct,
        "n_total": n_total,
        "chance_level": _CHANCE[test_type],
        "proportion_correct": round(proportion, 4),
        "d_prime": round(d_prime, 4) if d_prime is not None else None,
        "d_prime_interpretation": _dprime_label(d_prime),
    }


def _dprime_label(d: float | None) -> str:
    if d is None:
        return "no discrimination (p ≤ chance)"
    if d < 0.5:
        return "negligible"
    if d < 1.0:
        return "weak"
    if d < 2.0:
        return "moderate"
    return "strong"
