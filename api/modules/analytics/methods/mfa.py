"""Multiple Factor Analysis (MFA) for multi-block sensory data.

MFA generalises PCA to handle several groups of attributes (blocks),
e.g. one block per trained panel or per instrument:

  1. Autoscale and PCA each block; record first eigenvalue λ₁ⱼ
  2. Normalise each block:  X̃ⱼ = Xⱼ / √λ₁ⱼ
  3. Concatenate normalised blocks → global PCA
  4. Partial factor scores = J · X̃ⱼ · V[:n_comp]ᵀ  (per block)

Reference:
  Escofier & Pagès (1994) Multiple factor analysis (AFMULT package).
  Computational Statistics & Data Analysis 18(1):121-140.
"""
from typing import Any

import numpy as np


def multiple_factor_analysis(
    blocks: dict[str, dict[str, dict[str, float]]],
    n_components: int = 2,
) -> dict[str, Any]:
    """
    MFA on multiple blocks of sample × attribute data.

    Args:
        blocks:       {block_name: {sample: {attribute: mean_score}}}
        n_components: number of MFA dimensions to return (default 2)

    Returns:
        global_coords, partial_coords per block, loadings, explained_variance,
        block_contributions (inertia fraction per block)
    """
    block_names = list(blocks.keys())
    if len(block_names) < 2:
        return {"error": "MFA requires ≥ 2 blocks"}

    all_samples = sorted({s for blk in blocks.values() for s in blk})
    if len(all_samples) < 3:
        return {"error": "Need ≥ 3 samples for MFA"}

    valid_blocks:   list[str]       = []
    X_list:         list[np.ndarray] = []
    attrs_list:     list[list[str]]  = []
    lambda1_list:   list[float]      = []

    for bname in block_names:
        blk   = blocks[bname]
        attrs = sorted({a for row in blk.values() for a in row})
        if not attrs:
            continue

        X = np.array(
            [[blk.get(s, {}).get(a, np.nan) for a in attrs] for s in all_samples],
            dtype=float,
        )
        # Impute missing values with column mean
        for j in range(X.shape[1]):
            mask = np.isnan(X[:, j])
            if mask.any():
                col_mean = float(np.nanmean(X[:, j]))
                X[mask, j] = col_mean if np.isfinite(col_mean) else 0.0

        col_mean = X.mean(axis=0)
        col_std  = X.std(axis=0, ddof=1)
        col_std[col_std == 0] = 1.0
        X_sc = (X - col_mean) / col_std

        _, sv, _ = np.linalg.svd(X_sc, full_matrices=False)
        n = len(all_samples)
        lam1 = float(sv[0] ** 2 / max(n - 1, 1))
        if lam1 == 0:
            lam1 = 1.0

        valid_blocks.append(bname)
        X_list.append(X_sc)
        attrs_list.append(attrs)
        lambda1_list.append(lam1)

    J = len(valid_blocks)
    if J < 2:
        return {"error": "Need ≥ 2 non-empty blocks"}

    n = len(all_samples)

    # Concatenate normalised blocks
    X_concat = np.hstack([Xb / np.sqrt(lam) for Xb, lam in zip(X_list, lambda1_list)])

    # Global PCA
    U, S, Vt = np.linalg.svd(X_concat, full_matrices=False)
    n_comp = min(n_components, n - 1, X_concat.shape[1])

    eigenvalues = S ** 2 / max(n - 1, 1)
    total_var   = float(eigenvalues.sum())
    explained   = [
        round(float(eigenvalues[k] / total_var), 4) if total_var > 0 else 0.0
        for k in range(n_comp)
    ]

    # Global factor scores  F = U * S  (covariance biplot scaling)
    F = (U * S)[:, :n_comp]
    global_coords = {
        s: [round(float(F[i, k]), 4) for k in range(n_comp)]
        for i, s in enumerate(all_samples)
    }

    # Partial factor scores  F_partial_j = J * X̃_j * Vᵀ[:n_comp]
    partial_coords: dict[str, dict[str, list[float]]] = {bn: {} for bn in valid_blocks}
    col_offset = 0
    for bname, Xb, lam in zip(valid_blocks, X_list, lambda1_list):
        k_b      = Xb.shape[1]
        Xb_norm  = Xb / np.sqrt(lam)
        V_b      = Vt[:n_comp, col_offset : col_offset + k_b]
        F_par    = J * (Xb_norm @ V_b.T)
        for i, s in enumerate(all_samples):
            partial_coords[bname][s] = [round(float(F_par[i, k]), 4) for k in range(n_comp)]
        col_offset += k_b

    # Attribute loadings (visual scaling: fit arrows into 80 % of sample cloud)
    all_attrs = [a for attrs in attrs_list for a in attrs]
    raw_load  = Vt[:n_comp, :].T * (S[:n_comp] / np.sqrt(max(n - 1, 1)))
    max_score = float(np.abs(F).max()) or 1.0
    max_load  = float(np.abs(raw_load).max()) or 1.0
    vis_scale = max_score * 0.80 / max_load
    loadings  = {
        a: [round(float((raw_load * vis_scale)[j, k]), 4) for k in range(n_comp)]
        for j, a in enumerate(all_attrs)
    }

    # Block inertia contribution (fraction of explained variance)
    block_contributions: dict[str, float] = {}
    col_offset = 0
    for bname, Xb, lam in zip(valid_blocks, X_list, lambda1_list):
        k_b      = Xb.shape[1]
        V_b      = Vt[:n_comp, col_offset : col_offset + k_b]
        inertia  = float(np.sum((S[:n_comp, None] * V_b) ** 2) / max(n - 1, 1))
        block_contributions[bname] = round(inertia / max(total_var, 1e-10), 4)
        col_offset += k_b

    return {
        "method":               "mfa",
        "n_samples":            n,
        "n_blocks":             J,
        "n_attributes_total":   len(all_attrs),
        "samples":              all_samples,
        "block_names":          valid_blocks,
        "explained_variance":   explained,
        "global_coords":        global_coords,
        "partial_coords":       partial_coords,
        "loadings":             loadings,
        "block_contributions":  block_contributions,
    }
