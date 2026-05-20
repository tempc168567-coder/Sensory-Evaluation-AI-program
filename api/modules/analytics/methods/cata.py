"""CATA (Check-All-That-Apply) analysis methods.

References:
  Meyners, M. et al. (2013) Comparison of Cochran's Q test. Food Qual Pref.
  Greenacre, M. (2017) Correspondence Analysis in Practice, 3rd ed.
"""
from typing import Any

import numpy as np
from scipy import stats


# ── Cochran's Q test ───────────────────────────────────────────────────────────

def cochran_q_test(
    matrix: list[list[int]],
    sample_labels: list[str],
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Cochran's Q test for equality of selection proportions across samples.

    H0: probability of selecting this term is equal across all k samples.

    Args:
        matrix: n_panelists × n_samples binary matrix (1 = checked, 0 = not)
        sample_labels: label for each column (sample)
        alpha: significance level
    """
    X = np.array(matrix, dtype=float)
    n, k = X.shape

    if n < 2:
        return {"Q_statistic": None, "p_value": None, "significant": False,
                "note": "need ≥ 2 panelists"}
    if k < 2:
        return {"Q_statistic": None, "p_value": None, "significant": False,
                "note": "need ≥ 2 samples"}

    L = X.sum(axis=1)   # row sums (number of samples each panelist ticked)
    C = X.sum(axis=0)   # col sums (number of panelists who ticked per sample)

    denom = k * np.sum(L) - np.sum(L ** 2)
    if denom == 0:
        return {"Q_statistic": None, "p_value": None, "significant": False,
                "note": "no variation across samples"}

    Q = float((k - 1) * (k * np.sum(C ** 2) - np.sum(C) ** 2) / denom)
    df = int(k - 1)
    p_value = float(1 - stats.chi2.cdf(Q, df))

    return {
        "Q_statistic": round(Q, 4),
        "df": df,
        "p_value": round(p_value, 6),
        "significant": p_value < alpha,
    }


# ── Correspondence analysis ────────────────────────────────────────────────────

def correspondence_analysis(
    contingency: dict[str, dict[str, float]],
    n_components: int = 2,
) -> dict[str, Any]:
    """
    Correspondence analysis via generalised SVD of standardised residuals.

    Args:
        contingency: {row_label: {col_label: count}} — e.g. {sample: {term: freq}}
        n_components: number of principal dimensions to retain
    """
    # Build matrix (rows = samples, cols = terms)
    row_labels = list(contingency.keys())
    col_labels = sorted({c for row in contingency.values() for c in row})

    N = np.array(
        [[contingency[r].get(c, 0) for c in col_labels] for r in row_labels],
        dtype=float,
    )

    grand_total = N.sum()
    if grand_total == 0:
        return {"error": "Empty contingency table"}
    if N.shape[0] < 2 or N.shape[1] < 2:
        return {"error": "Need at least 2 rows and 2 columns"}

    P = N / grand_total         # correspondence matrix
    r = P.sum(axis=1)           # row masses
    c = P.sum(axis=0)           # column masses

    # Guard against zero marginals
    r = np.clip(r, 1e-12, None)
    c = np.clip(c, 1e-12, None)

    Dr_invsqrt = np.diag(1.0 / np.sqrt(r))
    Dc_invsqrt = np.diag(1.0 / np.sqrt(c))

    # Standardised residuals matrix
    S = Dr_invsqrt @ (P - np.outer(r, c)) @ Dc_invsqrt

    U, sigma, Vt = np.linalg.svd(S, full_matrices=False)

    # Drop near-zero singular values (numerical noise)
    keep = sigma > 1e-10
    sigma, U, Vt = sigma[keep], U[:, keep], Vt[keep, :]

    k = min(n_components, len(sigma))
    if k == 0:
        return {"error": "No non-trivial dimensions found"}

    sigma_k = sigma[:k]

    # Principal coordinates (symmetric scaling)
    row_pc = Dr_invsqrt @ U[:, :k] * sigma_k       # shape: n_rows × k
    col_pc = Dc_invsqrt @ Vt[:k, :].T * sigma_k    # shape: n_cols × k

    total_inertia = float(np.sum(sigma ** 2))
    explained = [round(float(s ** 2 / total_inertia), 4) for s in sigma_k]

    return {
        "method": "correspondence_analysis",
        "n_components": k,
        "total_inertia": round(total_inertia, 6),
        "explained_inertia": explained,
        "row_coords": {
            row_labels[i]: [round(float(v), 4) for v in row_pc[i]]
            for i in range(len(row_labels))
        },
        "col_coords": {
            col_labels[j]: [round(float(v), 4) for v in col_pc[j]]
            for j in range(len(col_labels))
        },
        "row_labels": row_labels,
        "col_labels": col_labels,
    }
