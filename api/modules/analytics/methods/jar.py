"""JAR (Just-About-Right) penalty analysis.

References:
  Gacula, M. et al. (2009) Statistical Methods in Food Consumer Research, 2nd ed.
  Rothman, L. & Parker, M.J. (2009) Just-About-Right Scales. ASTM MNL63.

Algorithm:
  1. Categorise each JAR response: too_little | jar | too_much
     (based on the middle point of the scale)
  2. For each non-JAR group, compute:
     - proportion of panelists in that group
     - mean hedonic liking for the group
     - penalty_drop = mean_JAR_liking - mean_group_liking
  3. t-test (JAR group vs. each non-JAR group) to flag significant penalties.

The 4-quadrant map (x = proportion, y = penalty_drop) is derived from the
result JSON — rendering is left to the frontend/reporting layer.
"""
from typing import Any

import numpy as np
from scipy import stats


def jar_penalty_analysis(
    paired_data: list[dict[str, Any]],
    jar_levels: int,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Compute JAR penalty analysis across samples.

    Args:
        paired_data: rows of {sample_code, jar_value (1..jar_levels), hedonic_value (float)}
        jar_levels:  number of JAR scale points (3, 5, or 7)
        alpha:       significance level for JAR-vs-group t-tests (one-sided, JAR > group)
    """
    middle = (jar_levels + 1) // 2   # 1-indexed centre (e.g. 3 for 5-pt scale)

    # Group rows by sample
    by_sample: dict[str, list[dict[str, Any]]] = {}
    for row in paired_data:
        code = str(row["sample_code"])
        by_sample.setdefault(code, []).append(row)

    results: dict[str, Any] = {}

    for sample, rows in sorted(by_sample.items()):
        tl = [float(r["hedonic_value"]) for r in rows if r["jar_value"] is not None and int(r["jar_value"]) < middle]
        jar = [float(r["hedonic_value"]) for r in rows if r["jar_value"] is not None and int(r["jar_value"]) == middle]
        tm = [float(r["hedonic_value"]) for r in rows if r["jar_value"] is not None and int(r["jar_value"]) > middle]
        n_total = len(rows)

        mean_jar = float(np.mean(jar)) if jar else None

        sample_res: dict[str, Any] = {
            "n_total": n_total,
            "n_jar": len(jar),
            "mean_jar_liking": round(mean_jar, 3) if mean_jar is not None else None,
        }

        for key, group in [("too_little", tl), ("too_much", tm)]:
            if not group:
                sample_res[key] = {
                    "n": 0,
                    "proportion": 0.0,
                    "mean_liking": None,
                    "penalty_drop": None,
                    "p_value": None,
                    "significant": False,
                }
                continue

            mean_group = float(np.mean(group))
            drop = (mean_jar - mean_group) if mean_jar is not None else None

            p_val: float | None = None
            if jar and len(group) >= 2 and drop is not None:
                _, p_val = stats.ttest_ind(jar, group, alternative="greater")

            sample_res[key] = {
                "n": len(group),
                "proportion": round(len(group) / n_total, 3),
                "mean_liking": round(mean_group, 3),
                "penalty_drop": round(drop, 3) if drop is not None else None,
                "p_value": round(float(p_val), 4) if p_val is not None else None,
                "significant": p_val is not None and float(p_val) < alpha,
            }

        results[sample] = sample_res

    return {
        "method": "jar_penalty",
        "jar_levels": jar_levels,
        "jar_middle": middle,
        "alpha": alpha,
        "samples": sorted(by_sample.keys()),
        "results": results,
    }
