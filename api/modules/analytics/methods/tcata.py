"""TCATA (Temporal Check-All-That-Apply) citation proportion curves.

Panelists toggle attribute checkboxes over the tasting period; the raw data is
an event stream of (t_ms, attribute_id, 'check'|'uncheck'). For each sample and
attribute, the citation proportion at time t is the fraction of evaluations
with the attribute checked at t.

Reference:
  Castura, Antúnez, Giménez & Ares (2016) Temporal check-all-that-apply
  (TCATA): a novel dynamic method for characterizing products.
  Food Quality and Preference 47, 79-90.
"""
from typing import Any


def tcata_citation_curves(
    events_by_pan_sample: dict[str, dict[str, list[tuple[int, str | None, str]]]],
    attribute_labels: dict[str, str],
    step_ms: int = 500,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """
    Citation proportion curves per sample x attribute.

    Args:
        events_by_pan_sample: {panelist: {sample: [(t_ms, attribute_id, event)]}}
                              where event is 'check' or 'uncheck'
        attribute_labels:     {attribute_id: label}
        step_ms:              time grid resolution
        alpha:                reserved for future significance banding
    """
    # Collect samples, attributes, and the overall duration
    samples: set[str] = set()
    max_t = 0
    for pan_data in events_by_pan_sample.values():
        for sample, events in pan_data.items():
            samples.add(sample)
            for t_ms, _, _ in events:
                max_t = max(max_t, t_ms)

    if not samples or max_t <= 0:
        return {"error": "No TCATA events found"}

    grid = list(range(0, max_t + step_ms, step_ms))
    attr_ids = sorted(attribute_labels.keys())

    # Per (sample, attribute, t): count of evaluations with the attribute on
    curves: dict[str, dict[str, list[float]]] = {}
    n_evaluations: dict[str, int] = {}

    for sample in sorted(samples):
        # Evaluations of this sample: one per panelist who has events for it
        evaluations = [
            pan_data[sample]
            for pan_data in events_by_pan_sample.values()
            if sample in pan_data
        ]
        n_evals = len(evaluations)
        n_evaluations[sample] = n_evals
        curves[sample] = {}

        # Build per-evaluation on/off intervals per attribute, then sample the grid
        for attr_id in attr_ids:
            counts = [0] * len(grid)
            for events in evaluations:
                # Toggle timeline for this attribute in this evaluation
                toggles = sorted(
                    (t_ms, ev) for t_ms, a_id, ev in events
                    if a_id == attr_id and ev in ("check", "uncheck")
                )
                if not toggles:
                    continue
                for gi, t in enumerate(grid):
                    on = False
                    for t_ms, ev in toggles:
                        if t_ms > t:
                            break
                        on = ev == "check"
                    if on:
                        counts[gi] += 1
            label = attribute_labels.get(attr_id, attr_id)
            curves[sample][label] = [
                round(c / n_evals, 4) if n_evals else 0.0 for c in counts
            ]

    return {
        "method": "tcata_curves",
        "step_ms": step_ms,
        "time_grid_ms": grid,
        "samples": sorted(samples),
        "attributes": [attribute_labels[a] for a in attr_ids],
        "n_evaluations": n_evaluations,
        "citation_proportions": curves,
        "alpha": alpha,
    }
