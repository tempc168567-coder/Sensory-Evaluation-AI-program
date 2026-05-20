"""TI (Time-Intensity) parameter extraction and mean-curve computation."""
import statistics
from typing import Any


def ti_parameters(
    points_by_panelist_sample: dict[str, dict[str, list[tuple[int, float]]]],
    grid_step_ms: int = 500,
) -> dict[str, Any]:
    """
    Extract key TI parameters per sample and compute mean intensity curves.

    Each panelist × sample yields:
        Imax          peak intensity value
        Tmax          time of peak (seconds)
        AUC           area under curve (intensity·seconds, trapezoidal)
        onset_slope   Imax / Tmax   (avg rise rate, intensity/s)
        decay_slope   (Imax - I_end) / (T_end - Tmax)  (avg fall rate, intensity/s)

    Aggregated as mean ± SD per sample.
    Mean curves are computed by interpolating each panelist's trace to a common grid.

    Parameters
    ----------
    points_by_panelist_sample
        {panelist_id: {sample_code: [(t_ms, intensity), ...]}}
        Each point list must be sorted by t_ms ascending.
    grid_step_ms
        Resolution of the mean-curve output grid (milliseconds).
    """
    all_samples: set[str] = set()
    for s_map in points_by_panelist_sample.values():
        all_samples.update(s_map.keys())
    all_samples_list = sorted(all_samples)
    n_panelists = len(points_by_panelist_sample)

    param_keys = ["Imax", "Tmax", "AUC", "onset_slope", "decay_slope"]
    per_sample: dict[str, dict[str, list[float]]] = {
        s: {k: [] for k in param_keys} for s in all_samples_list
    }

    for s_map in points_by_panelist_sample.values():
        for sample, pts in s_map.items():
            if not pts or sample not in per_sample:
                continue

            t_arr = [p[0] for p in pts]
            y_arr = [p[1] for p in pts]
            n = len(t_arr)
            if n == 0:
                continue

            # Imax / Tmax
            imax_idx = y_arr.index(max(y_arr))
            imax = y_arr[imax_idx]
            tmax_ms = t_arr[imax_idx]

            # AUC (trapezoid, intensity·ms → intensity·s)
            auc = 0.0
            for i in range(1, n):
                auc += (y_arr[i] + y_arr[i - 1]) * (t_arr[i] - t_arr[i - 1]) / 2
            auc /= 1000.0

            # Onset slope (intensity / second)
            onset = (imax / tmax_ms * 1000) if tmax_ms > 0 else 0.0

            # Decay slope (positive = falling, intensity / second)
            t_end = t_arr[-1]
            decay = (
                ((imax - y_arr[-1]) / (t_end - tmax_ms) * 1000)
                if t_end > tmax_ms
                else 0.0
            )

            per_sample[sample]["Imax"].append(imax)
            per_sample[sample]["Tmax"].append(tmax_ms / 1000.0)  # convert to seconds
            per_sample[sample]["AUC"].append(auc)
            per_sample[sample]["onset_slope"].append(onset)
            per_sample[sample]["decay_slope"].append(decay)

    # Aggregate per sample
    parameters: dict[str, dict[str, float | int | None]] = {}
    for sample, plists in per_sample.items():
        parameters[sample] = {}
        for pk, vals in plists.items():
            if not vals:
                parameters[sample][f"{pk}_mean"] = None
                parameters[sample][f"{pk}_sd"] = None
                parameters[sample][f"{pk}_n"] = 0
            else:
                parameters[sample][f"{pk}_mean"] = round(statistics.mean(vals), 3)
                parameters[sample][f"{pk}_sd"] = (
                    round(statistics.stdev(vals), 3) if len(vals) > 1 else 0.0
                )
                parameters[sample][f"{pk}_n"] = len(vals)

    # Mean curves: interpolate each panelist to a common time grid per sample
    def _lerp(t_arr: list[int], y_arr: list[float], tg: int) -> float:
        if tg <= t_arr[0]:
            return y_arr[0]
        if tg >= t_arr[-1]:
            return y_arr[-1]
        for i in range(1, len(t_arr)):
            if t_arr[i] >= tg:
                frac = (tg - t_arr[i - 1]) / (t_arr[i] - t_arr[i - 1])
                return y_arr[i - 1] + frac * (y_arr[i] - y_arr[i - 1])
        return y_arr[-1]

    mean_curves: dict[str, dict[str, list]] = {}
    for sample in all_samples_list:
        all_traces = [
            sorted(s_map[sample])
            for s_map in points_by_panelist_sample.values()
            if sample in s_map and s_map[sample]
        ]
        if not all_traces:
            continue

        max_t = max(pts[-1][0] for pts in all_traces)
        n_grid = max_t // grid_step_ms + 1
        grid = [i * grid_step_ms for i in range(n_grid)]

        curves = [
            [_lerp([p[0] for p in pts], [p[1] for p in pts], tg) for tg in grid]
            for pts in all_traces
        ]

        mean_y = [
            round(sum(c[j] for c in curves) / len(curves), 2)
            for j in range(n_grid)
        ]
        mean_curves[sample] = {"time_ms": grid, "intensity": mean_y}

    return {
        "method": "ti_parameters",
        "n_panelists": n_panelists,
        "n_samples": len(all_samples_list),
        "samples": all_samples_list,
        "param_names": param_keys,
        "parameters": parameters,
        "mean_curves": mean_curves,
    }
