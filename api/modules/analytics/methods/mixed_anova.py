"""Repeated-measures ANOVA for QDA / descriptive panel data.

Fixed effect: sample (product).
Random effect / subject: panelist.
Sphericity correction: Greenhouse-Geisser (applied by default).

References:
  Meilgaard, Civille & Carr (2016) Sensory Evaluation Techniques, 5th ed.
  pingouin.rm_anova, pingouin.pairwise_tests
"""
from typing import Any

import pandas as pd
import pingouin as pg


def repeated_measures_anova(
    records: list[dict[str, Any]],
    alpha: float = 0.05,
    correction: bool = True,
) -> dict[str, Any]:
    """
    One-way repeated-measures ANOVA: sample as within-subject factor, panelist as subject.

    Args:
        records:    [{panelist_id, sample_code, score}, ...]
        alpha:      significance threshold (default 0.05)
        correction: apply Greenhouse-Geisser sphericity correction (default True)

    Returns:
        dict with rm_anova table, descriptive stats, and Holm-corrected post-hoc.
    """
    if not records:
        return {"error": "No data provided"}

    df = pd.DataFrame(records)
    df["score"] = pd.to_numeric(df["score"], errors="coerce")
    df = df.dropna(subset=["score"])

    samples = sorted(df["sample_code"].unique())
    if len(samples) < 2:
        return {"error": "Need at least 2 samples"}

    # Balanced panelists only — evaluated all samples
    pan_counts = df.groupby("panelist_id")["sample_code"].nunique()
    balanced = pan_counts[pan_counts == len(samples)].index.tolist()
    if len(balanced) < 3:
        return {"error": f"Need ≥ 3 balanced panelists (found {len(balanced)})"}

    df_bal = df[df["panelist_id"].isin(balanced)].copy()

    # Average replications so rm_anova gets one obs per panelist × sample
    df_agg = (
        df_bal.groupby(["panelist_id", "sample_code"], as_index=False)["score"].mean()
    )

    # Descriptive stats per sample
    desc_df = df_agg.groupby("sample_code")["score"].agg(["count", "mean", "std"])
    descriptive: dict[str, dict[str, Any]] = {
        str(idx): {
            "n": int(row["count"]),
            "mean": round(float(row["mean"]), 3),
            "sd": round(float(row["std"]), 3) if not pd.isna(row["std"]) else None,
        }
        for idx, row in desc_df.iterrows()
    }

    # Repeated-measures ANOVA
    aov = pg.rm_anova(
        data=df_agg,
        dv="score",
        within="sample_code",
        subject="panelist_id",
        correction=correction,
        detailed=True,
    )

    anova_rows: list[dict[str, Any]] = []
    for _, row in aov.iterrows():
        source = str(row.get("Source", ""))
        entry: dict[str, Any] = {"source": source}

        for col, key in [
            ("SS", "ss"), ("ddof1", "df1"), ("ddof2", "df2"),
            ("MS", "ms"), ("F", "F"),
        ]:
            if col in aov.columns and not pd.isna(row[col]):
                entry[key] = round(float(row[col]), 4)

        for col, key in [
            ("p-unc", "p_unc"), ("p-GG-corr", "p_GG_corr"),
            ("ng2", "eta2"), ("eps", "eps"),
        ]:
            if col in aov.columns and not pd.isna(row[col]):
                entry[key] = round(float(row[col]), 6)

        if source != "Error":
            p_use = entry.get("p_GG_corr", entry.get("p_unc"))
            entry["significant"] = p_use is not None and float(p_use) < alpha

        anova_rows.append(entry)

    # Post-hoc pairwise tests with Holm correction
    posthoc_df = pg.pairwise_tests(
        data=df_agg,
        dv="score",
        within="sample_code",
        subject="panelist_id",
        padjust="holm",
    )

    comparisons: list[dict[str, Any]] = []
    for _, row in posthoc_df.iterrows():
        a, b = str(row["A"]), str(row["B"])
        mean_a = descriptive.get(a, {}).get("mean", 0.0)
        mean_b = descriptive.get(b, {}).get("mean", 0.0)
        p_corr_val = float(row["p-corr"]) if "p-corr" in row and not pd.isna(row["p-corr"]) else 1.0
        comparisons.append({
            "A": a,
            "B": b,
            "mean_diff": round(float(mean_a) - float(mean_b), 3),
            "p_corr": round(p_corr_val, 4),
            "significant": p_corr_val < alpha,
        })

    return {
        "method": "anova_mixed",
        "n_panelists": len(balanced),
        "n_samples": len(samples),
        "samples": samples,
        "alpha": alpha,
        "correction": "Greenhouse-Geisser" if correction else "none",
        "rm_anova": anova_rows,
        "descriptive": descriptive,
        "posthoc": comparisons,
    }
