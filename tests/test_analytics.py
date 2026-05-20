"""Analytics method unit tests — pure functions, no DB or Redis required."""
import pytest
from api.modules.analytics.methods.binomial import binomial_discrimination
from api.modules.analytics.methods.anova import oneway_anova
from api.modules.analytics.methods.cata import cochran_q_test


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
