"""Per-panelist QDA performance metrics.

Three metrics per panelist × question:
  panelist_f / panelist_p  — one-way ANOVA across samples (discrimination ability)
  agreement_r              — Pearson r vs panel mean profile (consensus agreement)
  retest_r                 — Pearson r between rep-1 and rep-2 (reproducibility)

References:
  Meilgaard, Civille & Carr (2016) Sensory Evaluation Techniques, 5th ed., ch. 11
"""
from typing import Any

import numpy as np
from scipy import stats


def compute_panelist_metrics(
    panelist_data: dict[str, list[float]],
    panel_means: dict[str, float],
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Compute performance metrics for one panelist on one question.

    Args:
        panelist_data: {sample_code: [score_rep1, score_rep2, ...]}
        panel_means:   {sample_code: panel_mean_score}
        alpha:         significance level for F discrimination test

    Returns:
        dict with n_samples, n_reps, panelist_f, panelist_p,
        can_discriminate, agreement_r, retest_r
    """
    samples = sorted(panelist_data.keys())
    if len(samples) < 2:
        return {"error": "Need ≥ 2 samples"}

    rep_counts = [len(panelist_data[s]) for s in samples]
    n_reps = max(rep_counts)

    pan_means = [float(np.mean(panelist_data[s])) for s in samples]

    # 1. Per-panelist one-way ANOVA (needs ≥2 reps for within-group variance)
    if n_reps >= 2 and all(len(panelist_data[s]) >= 2 for s in samples):
        groups = [panelist_data[s] for s in samples]
        f_stat, p_val = stats.f_oneway(*groups)
        panelist_f = round(float(f_stat), 4) if not np.isnan(f_stat) else None
        panelist_p = round(float(p_val), 6) if not np.isnan(p_val) else None
    else:
        panelist_f = None
        panelist_p = None

    can_discriminate = panelist_p is not None and panelist_p < alpha

    # 2. Agreement with panel mean (Pearson r — needs ≥3 samples for meaningful r)
    if len(samples) >= 3:
        pmeans = [panel_means.get(s) for s in samples]
        if all(v is not None for v in pmeans):
            r_val, _ = stats.pearsonr(pan_means, [float(v) for v in pmeans])  # type: ignore[arg-type]
            agreement_r = round(float(r_val), 4) if not np.isnan(r_val) else None
        else:
            agreement_r = None
    else:
        agreement_r = None

    # 3. Test-retest (rep 1 vs rep 2) — needs ≥2 reps and ≥3 samples
    retest_r = None
    if n_reps >= 2 and len(samples) >= 3:
        rep1 = [panelist_data[s][0] for s in samples if len(panelist_data[s]) >= 1]
        rep2 = [panelist_data[s][1] for s in samples if len(panelist_data[s]) >= 2]
        if len(rep1) == len(rep2) == len(samples):
            r2, _ = stats.pearsonr(rep1, rep2)
            retest_r = round(float(r2), 4) if not np.isnan(r2) else None

    return {
        "n_samples": len(samples),
        "n_reps": n_reps,
        "panelist_f": panelist_f,
        "panelist_p": panelist_p,
        "can_discriminate": can_discriminate,
        "agreement_r": agreement_r,
        "retest_r": retest_r,
    }
