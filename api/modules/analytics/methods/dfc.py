"""Difference from Control (DFC) / Degree of Difference (DOD) analysis.

Each panelist rates how different each test sample is from a labelled
reference. A blind control served among the test samples estimates the
placebo/serving effect: adjusted difference = mean(sample) - mean(blind control).
Dunnett's test compares every test sample against the blind control group.

References:
  Meilgaard, Civille & Carr (2016) Sensory Evaluation Techniques, 5th ed., ch. 6
  scipy.stats.dunnett (available since scipy 1.11)
"""
from typing import Any

import numpy as np
from scipy import stats


def dfc_analysis(
    groups: dict[str, list[float]],
    control_code: str,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Difference-from-control ANOVA with Dunnett post-hoc vs the blind control.

    Args:
        groups:       {sample_internal_code: [difference ratings]}
        control_code: internal_code of the blind control group
        alpha:        significance threshold (default 0.05)
    """
    if control_code not in groups:
        return {"error": f"Blind control sample '{control_code}' has no responses"}

    control = np.array(groups[control_code], dtype=float)
    test_labels = [k for k in groups if k != control_code]
    if not test_labels:
        return {"error": "Need at least one test sample besides the blind control"}
    test_arrays = [np.array(groups[k], dtype=float) for k in test_labels]

    if len(control) < 2 or any(len(a) < 2 for a in test_arrays):
        return {"error": "Every sample (including the blind control) needs >= 2 ratings"}

    control_mean = float(np.mean(control))

    descriptive: dict[str, Any] = {}
    for label in groups:
        arr = np.array(groups[label], dtype=float)
        descriptive[label] = {
            "n": int(len(arr)),
            "mean": round(float(np.mean(arr)), 3),
            "sd": round(float(np.std(arr, ddof=1)), 3) if len(arr) > 1 else None,
            "adjusted_difference": round(float(np.mean(arr)) - control_mean, 3),
            "is_control": label == control_code,
        }

    f_stat, p_value = stats.f_oneway(control, *test_arrays)

    dunnett = stats.dunnett(*test_arrays, control=control)
    comparisons = []
    for label, arr, pval, stat in zip(
        test_labels, test_arrays, dunnett.pvalue, dunnett.statistic
    ):
        comparisons.append({
            "sample": label,
            "mean_diff_vs_control": round(float(np.mean(arr)) - control_mean, 3),
            "statistic": round(float(stat), 4),
            "p_adj": round(float(pval), 4),
            "significant": float(pval) < alpha,
        })

    return {
        "method": "dfc",
        "control_sample": control_code,
        "control_mean": round(control_mean, 3),
        "f_statistic": round(float(f_stat), 4),
        "p_value": round(float(p_value), 6),
        "significant": float(p_value) < alpha,
        "alpha": alpha,
        "n_samples": len(groups),
        "descriptive": descriptive,
        "dunnett": comparisons,
    }
