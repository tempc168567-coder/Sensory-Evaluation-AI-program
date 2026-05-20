"""Bradley-Terry paired comparison model for preference ranking.

Given hedonic scores across panelists, pairwise wins are derived
(panelist prefers A over B iff score_A > score_B), then MLE worth
parameters are estimated iteratively.

Reference:
  Bradley & Terry (1952) Rank analysis of incomplete block designs.
  Biometrika 39(3/4):324-345.
"""
from typing import Any

import numpy as np


def bradley_terry_model(
    wins: dict[str, dict[str, int]],
    max_iter: int = 1000,
    tol: float = 1e-9,
) -> dict[str, Any]:
    """
    Fit Bradley-Terry from pairwise win counts.

    Args:
        wins:     {item_i: {item_j: n_wins_of_i_over_j}}
        max_iter: maximum iterations for MLE
        tol:      convergence tolerance on worth parameters

    Returns:
        items, worth scores (sum-to-1), log_worth, ranking, win_rate matrix
    """
    items = sorted(wins.keys())
    n = len(items)
    idx = {it: i for i, it in enumerate(items)}

    if n < 2:
        return {"error": "Need ≥ 2 items for Bradley-Terry"}

    W = np.zeros((n, n))
    for a, row in wins.items():
        for b, cnt in row.items():
            if b in idx:
                W[idx[a], idx[b]] = cnt

    N = W + W.T  # total comparisons per pair

    # Require every item to have at least one comparison
    totals = N.sum(axis=1)
    isolated = [items[i] for i in range(n) if totals[i] == 0]
    if isolated:
        return {"error": f"Items with no comparisons: {isolated}"}

    # Iterative MLE (Hunter 2004)
    p = np.ones(n) / n
    for _ in range(max_iter):
        p_new = np.empty(n)
        for i in range(n):
            wins_i = W[i, :].sum()
            denom = sum(
                N[i, j] / (p[i] + p[j])
                for j in range(n)
                if j != i and N[i, j] > 0
            )
            p_new[i] = wins_i / denom if denom > 0 else p[i]
        total = p_new.sum()
        if total > 0:
            p_new /= total
        if np.max(np.abs(p_new - p)) < tol:
            p = p_new
            break
        p = p_new

    ranked_idx = np.argsort(p)[::-1]
    ranking    = [items[i] for i in ranked_idx]
    log_worth  = np.log(p) - np.log(p.mean())

    win_rate: dict[str, dict[str, float]] = {}
    for i, a in enumerate(items):
        win_rate[a] = {
            items[j]: round(float(W[i, j] / N[i, j]), 3)
            for j in range(n)
            if i != j and N[i, j] > 0
        }

    return {
        "method":        "bradley_terry",
        "n_items":       n,
        "items":         items,
        "worth":         {items[i]: round(float(p[i]), 6) for i in range(n)},
        "log_worth":     {items[i]: round(float(log_worth[i]), 4) for i in range(n)},
        "ranking":       ranking,
        "win_rate":      win_rate,
        "n_comparisons": int(W.sum()),
    }
