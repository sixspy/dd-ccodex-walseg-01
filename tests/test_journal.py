def _login(client):
    client.post("/api/auth/login", json={"login": "walseg01", "password": "walseg01"})


def test_journal_seed_rows(client):
    _login(client)
    res = client.get("/api/journal/recent")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) >= 1
    assert any(row["action"] == "seed_segment" for row in items)


def test_slotbook_discover(client):
    _login(client)
    res = client.get("/api/slotbook/faults")
    items = res.json()["items"]
    assert len(items) == 15
    by_slug = {item["slug"]: item for item in items}
    slugs = set(by_slug)
    assert "torn_magic" in slugs
    assert "mix_read_quarantine" in slugs
    # walseg-01：切口 01 已按乙路径全链接线，其余 14 个切口仍为空桩。
    torn = by_slug["torn_magic"]
    assert torn["wired"] is True
    assert torn["policy_path"] == "B_QUARANTINE_STRIP"
    assert torn["policy_id"].startswith("walseg-01.torn-magic.")
    assert set(torn["surfaces"]) == {
        "magic_gate",
        "segment_volume_ledger",
        "decode_page_lamp",
    }
    assert all(
        by_slug[slug]["wired"] is False
        for slug in slugs
        if slug != "torn_magic"
    )
