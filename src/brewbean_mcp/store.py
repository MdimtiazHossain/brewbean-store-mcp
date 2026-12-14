"""Data layer for the Brew & Bean store.

The demo reads CSV files. A real client swaps this class for one that calls the
Shopify or WooCommerce API; the MCP tools in server.py only use the methods below.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
ITEM_RE = re.compile(r"^(?P<name>.+?) x(?P<qty>\d+)")

ORDER_FIELDS = [
    "order_no", "email", "customer_name", "order_date", "status", "items",
    "total_usd", "shipping_method", "carrier", "tracking_no", "last_update", "internal_note",
]


def business_days_between(start: date, end: date) -> int:
    """Number of weekdays after `start` up to and including `end`."""
    if end <= start:
        return 0
    days = 0
    d = start
    while d < end:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days += 1
    return days


def parse_items(items: str) -> list[tuple[str, int]]:
    """'House Blend x2 (whole bean), Paper Cone Filters x1' -> [('House Blend', 2), ...]"""
    out = []
    for part in items.split(","):
        m = ITEM_RE.match(part.strip())
        if m:
            out.append((m.group("name").strip(), int(m.group("qty"))))
    return out


@dataclass
class Attention:
    order_no: str
    reason: str
    days: int
    customer_name: str
    status: str


class Store:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)

    # ---------- reading ----------
    def _read(self, name: str) -> list[dict]:
        with open(self.data_dir / name, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def products(self) -> list[dict]:
        rows = self._read("products.csv")
        for r in rows:
            r["price_usd"] = float(r["price_usd"])
            r["stock"] = int(r["stock"])
        return rows

    def orders(self) -> list[dict]:
        rows = self._read("orders.csv")
        for r in rows:
            r["total_usd"] = float(r["total_usd"])
        return rows

    def tickets(self) -> list[dict]:
        return self._read("tickets.csv")

    def policies(self) -> str:
        return (self.data_dir / "policies.md").read_text(encoding="utf-8")

    # ---------- products ----------
    def search_products(self, query: str = "", category: str | None = None,
                        in_stock_only: bool = False) -> list[dict]:
        words = [w for w in query.lower().split() if w]
        out = []
        for p in self.products():
            if category and p["category"].lower() != category.lower():
                continue
            if in_stock_only and p["stock"] <= 0:
                continue
            text = " ".join(str(p[k]) for k in ("sku", "name", "category", "origin", "roast",
                                                "tasting_notes", "description")).lower()
            if all(w in text for w in words):
                out.append(p)
        return out

    def stock_report(self, threshold: int = 10) -> dict:
        ps = [p for p in self.products() if p["stock"] < 900]  # 999 = digital / subscription
        return {
            "out_of_stock": [{"sku": p["sku"], "name": p["name"]} for p in ps if p["stock"] <= 0],
            "low_stock": sorted(
                [{"sku": p["sku"], "name": p["name"], "stock": p["stock"]}
                 for p in ps if 0 < p["stock"] <= threshold],
                key=lambda x: x["stock"]),
            "threshold": threshold,
        }

    # ---------- orders ----------
    def get_order(self, order_no: str) -> dict | None:
        order_no = str(order_no).strip().lstrip("#")
        return next((o for o in self.orders() if o["order_no"] == order_no), None)

    def find_orders(self, status: str | None = None, customer: str | None = None,
                    since: str | None = None, until: str | None = None) -> list[dict]:
        out = []
        for o in self.orders():
            if status and o["status"] != status.lower():
                continue
            if customer and customer.lower() not in (o["customer_name"] + " " + o["email"]).lower():
                continue
            if since and o["order_date"] < since:
                continue
            if until and o["order_date"] > until:
                continue
            out.append(o)
        return sorted(out, key=lambda o: o["order_date"], reverse=True)

    def orders_needing_attention(self, today: date) -> list[Attention]:
        """Rules a store owner would check by hand every morning."""
        out: list[Attention] = []
        for o in self.orders():
            ordered = date.fromisoformat(o["order_date"])
            m = DATE_RE.search(o["last_update"])
            last = date.fromisoformat(m.group(1)) if m else ordered
            text = (o["last_update"] + " " + o["internal_note"]).lower()
            if o["status"] == "unfulfilled":
                d = business_days_between(ordered, today)
                if d > 3:
                    out.append(Attention(o["order_no"], "Paid but not shipped for more than 3 business days",
                                         d, o["customer_name"], o["status"]))
            elif o["status"] == "shipped":
                d = business_days_between(last, today)
                if "customs" in text and d >= 5:
                    out.append(Attention(o["order_no"], "Stuck in customs for 5+ business days", d,
                                         o["customer_name"], o["status"]))
                elif "label created" in text and d >= 2:
                    out.append(Attention(o["order_no"], "Label created but carrier has not picked it up", d,
                                         o["customer_name"], o["status"]))
                elif "delivered" not in text and d >= 5:
                    out.append(Attention(o["order_no"], "No tracking update for 5+ business days (open a carrier claim)",
                                         d, o["customer_name"], o["status"]))
            elif o["status"] == "delivered" and re.search(r"wrong|cracked|damaged|broken", text) \
                    and "approved" not in text and "sent" not in text:
                out.append(Attention(o["order_no"], "Customer reported a problem: " + o["internal_note"],
                                     business_days_between(last, today), o["customer_name"], o["status"]))
        return sorted(out, key=lambda a: -a.days)

    def sales_summary(self, since: str, until: str) -> dict:
        orders = [o for o in self.find_orders(since=since, until=until)]
        paid = [o for o in orders if o["status"] not in ("cancelled", "refunded")]
        qty: Counter = Counter()
        for o in paid:
            for name, n in parse_items(o["items"]):
                qty[name] += n
        revenue = round(sum(o["total_usd"] for o in paid), 2)
        return {
            "since": since, "until": until,
            "orders": len(orders),
            "paid_orders": len(paid),
            "cancelled_or_refunded": len(orders) - len(paid),
            "revenue_usd": revenue,
            "average_order_usd": round(revenue / len(paid), 2) if paid else 0.0,
            "top_items": [{"name": k, "qty": v} for k, v in qty.most_common(5)],
        }

    # ---------- writing ----------
    def add_order_note(self, order_no: str, note: str, today: date) -> dict:
        note = note.strip().replace("\n", " ")
        if not note:
            raise ValueError("Note is empty.")
        rows = self._read("orders.csv")
        target = next((r for r in rows if r["order_no"] == str(order_no).strip().lstrip("#")), None)
        if target is None:
            raise KeyError(f"Order {order_no} not found.")
        stamp = f"{today.isoformat()}: {note}"
        target["internal_note"] = f"{target['internal_note']} | {stamp}" if target["internal_note"] else stamp
        tmp = self.data_dir / "orders.csv.tmp"
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=ORDER_FIELDS)
            w.writeheader()
            w.writerows(rows)
        tmp.replace(self.data_dir / "orders.csv")  # atomic swap: never leaves a half-written file
        return {"order_no": target["order_no"], "internal_note": target["internal_note"]}

    def list_tickets(self, status: str | None = "open") -> list[dict]:
        ts = self.tickets()
        if status:
            ts = [t for t in ts if t["status"] == status]
        order = {"high": 0, "normal": 1}
        return sorted(ts, key=lambda t: (order.get(t["priority"], 2), t["created"]))
