import shutil
from datetime import date
from pathlib import Path

import pytest

from brewbean_mcp.store import Store, business_days_between, parse_items

DATA = Path(__file__).resolve().parents[1] / "data"
TODAY = date(2026, 12, 15)  # Tuesday


@pytest.fixture
def store(tmp_path):
    for f in DATA.iterdir():
        shutil.copy(f, tmp_path / f.name)
    return Store(tmp_path)


def test_business_days_skip_weekend():
    assert business_days_between(date(2026, 12, 11), date(2026, 12, 14)) == 1  # Fri -> Mon
    assert business_days_between(date(2026, 12, 7), date(2026, 12, 15)) == 6
    assert business_days_between(date(2026, 12, 15), date(2026, 12, 15)) == 0


def test_parse_items():
    assert parse_items("Ethiopia Yirgacheffe x1 (pour-over), Paper Cone Filters x1") == [
        ("Ethiopia Yirgacheffe", 1), ("Paper Cone Filters", 1)]
    assert parse_items("Espresso Blend 'Night Owl' x3 (espresso)") == [("Espresso Blend 'Night Owl'", 3)]


def test_search_products_words_and_stock(store):
    names = [p["name"] for p in store.search_products("chocolate", category="coffee")]
    assert "Brazil Cerrado" in names and "Ethiopia Yirgacheffe" not in names
    assert all(p["stock"] > 0 for p in store.search_products("", in_stock_only=True))
    assert store.search_products("matcha") == []


def test_stock_report(store):
    r = store.stock_report(threshold=10)
    assert {p["sku"] for p in r["out_of_stock"]} == {"BB-KEN-12", "BB-AERO", "BB-CHAI"}
    low = [p["sku"] for p in r["low_stock"]]
    assert low[0] == "BB-GRD-EL"  # 6 left, lowest first
    assert "BB-GIFT-25" not in low  # digital items are ignored


def test_get_and_find_orders(store):
    assert store.get_order("#1003")["customer_name"] == "Olivia Brown"
    assert store.get_order("9999") is None
    unf = store.find_orders(status="unfulfilled")
    assert [o["order_no"] for o in unf][0] == "1019"  # newest first
    assert len(store.find_orders(customer="olivia")) == 1


def test_orders_needing_attention(store):
    found = {a.order_no: a.reason for a in store.orders_needing_attention(TODAY)}
    assert set(found) == {"1004", "1008", "1018", "1015"}
    assert "customs" in found["1008"]
    assert "claim" in found["1004"]
    assert "1010" not in found  # problem already handled (replacement approved)


def test_sales_summary(store):
    s = store.sales_summary("2026-12-01", "2026-12-13")
    assert s["orders"] == 16
    assert s["cancelled_or_refunded"] == 1  # 1011
    paid = [o for o in store.find_orders(since="2026-12-01", until="2026-12-13")
            if o["status"] not in ("cancelled", "refunded")]
    assert s["revenue_usd"] == round(sum(o["total_usd"] for o in paid), 2)
    assert s["top_items"][0] == {"name": "Espresso Blend 'Night Owl'", "qty": 3}


def test_add_order_note_appends_and_keeps_file_valid(store):
    r = store.add_order_note("1004", "Opened USPS claim #123", TODAY)
    assert r["internal_note"] == "tracking stuck | 2026-12-15: Opened USPS claim #123"
    assert store.get_order("1004")["internal_note"].endswith("claim #123")
    assert len(store.orders()) == 20
    with pytest.raises(KeyError):
        store.add_order_note("9999", "x", TODAY)
    with pytest.raises(ValueError):
        store.add_order_note("1004", "   ", TODAY)


def test_tickets_high_priority_first(store):
    t = store.list_tickets("open")
    assert len(t) == 5 and t[0]["priority"] == "high"
    assert all(x["status"] == "open" for x in t)
