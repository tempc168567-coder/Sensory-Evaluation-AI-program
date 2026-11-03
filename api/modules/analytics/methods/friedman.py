"""Friedman rank test + Nemenyi post-hoc for ranked preference data.

Non-parametric alternative to repeated-measures ANOVA when responses are
ordinal ranks (1 = most preferred) rather than interval-scale scores.

Reference:
  Conover (1999) Practical Nonparametric Statistics, 3rd ed.
"""
from typing import Any

import numpy as np
from scipy import stats


def friedman_rank_test(
    matrix: dict[str, dict[str, int | float]],
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Friedman test on a panelist × sample ranking matrix.

    Args:
        matrix: {panelist_id: {sample_code: rank_value}}
        alpha:  significance level for Nemenyi post-hoc (default 0.05)

    Returns:
        statistic, p_value, df, sample_mean_ranks, post_hoc pairwise table
    """
    panelists = sorted(matrix.keys())
    samples   = sorted({s for row in matrix.values() for s in row})
    k, n_raw  = len(samples), len(panelists)

    if n_raw < 3:
        return {"error": "Need ≥ 3 panelists for Friedman test"}
    if k < 3:
        return {"error": "Need ≥ 3 samples for Friedman test"}

    # Keep only panelists who ranked every sample
    X = np.array(
        [[matrix[p].get(s, np.nan) for s in samples] for p in panelists],
        dtype=float,
    )
    valid = ~np.isnan(X).any(axis=1)
    X = X[valid]
    n = int(X.shape[0])

    if n < 3:
        return {"error": "Need ≥ 3 panelists with complete rankings"}

    stat, p = stats.friedmanchisquare(*[X[:, j] for j in range(k)])

    col_means = X.mean(axis=0)
    sample_means = {s: round(float(col_means[j]), 3) for j, s in enumerate(samples)}
    ranked_samples = sorted(samples, key=lambda s: sample_means[s])

    # Nemenyi critical difference:  CD = q_α * sqrt(k(k+1) / 6n)
    # q_α from standard normal approximation (Zar 1999)
    q_alpha = stats.norm.ppf(1.0 - alpha / (k * (k - 1))) / np.sqrt(2)
    cd = float(q_alpha * np.sqrt(k * (k + 1) / (6.0 * n)))

    post_hoc = []
    for i in range(len(samples)):
        for j in range(i + 1, len(samples)):
            diff = abs(col_means[i] - col_means[j])
            post_hoc.append({
                "sample_a":        samples[i],
                "sample_b":        samples[j],
                "mean_rank_diff":  round(float(diff), 3),
                "significant":     bool(diff > cd),
            })

    return {
        "method":              "friedman_rank",
        "n_panelists":         n,
        "n_samples":           k,
        "statistic":           round(float(stat), 4),
        "df":                  k - 1,
        "p_value":             round(float(p), 6),
        "significant":         bool(p < alpha),
        "alpha":               alpha,
        "sample_means":        sample_means,
        "ranked_samples":      ranked_samples,
        "critical_difference": round(cd, 4),
        "post_hoc":            post_hoc,
    }
