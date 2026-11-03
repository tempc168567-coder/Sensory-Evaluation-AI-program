"""Attribute Excel import parser — pure functions, no DB required."""
from io import BytesIO

import pytest

from api.modules.lexicon.xlsx_import import build_attribute_import_template, parse_attribute_rows


def _xlsx(headers: list[str], rows: list[list]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestParseAttributeRows:
    def test_minimal_term_only(self):
        rows = parse_attribute_rows(_xlsx(["term"], [["vanilla"], ["caramel"]]))
        assert [r.term for r in rows] == ["vanilla", "caramel"]
        assert rows[0].row == 2
        assert rows[1].row == 3
        assert rows[0].modality is None
        assert rows[0].term_localized == {}
        assert rows[0].anchors == {}

    def test_header_is_case_insensitive_and_trims_spaces(self):
        rows = parse_attribute_rows(_xlsx(["  Term  ", "Modality"], [["vanilla", "aroma"]]))
        assert rows[0].term == "vanilla"
        assert rows[0].modality == "aroma"

    def test_missing_term_column_raises(self):
        with pytest.raises(ValueError, match="term"):
            parse_attribute_rows(_xlsx(["modality", "definition"], [["aroma", "x"]]))

    def test_empty_workbook_raises(self):
        from openpyxl import Workbook

        buf = BytesIO()
        Workbook().save(buf)
        with pytest.raises(ValueError):
            parse_attribute_rows(buf.getvalue())

    def test_not_an_xlsx_file_raises(self):
        with pytest.raises(ValueError, match="xlsx"):
            parse_attribute_rows(b"not a real xlsx file")

    def test_dynamic_term_localized_columns(self):
        rows = parse_attribute_rows(_xlsx(
            ["term", "term_zh", "term_en", "term_fr"],
            [["vanilla", "香草", "vanilla", ""]],
        ))
        assert rows[0].term_localized == {"zh": "香草", "en": "vanilla"}
        assert "fr" not in rows[0].term_localized  # blank cell omitted

    def test_dynamic_anchor_columns(self):
        rows = parse_attribute_rows(_xlsx(
            ["term", "anchor_low", "anchor_high", "anchor_mid"],
            [["sweetness", "none", "very strong", None]],
        ))
        assert rows[0].anchors == {"low": "none", "high": "very strong"}
        assert "mid" not in rows[0].anchors

    def test_display_order_parsed_as_int(self):
        rows = parse_attribute_rows(_xlsx(
            ["term", "display_order"], [["vanilla", 3], ["caramel", "5"]],
        ))
        assert rows[0].display_order == 3
        assert rows[1].display_order == 5

    def test_invalid_display_order_falls_back_to_none(self):
        rows = parse_attribute_rows(_xlsx(["term", "display_order"], [["vanilla", "not-a-number"]]))
        assert rows[0].display_order is None

    def test_missing_term_cell_kept_as_empty_string_row(self):
        """A row with other data but a blank term cell must still surface as a
        failed-row candidate for the caller (empty term, not silently dropped)."""
        rows = parse_attribute_rows(_xlsx(["term", "modality"], [["", "aroma"]]))
        assert len(rows) == 1
        assert rows[0].term == ""
        assert rows[0].modality == "aroma"

    def test_fully_blank_row_is_skipped(self):
        rows = parse_attribute_rows(_xlsx(
            ["term", "modality"], [["vanilla", "aroma"], [None, None]],
        ))
        assert len(rows) == 1

    def test_row_numbers_account_for_header(self):
        rows = parse_attribute_rows(_xlsx(["term"], [["a"], ["b"], ["c"]]))
        assert [r.row for r in rows] == [2, 3, 4]


class TestBuildAttributeImportTemplate:
    def test_round_trips_through_parser(self):
        content = build_attribute_import_template()
        rows = parse_attribute_rows(content)
        assert len(rows) == 1
        assert rows[0].term == "vanilla"
        assert rows[0].modality == "aroma"
        assert rows[0].term_localized == {"zh": "香草", "en": "vanilla"}
        assert rows[0].anchors == {"low": "none", "high": "strong"}
        assert rows[0].display_order == 1

    def test_is_a_valid_xlsx_byte_stream(self):
        content = build_attribute_import_template()
        assert content[:2] == b"PK"  # xlsx is a zip container
