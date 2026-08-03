"""Unit tests for DFC / TCATA analysis methods and XLSX / PPTX renderers."""
from datetime import datetime, timezone

from api.modules.analytics.methods.dfc import dfc_analysis
from api.modules.analytics.methods.tcata import tcata_citation_curves
from api.modules.exports.pptx_report import render_analysis_pptx
from api.modules.exports.xlsx_export import rows_to_xlsx
from api.modules.runtime.screener import eval_condition
from api.modules.studies.question_configs import (
    validate_condition,
    validate_question_config,
    validate_screener_config,
)


class TestDfcAnalysis:
    def test_detects_difference_vs_control(self):
        groups = {
            "CTRL": [1.0, 1.5, 1.2, 0.8, 1.1, 1.3],
            "T1":   [5.0, 5.5, 4.8, 5.2, 5.1, 4.9],   # clearly different
            "T2":   [1.1, 1.4, 1.0, 1.2, 0.9, 1.3],   # same as control
        }
        result = dfc_analysis(groups, control_code="CTRL", alpha=0.05)
        assert result["method"] == "dfc"
        assert result["control_sample"] == "CTRL"
        assert result["significant"] is True

        by_sample = {c["sample"]: c for c in result["dunnett"]}
        assert by_sample["T1"]["significant"] is True
        assert by_sample["T2"]["significant"] is False
        assert result["descriptive"]["CTRL"]["is_control"] is True
        assert abs(result["descriptive"]["T2"]["adjusted_difference"]) < 0.5

    def test_missing_control_errors(self):
        result = dfc_analysis({"A": [1, 2], "B": [2, 3]}, control_code="CTRL")
        assert "error" in result


class TestTcataCurves:
    def test_citation_proportions(self):
        # Two panelists, one sample; attribute a1 checked by both at t=0,
        # unchecked by panelist p1 at t=5000.
        events = {
            "p1": {"S1": [(0, "a1", "check"), (5000, "a1", "uncheck")]},
            "p2": {"S1": [(0, "a1", "check")]},
        }
        result = tcata_citation_curves(events, {"a1": "Sweet"}, step_ms=1000)
        assert result["method"] == "tcata_curves"
        assert result["samples"] == ["S1"]
        assert result["n_evaluations"]["S1"] == 2

        curve = result["citation_proportions"]["S1"]["Sweet"]
        grid = result["time_grid_ms"]
        # At t=0 both have it on; after t=5000 only p2 does
        assert curve[grid.index(0)] == 1.0
        assert curve[grid.index(5000)] == 0.5

    def test_empty_events_error(self):
        assert "error" in tcata_citation_curves({}, {}, step_ms=500)


class TestQuestionConfigs:
    def test_dfc_config_schema(self):
        assert validate_question_config("dfc", {"scale_max": 10, "control_sample": "CTRL"}) == []
        assert validate_question_config("dfc", {"scale_max": 10}) != []

    def test_tcata_config_schema(self):
        ok = {
            "duration_ms": 60000,
            "attribute_pool": [
                {"attribute_id": "00000000-0000-0000-0000-000000000001", "label": "Sweet"},
                {"attribute_id": "00000000-0000-0000-0000-000000000002", "label": "Bitter"},
            ],
            "fading": True,
        }
        assert validate_question_config("tcata", ok) == []
        assert validate_question_config("tcata", {"duration_ms": 60000}) != []


class TestConditionValidation:
    def test_valid_conditions(self):
        assert validate_condition({"question_code": "Q1", "op": "eq", "value": "yes"}) == []
        assert validate_condition({"and": [
            {"question_code": "Q1", "op": "gte", "value": 18},
            {"or": [
                {"question_code": "Q2", "op": "in", "value": ["a", "b"]},
                {"question_code": "Q3", "op": "ne", "value": 0},
            ]},
        ]}) == []

    def test_invalid_conditions(self):
        assert validate_condition({"question_code": "Q1", "op": "??", "value": 1}) != []
        assert validate_condition({"and": []}) != []
        assert validate_condition({}) != []

    def test_screener_config(self):
        ok = {
            "disqualify_when": {"question_code": "AGE", "op": "lt", "value": 18},
            "quotas": [{"name": "f", "when": {"question_code": "SEX", "op": "eq", "value": "F"}, "limit": 10}],
        }
        assert validate_screener_config(ok) == []
        dup = {"quotas": [
            {"name": "x", "when": {"question_code": "A", "op": "eq", "value": 1}, "limit": 1},
            {"name": "x", "when": {"question_code": "B", "op": "eq", "value": 2}, "limit": 2},
        ]}
        assert any("unique" in e for e in validate_screener_config(dup))


class TestConditionEvaluator:
    def test_ops(self):
        answers = {"AGE": 25, "SEX": "F", "OK": True}
        assert eval_condition({"question_code": "AGE", "op": "gte", "value": 18}, answers)
        assert not eval_condition({"question_code": "AGE", "op": "lt", "value": 18}, answers)
        assert eval_condition({"question_code": "SEX", "op": "in", "value": ["F", "M"]}, answers)
        assert eval_condition({"question_code": "OK", "op": "eq", "value": True}, answers)
        # Missing answer → False
        assert not eval_condition({"question_code": "NOPE", "op": "eq", "value": 1}, answers)

    def test_boolean_matches_js_coercion(self):
        # The runner compares String(true) === "true"
        assert eval_condition({"question_code": "OK", "op": "eq", "value": "true"}, {"OK": True})

    def test_and_or(self):
        answers = {"A": 1, "B": 2}
        assert eval_condition({"and": [
            {"question_code": "A", "op": "eq", "value": 1},
            {"question_code": "B", "op": "eq", "value": 2},
        ]}, answers)
        assert eval_condition({"or": [
            {"question_code": "A", "op": "eq", "value": 99},
            {"question_code": "B", "op": "eq", "value": 2},
        ]}, answers)


class TestXlsxExport:
    def test_renders_workbook(self):
        from io import BytesIO

        from openpyxl import load_workbook

        rows = [
            {"question_code": "OVERALL", "score": 7, "ratio": 0.5,
             "when": datetime(2026, 7, 1, tzinfo=timezone.utc), "note": None},
            {"question_code": "SWEET", "score": 4, "ratio": 1.25,
             "when": datetime(2026, 7, 2, tzinfo=timezone.utc), "note": "ok"},
        ]
        data = rows_to_xlsx(rows)
        wb = load_workbook(BytesIO(data))
        ws = wb.active
        assert ws["A1"].value == "question_code"
        assert ws["B2"].value == 7          # numeric preserved
        assert ws["C3"].value == 1.25

    def test_empty(self):
        assert rows_to_xlsx([])  # produces a valid non-empty file


class TestPptxExport:
    def test_renders_presentation(self):
        from io import BytesIO

        from pptx import Presentation

        analysis = {
            "method": "dfc",
            "parameters": {"question_code": "DOD", "alpha": 0.05},
            "result": {
                "method": "dfc",
                "control_sample": "CTRL",
                "p_value": 0.001,
                "significant": True,
                "descriptive": {
                    "CTRL": {"n": 6, "mean": 1.15, "sd": 0.24, "adjusted_difference": 0.0, "is_control": True},
                    "T1": {"n": 6, "mean": 5.08, "sd": 0.25, "adjusted_difference": 3.93, "is_control": False},
                },
                "dunnett": [
                    {"sample": "T1", "mean_diff_vs_control": 3.93, "statistic": 25.1,
                     "p_adj": 0.0001, "significant": True},
                ],
                "time_grid_ms": list(range(0, 60000, 500)),  # long series → skipped with note
            },
            "created_at": "2026-07-06T00:00:00Z",
        }
        data = render_analysis_pptx(analysis, study_title="QC Study", study_code="QC01")
        prs = Presentation(BytesIO(data))
        assert len(prs.slides) >= 3  # title + params/results + tables
