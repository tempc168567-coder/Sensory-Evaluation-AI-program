"""External Preference Mapping (PREFMAP).

Projects individual consumer hedonic scores onto a QDA product space:

  1. PCA on QDA attribute means  →  sample coordinates (F) + loadings
  2. Per consumer:  hedonic ~ b0 + b1·PC1 + b2·PC2  (vector model)
     or             hedonic ~ b0 + linear + quadratic  (ideal-point model)
  3. Consumer vectors point toward the preferred region of QDA space
  4. R² gauges how well the preference is captured by the first 2 PCs

Reference:
  Greenhoff & MacFie (1994) Preference mapping in practice.
  Measurement of Food Preferences, ch.7.
"""
from typing import Any

import numpy as np

from .pca import run_pca


def preference_mapping(
    qda_matrix: dict[str, dict[str, float]],
    hedonic_matrix: dict[str, dict[str, float]],
    n_components: int = 2,
    model: str = "vector",
) -> dict[str, Any]:
    """
    External preference mapping.

    Args:
        qda_matrix:     {sample: {attribute: mean_score}}
        hedonic_matrix: {panelist_id: {sample: hedonic_score}}
        n_components:   number of PCA dimensions from QDA space (default 2)
        model:          "vector" (linear) | "ideal" (quadratic ideal-point)

    Returns:
        PCA product map + consumer vectors or ideal points + per-consumer R²
    """
    pca_res = run_pca(qda_matrix, n_components=n_components)
    if "error" in pca_res:
        return pca_res

    samples = pca_res["samples"]
    n_comp  = len(pca_res["explained_variance"])

    # Sample scores matrix  F: (n_samples × n_comp)
    F = np.array([pca_res["sample_coords"][s] for s in samples])

    consumers           = sorted(hedonic_matrix.keys())
    consumer_vectors:   dict[str, list[float]] = {}
    consumer_ideal:     dict[str, list[float]] = {}
    consumer_r2:        dict[str, float]        = {}

    for consumer in consumers:
        h     = hedonic_matrix[consumer]
        y     = np.array([h.get(s, np.nan) for s in samples])
        valid = ~np.isnan(y)
        if valid.sum() < 3:
            continue
        F_v = F[valid]
        y_v = y[valid]

        if model == "ideal":
            ones   = np.ones((F_v.shape[0], 1))
            quads  = F_v ** 2
            if n_comp >= 2:
                cross = (F_v[:, 0] * F_v[:, 1]).reshape(-1, 1)
                X_fit = np.hstack([ones, F_v, quads, cross])
            else:
                X_fit = np.hstack([ones, F_v, quads])
        else:
            X_fit = np.hstack([np.ones((F_v.shape[0], 1)), F_v])

        try:
            coeffs, _, _, _ = np.linalg.lstsq(X_fit, y_v, rcond=None)
        except np.linalg.LinAlgError:
            continue

        y_hat  = X_fit @ coeffs
        ss_res = float(np.sum((y_v - y_hat) ** 2))
        ss_tot = float(np.sum((y_v - y_v.mean()) ** 2))
        r2     = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
        consumer_r2[consumer] = round(float(r2), 4)

        if model == "ideal":
            b_lin  = coeffs[1 : n_comp + 1]
            b_quad = coeffs[n_comp + 1 : 2 * n_comp + 1]
            with np.errstate(divide="ignore", invalid="ignore"):
                ideal_pt = np.where(
                    np.abs(b_quad) > 1e-10,
                    -b_lin / (2.0 * b_quad),
                    0.0,
                )
            ideal_pt = np.clip(ideal_pt, -20, 20)
            consumer_ideal[consumer] = [round(float(v), 4) for v in ideal_pt]
        else:
            direction = coeffs[1 : n_comp + 1]
            norm      = float(np.linalg.norm(direction))
            if norm > 0:
                direction = direction / norm
            consumer_vectors[consumer] = [round(float(v), 4) for v in direction]

    result: dict[str, Any] = {
        "method":            "preference_mapping",
        "model":             model,
        "n_samples":         len(samples),
        "n_consumers":       len(consumers),
        "n_mapped":          len(consumer_vectors) + len(consumer_ideal),
        "samples":           samples,
        "attributes":        pca_res["attributes"],
        "explained_variance": pca_res["explained_variance"],
        "sample_coords":     pca_res["sample_coords"],
        "loadings":          pca_res["loadings"],
        "consumer_r2":       consumer_r2,
    }
    if model == "vector":
        result["consumer_vectors"] = consumer_vectors
    else:
        result["consumer_ideal_points"] = consumer_ideal
    return result
