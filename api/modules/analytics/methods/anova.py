"""One-way ANOVA with Tukey HSD post-hoc for hedonic and numeric response data.

References:
  Meilgaard, Civille & Carr (2016) Sensory Evaluation Techniques, 5th ed.
  scipy.stats.tukey_hsd (available since scipy 1.8)
"""
from typing import Any

import numpy as np
from scipy import stats


def oneway_anova(
    groups: dict[str, list[float]],
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    One-way ANOVA across sample groups with Tukey HSD post-hoc.

    Args:
        groups: {sample_label: [scores]} — at least 2 groups, each non-empty
        alpha:  significance threshold (default 0.05)
    """
    labels = list(groups.keys())
    arrays = [np.array(v, dtype=float) for v in groups.values()]

    if len(labels) < 2:
        return {"error": "ANOVA requires at least 2 groups"}
    if any(len(a) == 0 for a in arrays):
        return {"error": "All groups must have at least one observation"}

    # One-way ANOVA
    f_stat, p_value = stats.f_oneway(*arrays)

    # Descriptive stats per group
    descriptive: dict[str, Any] = {}
    for label, arr in zip(labels, arrays):
        descriptive[label] = {
            "n": int(len(arr)),
            "mean": round(float(np.mean(arr)), 3),
            "sd": round(float(np.std(arr, ddof=1)), 3) if len(arr) > 1 else None,
        }

    # Tukey HSD pairwise comparisons
    tukey = stats.tukey_hsd(*arrays)
    comparisons = []
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            mean_diff = float(np.mean(arrays[i]) - np.mean(arrays[j]))
            pval = float(tukey.pvalue[i, j])
            comparisons.append({
                "group1": labels[i],
                "group2": labels[j],
                "mean_diff": round(mean_diff, 3),
                "p_adj": round(pval, 4),
                "significant": pval < alpha,
            })

    return {
        "method": "anova_oneway",
        "f_statistic": round(float(f_stat), 4),
        "p_value": round(float(p_value), 6),
        "significant": float(p_value) < alpha,
        "alpha": alpha,
        "n_groups": len(labels),
        "descriptive": descriptive,
        "tukey_hsd": comparisons,
    }
