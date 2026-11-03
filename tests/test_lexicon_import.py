"""Attribute Excel import — integration tests against the real API + DB."""
from io import BytesIO
from uuid import uuid4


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


def _upload_file(content: bytes, filename: str = "attrs.xlsx"):
    return {
        "file": (
            filename, content,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }


async def _create_lexicon(client, auth, name: str | None = None) -> str:
    r = await client.post("/api/v1/lexicons", json={
        "name": name or f"Import Test Lexicon {uuid4().hex[:8]}",
    }, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


class TestAttributeImport:
    async def test_imports_new_attributes_and_attaches_to_lexicon(self, client, auth):
        lexicon_id = await _create_lexicon(client, auth)
        term = f"vanilla-{uuid4().hex[:8]}"

        content = _xlsx(
            ["term", "modality", "definition", "term_zh", "anchor_low", "anchor_high"],
            [[term, "aroma", "Sweet vanilla aroma", "香草", "none", "strong"]],
        )
        r = await client.post(
            f"/api/v1/lexicons/{lexicon_id}/attributes/import",
            files=_upload_file(content), headers=auth,
        )
        assert r.status_code == 200, r.text
        result = r.json()
        assert result == {"total_rows": 1, "imported_rows": 1, "failed_rows": 0, "errors": []}

        detail = (await client.get(f"/api/v1/lexicons/{lexicon_id}", headers=auth)).json()
        assert detail["attribute_count"] == 1
        attr = detail["attributes"][0]
        assert attr["term"] == term
        assert attr["modality"] == "aroma"
        assert attr["definition"] == "Sweet vanilla aroma"
        assert attr["term_localized"] == {"zh": "香草"}
        assert attr["anchors"] == {"low": "none", "high": "strong"}

    async def test_multiple_rows_preserve_display_order(self, client, auth):
        lexicon_id = await _create_lexicon(client, auth)
        prefix = uuid4().hex[:8]
        content = _xlsx(
            ["term", "display_order"],
            [[f"{prefix}-zzz-last", 2], [f"{prefix}-aaa-first", 1]],
        )
        r = await client.post(
            f"/api/v1/lexicons/{lexicon_id}/attributes/import",
            files=_upload_file(content), headers=auth,
        )
        assert r.status_code == 200, r.text
        assert r.json()["imported_rows"] == 2

        detail = (await client.get(f"/api/v1/lexicons/{lexicon_id}", headers=auth)).json()
        terms_in_order = [a["term"] for a in detail["attributes"]]
        assert terms_in_order == [f"{prefix}-aaa-first", f"{prefix}-zzz-last"]

    async def test_reimport_updates_existing_attribute_instead_of_duplicating(self, client, auth):
        lexicon_id = await _create_lexicon(client, auth)
        term = f"caramel-{uuid4().hex[:8]}"

        first = _xlsx(["term", "definition", "anchor_low"], [[term, "v1 def", "weak"]])
        r1 = await client.post(
            f"/api/v1/lexicons/{lexicon_id}/attributes/import",
            files=_upload_file(first), headers=auth,
        )
        assert r1.status_code == 200 and r1.json()["imported_rows"] == 1

        second = _xlsx(["term", "definition", "anchor_high"], [[term, "v2 def", "strong"]])
        r2 = await client.post(
            f"/api/v1/lexicons/{lexicon_id}/attributes/import",
            files=_upload_file(second), headers=auth,
        )
        assert r2.status_code == 200 and r2.json()["imported_rows"] == 1

        detail = (await client.get(f"/api/v1/lexicons/{lexicon_id}", headers=auth)).json()
        matching = [a for a in detail["attributes"] if a["term"] == term]
        assert len(matching) == 1, "re-importing the same term must update, not duplicate"
        attr = matching[0]
        assert attr["definition"] == "v2 def"
        # anchors JSONB merge: the low key from the first import survives
        assert attr["anchors"] == {"low": "weak", "high": "strong"}

    async def test_same_term_in_two_lexicons_is_shared_not_duplicated(self, client, auth):
        lex_a = await _create_lexicon(client, auth)
        lex_b = await _create_lexicon(client, auth)
        term = f"shared-{uuid4().hex[:8]}"

        for lex_id in (lex_a, lex_b):
            r = await client.post(
                f"/api/v1/lexicons/{lex_id}/attributes/import",
                files=_upload_file(_xlsx(["term"], [[term]])), headers=auth,
            )
            assert r.status_code == 200 and r.json()["imported_rows"] == 1

        detail_a = (await client.get(f"/api/v1/lexicons/{lex_a}", headers=auth)).json()
        detail_b = (await client.get(f"/api/v1/lexicons/{lex_b}", headers=auth)).json()
        assert detail_a["attributes"][0]["id"] == detail_b["attributes"][0]["id"]

    async def test_missing_term_row_is_reported_as_failed_without_aborting_others(
        self, client, auth,
    ):
        lexicon_id = await _create_lexicon(client, auth)
        prefix = uuid4().hex[:8]
        content = _xlsx(
            ["term", "modality"],
            [["", "aroma"], [f"{prefix}-valid", "taste"]],
        )
        r = await client.post(
            f"/api/v1/lexicons/{lexicon_id}/attributes/import",
            files=_upload_file(content), headers=auth,
        )
        assert r.status_code == 200, r.text
        result = r.json()
        assert result["total_rows"] == 2
        assert result["imported_rows"] == 1
        assert result["failed_rows"] == 1
        assert result["errors"] == [
            {"row": 2, "field": "term", "message": "Required field is empty"},
        ]

        detail = (await client.get(f"/api/v1/lexicons/{lexicon_id}", headers=auth)).json()
        assert detail["attribute_count"] == 1
        assert detail["attributes"][0]["term"] == f"{prefix}-valid"

    async def test_missing_term_header_returns_400(self, client, auth):
        lexicon_id = await _create_lexicon(client, auth)
        content = _xlsx(["modality", "definition"], [["aroma", "x"]])
        r = await client.post(
            f"/api/v1/lexicons/{lexicon_id}/attributes/import",
            files=_upload_file(content), headers=auth,
        )
        assert r.status_code == 400
        assert "term" in r.json()["detail"]

    async def test_not_an_xlsx_file_returns_400(self, client, auth):
        r = await client.post(
            f"/api/v1/lexicons/{(await _create_lexicon(client, auth))}/attributes/import",
            files=_upload_file(b"this is not an xlsx file", filename="attrs.xlsx"), headers=auth,
        )
        assert r.status_code == 400

    async def test_unknown_lexicon_returns_404(self, client, auth):
        content = _xlsx(["term"], [["vanilla"]])
        r = await client.post(
            f"/api/v1/lexicons/{uuid4()}/attributes/import",
            files=_upload_file(content), headers=auth,
        )
        assert r.status_code == 404

    async def test_download_template_returns_valid_xlsx(self, client, auth):
        r = await client.get("/api/v1/attributes/import-template", headers=auth)
        assert r.status_code == 200
        assert r.headers["content-type"] == (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        assert r.content[:2] == b"PK"
