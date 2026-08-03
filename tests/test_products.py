"""Products & samples catalog tests, focused on quick-add dedup from the study form."""


class TestCatalogQuickAdd:
    async def test_quick_add_reuses_same_named_product(self, client, auth):
        """Repeated quick-adds of the same product name reuse one catalog product."""
        name = "Dedup Espresso Blend"

        # First quick-add: creates product + sample
        r1 = await client.post("/api/v1/catalog/samples", json={
            "product_name": name, "lot_code": "LOT-1",
        }, headers=auth)
        assert r1.status_code == 201, r1.text
        s1 = r1.json()
        assert s1["product_name"] == name
        assert s1["lot_code"] == "LOT-1"

        # Second quick-add with the same product name: reuse product, new sample
        r2 = await client.post("/api/v1/catalog/samples", json={
            "product_name": name, "lot_code": "LOT-2",
        }, headers=auth)
        assert r2.status_code == 201, r2.text
        s2 = r2.json()

        assert s2["product_id"] == s1["product_id"], "same-named product must be reused"
        assert s2["id"] != s1["id"], "each quick-add is a distinct sample"

        # Exactly one product carries this name in the catalog
        r = await client.get("/api/v1/products", headers=auth)
        assert r.status_code == 200
        matching = [p for p in r.json() if p["name"] == name]
        assert len(matching) == 1, f"expected 1 product named {name!r}, got {len(matching)}"

        # Both samples are visible in the flat catalog under that product
        r = await client.get("/api/v1/catalog/samples", headers=auth)
        assert r.status_code == 200
        lots = [s["lot_code"] for s in r.json() if s["product_id"] == s1["product_id"]]
        assert "LOT-1" in lots and "LOT-2" in lots

    async def test_distinct_names_create_distinct_products(self, client, auth):
        r1 = await client.post("/api/v1/catalog/samples", json={
            "product_name": "Distinct Product One", "lot_code": "X1",
        }, headers=auth)
        r2 = await client.post("/api/v1/catalog/samples", json={
            "product_name": "Distinct Product Two", "lot_code": "X2",
        }, headers=auth)
        assert r1.status_code == 201 and r2.status_code == 201
        assert r1.json()["product_id"] != r2.json()["product_id"]
