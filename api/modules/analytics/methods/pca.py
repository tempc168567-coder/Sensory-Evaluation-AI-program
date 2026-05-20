"""Principal Component Analysis (PCA) biplot for QDA descriptive data.

Uses autoscaled (z-score) SVD to produce a covariance biplot:
  - Sample scores (rows) show product dissimilarity
  - Attribute loadings (arrows) show descriptor variance and inter-correlations

References:
  Meullenet, Xiong & Findlay (2007) Multivariate and Probabilistic Analyses of Sensory
  Science Problems. IFT Press / Blackwell.
"""
from typing import Any

import numpy as np


def run_pca(
    matrix: dict[str, dict[str, float]],
    n_components: int = 2,
) -> dict[str, Any]:
    """
    PCA biplot on autoscaled sample × attribute mean-score matrix.

    Args:
        matrix:       {sample_code: {attribute_code: mean_score}}
        n_components: number of principal components to return (default 2)

    Returns:
        dict with sample_coords, loadings (arrow tips), explained_variance
    """
    samples = sorted(matrix.keys())
    attributes = sorted({a for row in matrix.values() for a in row})

    if len(samples) < 3:
        return {"error": "Need ≥ 3 samples for PCA"}
    if len(attributes) < 2:
        return {"error": "Need ≥ 2 attributes for PCA"}

    n_comp = min(n_components, len(samples) - 1, len(attributes))

    # Build X (samples × attributes), filling missing cells with column mean
    X = np.array(
        [[matrix[s].get(a, np.nan) for a in attributes] for s in samples],
        dtype=float,
    )
    # Fill NaN with column mean
    col_means_raw = np.nanmean(X, axis=0)
    for j in range(X.shape[1]):
        mask = np.isnan(X[:, j])
        X[mask, j] = col_means_raw[j]

    # Autoscale: subtract mean, divide by std
    col_means = X.mean(axis=0)
    col_stds = X.std(axis=0, ddof=1)
    col_stds[col_stds == 0] = 1.0
    X_sc = (X - col_means) / col_stds

    # Truncated SVD
    U, S, Vt = np.linalg.svd(X_sc, full_matrices=False)

    # Explained variance
    eigenvalues = S ** 2 / max(len(samples) - 1, 1)
    total_var = eigenvalues.sum()
    explained = (eigenvalues[:n_comp] / total_var).tolist() if total_var > 0 else [0.0] * n_comp

    # Sample scores: covariance biplot  F = U * S
    scores = (U * S)[:, :n_comp]  # (n_samples × n_comp)

    # Attribute loadings: V scaled to covariance units
    # G = Vt[:n_comp,:].T * S[:n_comp] / sqrt(n-1)
    n = len(samples)
    loadings = Vt[:n_comp, :].T * (S[:n_comp] / np.sqrt(max(n - 1, 1)))  # (n_attrs × n_comp)

    # Visual rescaling: fit arrows into ~80 % of the sample cloud radius
    max_score = float(np.abs(scores).max()) or 1.0
    max_loading = float(np.abs(loadings).max()) or 1.0
    vis_scale = max_score * 0.80 / max_loading
    loadings_vis = loadings * vis_scale

    def fmt(arr: np.ndarray, col: int) -> list[float]:
        return [round(float(arr[i, col]), 4) for i in range(arr.shape[0])]

    return {
        "method": "pca",
        "n_samples": len(samples),
        "n_attributes": len(attributes),
        "samples": samples,
        "attributes": attributes,
        "sample_coords": {
            s: [round(float(scores[i, k]), 4) for k in range(n_comp)]
            for i, s in enumerate(samples)
        },
        "loadings": {
            a: [round(float(loadings_vis[j, k]), 4) for k in range(n_comp)]
            for j, a in enumerate(attributes)
        },
        "explained_variance": [round(float(v), 4) for v in explained],
    }
