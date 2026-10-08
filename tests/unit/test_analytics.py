"""Analytics method unit tests — pure functions, no DB or Redis required."""
import pytest

from api.modules.analytics.methods.anova import oneway_anova
from api.modules.analytics.methods.binomial import binomial_discrimination
from api.modules.analytics.methods.bradley_terry import bradley_terry_model
from api.modules.analytics.methods.cata import cochran_q_test
from api.modules.analytics.methods.friedman import friedman_rank_test
from api.modules.analytics.methods.jar import jar_penalty_analysis
from api.modules.analytics.methods.mfa import multiple_factor_analysis
from api.modules.analytics.methods.mixed_anova import repeated_measures_anova
from api.modules.analytics.methods.panel_performance import compute_panelist_metrics
from api.modules.analytics.methods.pca import run_pca
from api.modules.analytics.methods.preference_mapping import preference_mapping
from api.modules.analytics.methods.tds import tds_dominance_curves
from api.modules.analytics.methods.text_frequency import text_frequency
from api.modules.analytics.methods.ti import ti_parameters


class TestBinomialDiscrimination:
    def test_clearly_significant(self):
        result = binomial_discrimination(n_correct=18, n_total=20, chance_level=1 / 3)
        assert result["significant"] is True
        assert result["p_value"] < 0.05
        assert result["proportion_correct"] == pytest.approx(0.9, abs=0.001)

    def test_not_significant_at_chance(self):
        # 10/30 at 1/3 chance — right at chance level, not significant
        result = binomial_discrimination(n_correct=10, n_total=30, chance_level=1 / 3)
        assert result["significant"] is False
        assert result["p_value"] > 0.05

    def test_duo_trio_chance_half(self):
        # 25/30 correct with 1/2 chance → clearly significant
        result = binomial_discrimination(n_correct=25, n_total=30, chance_level=1 / 2)
        assert result["significant"] is True

    def test_zero_correct(self):
        result = binomial_discrimination(n_correct=0, n_total=20, chance_level=1 / 3)
        assert result["significant"] is False
        assert result["proportion_correct"] == 0.0

    def test_ci_contains_proportion(self):
        result = binomial_discrimination(n_correct=15, n_total=20, chance_level=1 / 3)
        prop = result["proportion_correct"]
        assert result["ci_lower"] <= prop <= result["ci_upper"]

    def test_output_keys_present(self):
        result = binomial_discrimination(n_correct=10, n_total=20, chance_level=1 / 3)
        for key in ("method", "n_correct", "n_total", "chance_level",
                    "proportion_correct", "p_value", "significant",
                    "ci_lower", "ci_upper"):
            assert key in result, f"Missing key: {key}"


class TestOnewayAnova:
    def test_significant_difference(self):
        groups = {
            "Sample A": [7.0, 7.5, 8.0, 7.8, 7.2],
            "Sample B": [4.0, 4.5, 3.8, 4.2, 4.1],
            "Sample C": [6.0, 5.8, 6.2, 6.1, 5.9],
        }
        result = oneway_anova(groups)
        assert result["significant"] is True
        assert result["p_value"] < 0.05
        assert "f_statistic" in result

    def test_no_difference(self):
        groups = {
            "A": [5.0, 5.1, 4.9, 5.0, 5.0],
            "B": [5.0, 4.9, 5.1, 5.0, 5.0],
        }
        result = oneway_anova(groups)
        assert result["significant"] is False

    def test_descriptive_stats_present(self):
        groups = {"X": [3.0, 4.0, 5.0], "Y": [6.0, 7.0, 8.0]}
        result = oneway_anova(groups)
        assert "descriptive" in result
        assert "X" in result["descriptive"]
        assert "mean" in result["descriptive"]["X"]
        assert "n" in result["descriptive"]["X"]

    def test_too_few_groups_returns_error(self):
        result = oneway_anova({"OnlyOne": [1, 2, 3]})
        assert "error" in result


class TestCochranQ:
    def test_significant_difference(self):
        # 4 panelists × 3 samples
        # A: all selected (1), B: none selected (0), C: all selected (1)
        matrix = [
            [1, 0, 1],
            [1, 0, 1],
            [1, 0, 1],
            [1, 0, 1],
        ]
        result = cochran_q_test(matrix, sample_labels=["A", "B", "C"])
        assert result["p_value"] < 0.05
        assert result["significant"] is True
        assert "Q_statistic" in result

    def test_no_difference(self):
        # All samples selected equally — no difference
        matrix = [
            [1, 1, 1],
            [0, 0, 0],
            [1, 1, 1],
            [0, 0, 0],
        ]
        result = cochran_q_test(matrix, sample_labels=["A", "B", "C"])
        assert result["significant"] is False

    def test_output_keys(self):
        matrix = [[1, 0], [0, 1], [1, 0], [0, 1]]
        result = cochran_q_test(matrix, sample_labels=["X", "Y"])
        for key in ("Q_statistic", "p_value", "significant", "df"):
            assert key in result, f"Missing key: {key}"


# ---------------------------------------------------------------------------
# Friedman rank test
# ---------------------------------------------------------------------------

class TestFriedmanRankTest:
    def _matrix_3x3(self):
        # 5 panelists, 3 samples with distinct preference order A < B < C
        return {
            "P1": {"A": 1, "B": 2, "C": 3},
            "P2": {"A": 1, "B": 2, "C": 3},
            "P3": {"A": 1, "B": 2, "C": 3},
            "P4": {"A": 1, "B": 3, "C": 2},
            "P5": {"A": 2, "B": 1, "C": 3},
        }

    def test_significant_unanimous_ranking(self):
        # All panelists agree: A < B < C (all rank A=1, B=2, C=3)
        matrix = {f"P{i}": {"A": 1, "B": 2, "C": 3} for i in range(6)}
        result = friedman_rank_test(matrix)
        assert result["significant"] is True
        assert result["p_value"] < 0.05
        assert result["n_panelists"] == 6
        assert result["n_samples"] == 3

    def test_no_difference(self):
        # All panelists give identical scores to all samples
        matrix = {f"P{i}": {"A": 2, "B": 2, "C": 2} for i in range(5)}
        result = friedman_rank_test(matrix)
        assert result["significant"] is False

    def test_output_keys_present(self):
        result = friedman_rank_test(self._matrix_3x3())
        for key in ("method", "statistic", "p_value", "df", "significant",
                    "sample_means", "ranked_samples", "post_hoc", "critical_difference"):
            assert key in result, f"Missing key: {key}"

    def test_post_hoc_is_list(self):
        result = friedman_rank_test(self._matrix_3x3())
        assert isinstance(result["post_hoc"], list)
        assert len(result["post_hoc"]) == 3  # C(3,2) = 3 pairs

    def test_too_few_panelists_returns_error(self):
        matrix = {"P1": {"A": 1, "B": 2, "C": 3}, "P2": {"A": 1, "B": 2, "C": 3}}
        result = friedman_rank_test(matrix)
        assert "error" in result

    def test_too_few_samples_returns_error(self):
        matrix = {f"P{i}": {"A": 1, "B": 2} for i in range(5)}
        result = friedman_rank_test(matrix)
        assert "error" in result

    def test_sample_means_values_are_floats(self):
        result = friedman_rank_test(self._matrix_3x3())
        for v in result["sample_means"].values():
            assert isinstance(v, float)

    def test_df_equals_k_minus_one(self):
        result = friedman_rank_test(self._matrix_3x3())
        assert result["df"] == 2  # 3 samples - 1


# ---------------------------------------------------------------------------
# Bradley-Terry model
# ---------------------------------------------------------------------------

class TestBradleyTerry:
    def _wins_3way(self):
        # A dominates B and C; B beats C
        return {
            "A": {"B": 8, "C": 9},
            "B": {"A": 2, "C": 7},
            "C": {"A": 1, "B": 3},
        }

    def test_ranking_order(self):
        result = bradley_terry_model(self._wins_3way())
        assert result["ranking"][0] == "A"
        assert result["ranking"][-1] == "C"

    def test_worth_sums_to_one(self):
        result = bradley_terry_model(self._wins_3way())
        total = sum(result["worth"].values())
        assert total == pytest.approx(1.0, abs=1e-6)

    def test_output_keys(self):
        result = bradley_terry_model(self._wins_3way())
        for key in ("method", "n_items", "items", "worth", "log_worth",
                    "ranking", "win_rate", "n_comparisons"):
            assert key in result, f"Missing key: {key}"

    def test_two_items(self):
        wins = {"X": {"Y": 7}, "Y": {"X": 3}}
        result = bradley_terry_model(wins)
        assert result["ranking"][0] == "X"
        assert "error" not in result

    def test_too_few_items_returns_error(self):
        result = bradley_terry_model({"solo": {}})
        assert "error" in result

    def test_isolated_item_returns_error(self):
        # C has no comparisons at all
        wins = {"A": {"B": 5}, "B": {"A": 5}, "C": {}}
        result = bradley_terry_model(wins)
        assert "error" in result

    def test_win_rate_is_fraction(self):
        result = bradley_terry_model(self._wins_3way())
        for item, opponents in result["win_rate"].items():
            for opp, rate in opponents.items():
                assert 0.0 <= rate <= 1.0


# ---------------------------------------------------------------------------
# JAR penalty analysis
# ---------------------------------------------------------------------------

class TestJarPenaltyAnalysis:
    def _paired_data(self):
        # 5-point JAR scale (middle = 3)
        # Sample "S1": many "too little" ratings with lower hedonic
        rows = []
        for _ in range(6):
            rows.append({"sample_code": "S1", "jar_value": 2, "hedonic_value": 4.0})
        for _ in range(4):
            rows.append({"sample_code": "S1", "jar_value": 3, "hedonic_value": 7.5})
        for _ in range(2):
            rows.append({"sample_code": "S1", "jar_value": 4, "hedonic_value": 7.0})
        return rows

    def test_output_structure(self):
        result = jar_penalty_analysis(self._paired_data(), jar_levels=5)
        assert result["method"] == "jar_penalty"
        assert "S1" in result["results"]
        assert "too_little" in result["results"]["S1"]
        assert "too_much" in result["results"]["S1"]

    def test_penalty_drop_positive_when_jar_higher(self):
        result = jar_penalty_analysis(self._paired_data(), jar_levels=5)
        drop = result["results"]["S1"]["too_little"]["penalty_drop"]
        assert drop is not None and drop > 0

    def test_proportion_sums_make_sense(self):
        result = jar_penalty_analysis(self._paired_data(), jar_levels=5)
        s1 = result["results"]["S1"]
        tl = s1["too_little"]["n"]
        jar = s1["n_jar"]
        tm = s1["too_much"]["n"]
        assert tl + jar + tm == s1["n_total"]

    def test_three_point_scale(self):
        rows = [{"sample_code": "A", "jar_value": v, "hedonic_value": float(v * 2)}
                for v in [1, 1, 2, 2, 3, 3] * 2]
        result = jar_penalty_analysis(rows, jar_levels=3)
        assert "A" in result["results"]

    def test_output_keys(self):
        result = jar_penalty_analysis(self._paired_data(), jar_levels=5)
        for key in ("method", "jar_levels", "jar_middle", "alpha", "samples", "results"):
            assert key in result


# ---------------------------------------------------------------------------
# Repeated-measures ANOVA
# ---------------------------------------------------------------------------

class TestRepeatedMeasuresAnova:
    def _records_significant(self):
        records = []
        for pan in range(1, 8):
            records.append({"panelist_id": f"P{pan}", "sample_code": "A", "score": 7.0 + (pan % 2) * 0.2})
            records.append({"panelist_id": f"P{pan}", "sample_code": "B", "score": 4.0 + (pan % 2) * 0.2})
            records.append({"panelist_id": f"P{pan}", "sample_code": "C", "score": 5.5 + (pan % 2) * 0.1})
        return records

    def test_significant_difference(self):
        result = repeated_measures_anova(self._records_significant())
        assert "error" not in result
        assert result["n_samples"] == 3
        rm = result["rm_anova"]
        assert len(rm) > 0

    def test_descriptive_keys(self):
        result = repeated_measures_anova(self._records_significant())
        assert "descriptive" in result
        for sample in ("A", "B", "C"):
            assert sample in result["descriptive"]
            assert "mean" in result["descriptive"][sample]

    def test_posthoc_present(self):
        result = repeated_measures_anova(self._records_significant())
        assert "posthoc" in result
        assert len(result["posthoc"]) == 3  # C(3,2) pairs

    def test_empty_data_returns_error(self):
        result = repeated_measures_anova([])
        assert "error" in result

    def test_too_few_samples_returns_error(self):
        records = [{"panelist_id": f"P{i}", "sample_code": "A", "score": 5.0}
                   for i in range(5)]
        result = repeated_measures_anova(records)
        assert "error" in result

    def test_too_few_panelists_returns_error(self):
        records = []
        for pan in range(2):
            for s in ("A", "B", "C"):
                records.append({"panelist_id": f"P{pan}", "sample_code": s, "score": 5.0})
        result = repeated_measures_anova(records)
        assert "error" in result


# ---------------------------------------------------------------------------
# Panelist performance metrics
# ---------------------------------------------------------------------------

class TestComputePanelistMetrics:
    def _data_3samples_2reps(self):
        return {
            "A": [7.0, 7.2],
            "B": [4.0, 3.8],
            "C": [5.5, 5.7],
        }

    def _panel_means(self):
        return {"A": 7.1, "B": 4.0, "C": 5.6}

    def test_output_keys(self):
        result = compute_panelist_metrics(self._data_3samples_2reps(), self._panel_means())
        for key in ("n_samples", "n_reps", "panelist_f", "panelist_p",
                    "can_discriminate", "agreement_r", "retest_r"):
            assert key in result

    def test_can_discriminate_with_clear_separation(self):
        result = compute_panelist_metrics(self._data_3samples_2reps(), self._panel_means())
        assert result["can_discriminate"] is True

    def test_agreement_r_in_range(self):
        result = compute_panelist_metrics(self._data_3samples_2reps(), self._panel_means())
        if result["agreement_r"] is not None:
            assert -1.0 <= result["agreement_r"] <= 1.0

    def test_retest_r_in_range(self):
        result = compute_panelist_metrics(self._data_3samples_2reps(), self._panel_means())
        if result["retest_r"] is not None:
            assert -1.0 <= result["retest_r"] <= 1.0

    def test_single_rep_no_f_stat(self):
        data = {"A": [7.0], "B": [4.0], "C": [5.5]}
        result = compute_panelist_metrics(data, self._panel_means())
        assert result["panelist_f"] is None
        assert result["panelist_p"] is None

    def test_too_few_samples_returns_error(self):
        result = compute_panelist_metrics({"A": [5.0, 6.0]}, {"A": 5.5})
        assert "error" in result


# ---------------------------------------------------------------------------
# TDS dominance curves
# ---------------------------------------------------------------------------

class TestTdsDominanceCurves:
    def _events(self):
        # 3 panelists, 2 samples, 2 attributes
        evs = {
            "P1": {
                "S1": [(0, "sweet", "dominant"), (2000, None, "stop"), (3000, "sour", "dominant")],
                "S2": [(0, "sour", "dominant"), (3000, None, "stop")],
            },
            "P2": {
                "S1": [(0, "sweet", "dominant"), (3000, None, "stop")],
                "S2": [(0, "sweet", "dominant"), (1500, None, "stop"), (2000, "sour", "dominant"), (3000, None, "stop")],
            },
            "P3": {
                "S1": [(0, "sour", "dominant"), (3000, None, "stop")],
                "S2": [(0, "sour", "dominant"), (3000, None, "stop")],
            },
        }
        return evs

    def test_output_structure(self):
        result = tds_dominance_curves(
            self._events(),
            attribute_labels={"sweet": "Sweet", "sour": "Sour"},
        )
        assert "error" not in result
        assert result["n_panelists"] == 3
        assert "dominance_rates" in result
        assert "S1" in result["dominance_rates"]

    def test_dominance_rates_are_fractions(self):
        result = tds_dominance_curves(self._events(), attribute_labels={"sweet": "Sweet", "sour": "Sour"})
        for sample, attr_map in result["dominance_rates"].items():
            for label, rates in attr_map.items():
                for r in rates:
                    assert 0.0 <= r <= 1.0, f"Rate {r} out of range for {sample}/{label}"

    def test_significance_band_keys(self):
        result = tds_dominance_curves(self._events(), attribute_labels={})
        assert "significance_band" in result
        band = result["significance_band"]
        assert "chance_rate" in band and "critical_rate" in band

    def test_empty_events_returns_error(self):
        result = tds_dominance_curves({}, attribute_labels={})
        assert "error" in result

    def test_time_axis_matches_step(self):
        result = tds_dominance_curves(self._events(), attribute_labels={}, step_ms=1000)
        axis = result["time_axis_ms"]
        assert all(axis[i + 1] - axis[i] == 1000 for i in range(len(axis) - 1))


# ---------------------------------------------------------------------------
# TI parameters
# ---------------------------------------------------------------------------

class TestTiParameters:
    def _points(self):
        # 2 panelists, 2 samples
        return {
            "P1": {
                "S1": [(0, 0.0), (1000, 5.0), (2000, 8.0), (3000, 6.0), (4000, 2.0), (5000, 0.0)],
                "S2": [(0, 0.0), (1000, 3.0), (2000, 6.0), (3000, 3.0), (5000, 0.0)],
            },
            "P2": {
                "S1": [(0, 0.0), (1000, 6.0), (2000, 9.0), (3000, 5.0), (4000, 1.0), (5000, 0.0)],
                "S2": [(0, 0.0), (1000, 4.0), (2000, 7.0), (3000, 2.0), (5000, 0.0)],
            },
        }

    def test_output_structure(self):
        result = ti_parameters(self._points())
        assert "error" not in result
        assert "parameters" in result
        assert "mean_curves" in result
        assert "S1" in result["parameters"]
        assert "S2" in result["parameters"]

    def test_param_keys_present(self):
        result = ti_parameters(self._points())
        for pk in ("Imax_mean", "Tmax_mean", "AUC_mean", "onset_slope_mean", "decay_slope_mean"):
            assert pk in result["parameters"]["S1"], f"Missing {pk}"

    def test_imax_is_positive(self):
        result = ti_parameters(self._points())
        assert result["parameters"]["S1"]["Imax_mean"] > 0

    def test_mean_curves_time_and_intensity(self):
        result = ti_parameters(self._points())
        curve = result["mean_curves"]["S1"]
        assert "time_ms" in curve and "intensity" in curve
        assert len(curve["time_ms"]) == len(curve["intensity"])

    def test_n_panelists_counted(self):
        result = ti_parameters(self._points())
        assert result["n_panelists"] == 2


# ---------------------------------------------------------------------------
# Text frequency
# ---------------------------------------------------------------------------

class TestTextFrequency:
    def test_basic_word_count(self):
        responses = ["sweet and fruity", "very sweet", "sweet sour notes", "fruity"]
        result = text_frequency(responses)
        assert result["method"] == "text_frequency"
        freq_map = {entry["word"]: entry["count"] for entry in result["word_freq"]}
        assert freq_map.get("sweet", 0) == 3
        assert freq_map.get("fruity", 0) == 2

    def test_empty_responses_handled(self):
        result = text_frequency(["", None, "  "])  # type: ignore[list-item]
        assert result["total_responses"] == 3
        assert result["non_empty_responses"] == 0
        assert result["word_freq"] == []

    def test_stop_words_excluded(self):
        responses = ["this is very sweet", "very sour indeed"]
        result = text_frequency(responses, stop_words={"very", "this", "is", "indeed"})
        words = [e["word"] for e in result["word_freq"]]
        assert "very" not in words
        assert "sweet" in words

    def test_top_n_limit(self):
        responses = [f"word{i}" for i in range(50)]
        result = text_frequency(responses, top_n=5)
        assert len(result["word_freq"]) <= 5

    def test_pct_is_percentage(self):
        responses = ["sweet", "sweet", "sour"]
        result = text_frequency(responses)
        freq_map = {e["word"]: e for e in result["word_freq"]}
        assert freq_map["sweet"]["pct"] == pytest.approx(66.7, abs=0.1)

    def test_output_keys(self):
        result = text_frequency(["hello world"])
        for key in ("method", "total_responses", "non_empty_responses",
                    "unique_words", "word_freq", "responses"):
            assert key in result


# ---------------------------------------------------------------------------
# PCA
# ---------------------------------------------------------------------------

class TestRunPca:
    def _matrix_4x3(self):
        # 4 samples, 3 attributes
        return {
            "A": {"sweetness": 7.0, "sourness": 2.0, "bitterness": 1.0},
            "B": {"sweetness": 3.0, "sourness": 7.0, "bitterness": 2.0},
            "C": {"sweetness": 5.0, "sourness": 4.0, "bitterness": 5.0},
            "D": {"sweetness": 2.0, "sourness": 3.0, "bitterness": 8.0},
        }

    def test_output_keys(self):
        result = run_pca(self._matrix_4x3())
        for key in ("method", "n_samples", "n_attributes", "samples", "attributes",
                    "sample_coords", "loadings", "explained_variance"):
            assert key in result

    def test_explained_variance_in_valid_range(self):
        # 2 components out of 3 total — partial sum, must be <= 1.0
        result = run_pca(self._matrix_4x3())
        total = sum(result["explained_variance"])
        assert 0.0 < total <= 1.0

    def test_explained_variance_sums_to_one_all_components(self):
        # Request more components than exist — should capture 100%
        result = run_pca(self._matrix_4x3(), n_components=10)
        assert sum(result["explained_variance"]) == pytest.approx(1.0, abs=0.01)

    def test_sample_coords_shape(self):
        result = run_pca(self._matrix_4x3(), n_components=2)
        for sample in ("A", "B", "C", "D"):
            assert len(result["sample_coords"][sample]) == 2

    def test_loadings_shape(self):
        result = run_pca(self._matrix_4x3(), n_components=2)
        for attr in ("sweetness", "sourness", "bitterness"):
            assert len(result["loadings"][attr]) == 2

    def test_too_few_samples_returns_error(self):
        matrix = {"A": {"x": 1.0}, "B": {"x": 2.0}}
        result = run_pca(matrix)
        assert "error" in result

    def test_too_few_attributes_returns_error(self):
        matrix = {f"S{i}": {"x": float(i)} for i in range(4)}
        result = run_pca(matrix)
        assert "error" in result


# ---------------------------------------------------------------------------
# Preference mapping
# ---------------------------------------------------------------------------

class TestPreferenceMapping:
    def _qda(self):
        return {
            "A": {"sweetness": 7.0, "sourness": 2.0, "bitterness": 1.0},
            "B": {"sweetness": 3.0, "sourness": 7.0, "bitterness": 2.0},
            "C": {"sweetness": 5.0, "sourness": 4.0, "bitterness": 5.0},
            "D": {"sweetness": 2.0, "sourness": 3.0, "bitterness": 8.0},
        }

    def _hedonic(self):
        return {
            "C1": {"A": 8.0, "B": 4.0, "C": 6.0, "D": 3.0},
            "C2": {"A": 7.5, "B": 5.0, "C": 6.5, "D": 4.0},
            "C3": {"A": 3.0, "B": 8.0, "C": 5.0, "D": 7.0},
        }

    def test_output_keys_vector_model(self):
        result = preference_mapping(self._qda(), self._hedonic())
        for key in ("method", "model", "n_samples", "n_consumers",
                    "sample_coords", "consumer_vectors", "consumer_r2"):
            assert key in result

    def test_consumer_vectors_present(self):
        result = preference_mapping(self._qda(), self._hedonic())
        assert len(result["consumer_vectors"]) > 0

    def test_consumer_r2_in_range(self):
        result = preference_mapping(self._qda(), self._hedonic())
        for consumer, r2 in result["consumer_r2"].items():
            assert 0.0 <= r2 <= 1.0, f"R² out of range for {consumer}: {r2}"

    def test_ideal_model_returns_ideal_points(self):
        result = preference_mapping(self._qda(), self._hedonic(), model="ideal")
        assert "consumer_ideal_points" in result

    def test_error_propagates_from_pca(self):
        bad_qda = {"A": {"x": 1.0}, "B": {"x": 2.0}}
        result = preference_mapping(bad_qda, self._hedonic())
        assert "error" in result


# ---------------------------------------------------------------------------
# Multiple Factor Analysis
# ---------------------------------------------------------------------------

class TestMultipleFactorAnalysis:
    def _blocks(self):
        return {
            "Panel1": {
                "A": {"sweetness": 7.0, "sourness": 2.0},
                "B": {"sweetness": 3.0, "sourness": 7.0},
                "C": {"sweetness": 5.0, "sourness": 4.0},
                "D": {"sweetness": 2.0, "sourness": 6.0},
            },
            "Panel2": {
                "A": {"texture": 6.0, "aroma": 8.0},
                "B": {"texture": 8.0, "aroma": 3.0},
                "C": {"texture": 5.0, "aroma": 5.0},
                "D": {"texture": 7.0, "aroma": 2.0},
            },
        }

    def test_output_keys(self):
        result = multiple_factor_analysis(self._blocks())
        for key in ("method", "n_samples", "samples", "global_coords",
                    "explained_variance", "block_contributions"):
            assert key in result

    def test_global_coords_for_each_sample(self):
        result = multiple_factor_analysis(self._blocks())
        for s in ("A", "B", "C", "D"):
            assert s in result["global_coords"]

    def test_explained_variance_in_valid_range(self):
        # 2 components out of 4 total — partial sum, must be <= 1.0
        result = multiple_factor_analysis(self._blocks())
        total = sum(result["explained_variance"])
        assert 0.0 < total <= 1.0

    def test_block_contributions_are_positive(self):
        result = multiple_factor_analysis(self._blocks())
        for name, val in result["block_contributions"].items():
            assert val > 0.0, f"Block contribution for {name} is not positive"

    def test_partial_coords_present(self):
        result = multiple_factor_analysis(self._blocks())
        assert "partial_coords" in result
        assert "Panel1" in result["partial_coords"]
        assert "Panel2" in result["partial_coords"]

    def test_too_few_blocks_returns_error(self):
        result = multiple_factor_analysis({"OnlyBlock": {"A": {"x": 1.0}, "B": {"x": 2.0}, "C": {"x": 3.0}}})
        assert "error" in result

    def test_too_few_samples_returns_error(self):
        blocks = {
            "B1": {"A": {"x": 1.0}, "B": {"x": 2.0}},
            "B2": {"A": {"y": 1.0}, "B": {"y": 2.0}},
        }
        result = multiple_factor_analysis(blocks)
        assert "error" in result
