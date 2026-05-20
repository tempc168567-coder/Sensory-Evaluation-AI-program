"""TDS (Time-Dominance of Sensations) dominance-curve analysis."""
import math
from typing import Any


def _dominant_at(
    events: list[tuple[int, str | None, str]], t_ms: int
) -> str | None:
    """Return the attribute_id dominant at t_ms, or None."""
    dominant: str | None = None
    for ev_t, attr_id, ev_type in events:
        if ev_t > t_ms:
            break
        if ev_type == "dominant":
            dominant = attr_id
        elif ev_type in ("stop", "start"):
            dominant = None
    return dominant


def tds_dominance_curves(
    events_by_panelist_sample: dict[str, dict[str, list[tuple[int, str | None, str]]]],
    attribute_labels: dict[str, str],
    step_ms: int = 500,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Compute per-sample TDS dominance rate curves.

    Parameters
    ----------
    events_by_panelist_sample
        {panelist_id: {sample_code: [(t_ms, attribute_id, event_type), ...]}}
        Each event list must be sorted by t_ms ascending.
    attribute_labels
        {attribute_id: display_label}
    step_ms
        Time resolution of the output grid (milliseconds).
    alpha
        Significance level for the binomial significance band.
    """
    from scipy.stats import norm as sp_norm

    all_panelists = list(events_by_panelist_sample.keys())
    n_panelists = len(all_panelists)
    if n_panelists == 0:
        return {"error": "No panelist data"}

    # Collect all unique samples
    all_samples: set[str] = set()
    for s_map in events_by_panelist_sample.values():
        all_samples.update(k for k in s_map if k is not None)
    all_samples_list = sorted(all_samples)

    # Collect attribute IDs that appear as dominant events
    attr_ids: set[str] = set()
    for s_map in events_by_panelist_sample.values():
        for evs in s_map.values():
            for _, attr_id, ev_type in evs:
                if attr_id and ev_type == "dominant":
                    attr_ids.add(attr_id)

    attrs = sorted(attr_ids)
    attr_to_label: dict[str, str] = {a: attribute_labels.get(a, a) for a in attrs}

    # Find the overall max time
    max_t_ms = 0
    for s_map in events_by_panelist_sample.values():
        for evs in s_map.values():
            if evs:
                max_t_ms = max(max_t_ms, evs[-1][0])

    if max_t_ms == 0:
        return {"error": "No timeseries events found"}

    n_steps = max_t_ms // step_ms + 1
    time_axis_ms = [i * step_ms for i in range(n_steps)]

    # Accumulate per (sample, attr, step) dominant counts
    counts: dict[str, dict[str, list[int]]] = {
        s: {a: [0] * n_steps for a in attrs} for s in all_samples_list
    }

    for s_map in events_by_panelist_sample.values():
        for sample, evs in s_map.items():
            if sample not in counts:
                continue
            for step_idx, t in enumerate(time_axis_ms):
                dom = _dominant_at(evs, t)
                if dom and dom in counts[sample]:
                    counts[sample][dom][step_idx] += 1

    # Build dominance_rates: {sample: {attr_label: [rate, ...]}}
    dominance_rates: dict[str, dict[str, list[float]]] = {}
    for sample in all_samples_list:
        n_pan_sample = sum(
            1 for s_map in events_by_panelist_sample.values()
            if sample in s_map
        )
        if n_pan_sample == 0:
            continue
        dominance_rates[sample] = {}
        for attr in attrs:
            label = attr_to_label[attr]
            dominance_rates[sample][label] = [
                round(c / n_pan_sample, 4) for c in counts[sample][attr]
            ]

    # Binomial significance band
    n_attrs = len(attrs) if attrs else 1
    chance_rate = 1.0 / n_attrs
    z = float(sp_norm.ppf(1.0 - alpha))
    critical_rate = chance_rate + z * math.sqrt(chance_rate * (1 - chance_rate) / n_panelists)

    return {
        "method": "tds_dominance_curves",
        "n_panelists": n_panelists,
        "n_samples": len(all_samples_list),
        "samples": all_samples_list,
        "attributes": [attr_to_label[a] for a in attrs],
        "time_axis_ms": time_axis_ms,
        "dominance_rates": dominance_rates,
        "significance_band": {
            "chance_rate": round(chance_rate, 4),
            "critical_rate": round(min(critical_rate, 1.0), 4),
            "n_attributes": n_attrs,
        },
    }
