"""MCP server: lets a store owner ask Claude about their Brew & Bean store in plain English.

Run:  python -m brewbean_mcp.server        (stdio, for Claude Desktop / Claude Code)
Env:  BREWBEAN_DATA  folder with products.csv, orders.csv, tickets.csv, policies.md
      BREWBEAN_TODAY optional fixed date (YYYY-MM-DD) for demos and tests
"""

from __future__ import annotations

import os
from dataclasses import asdict
from datetime import date
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from .store import Store

DEFAULT_DATA = Path(__file__).resolve().parents[2] / "data"
store = Store(os.environ.get("BREWBEAN_DATA", DEFAULT_DATA))

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


def today() -> date:
    fixed = os.environ.get("BREWBEAN_TODAY")
    return date.fromisoformat(fixed) if fixed else date.today()


mcp = MCPServer(
    name="brewbean-store",
    title="Brew & Bean store assistant",
    version="1.0.0",
    instructions=(
        "Tools for the owner of Brew & Bean Coffee Co. (demo online coffee store). "
        "Use them to answer questions about products, stock, orders, tickets and sales. "
        "Always look data up with a tool instead of guessing. Before calling add_order_note, "
        "show the owner the exact note and get a yes."
    ),
)


@mcp.tool(annotations=READ_ONLY)
def search_products(query: str = "", category: str | None = None, in_stock_only: bool = False) -> list[dict]:
    """Search the catalog by words (name, origin, roast, tasting notes).
    category: coffee, equipment, merch, subscription, gift card or bundle. Empty query lists everything."""
    return store.search_products(query, category, in_stock_only)


@mcp.tool(annotations=READ_ONLY)
def stock_report(threshold: int = 10) -> dict:
    """Out-of-stock products and products with stock at or below `threshold` (lowest first)."""
    return store.stock_report(threshold)


@mcp.tool(annotations=READ_ONLY)
def get_order(order_no: str) -> dict:
    """Full details of one order, including the private internal note."""
    o = store.get_order(order_no)
    return o if o else {"error": f"No order {order_no}."}


@mcp.tool(annotations=READ_ONLY)
def find_orders(status: str | None = None, customer: str | None = None,
                since: str | None = None, until: str | None = None) -> list[dict]:
    """List orders, newest first. status: unfulfilled, shipped, delivered, cancelled or refunded.
    customer matches name or email. since/until are order dates YYYY-MM-DD (inclusive)."""
    return store.find_orders(status, customer, since, until)


@mcp.tool(annotations=READ_ONLY)
def orders_needing_attention() -> list[dict]:
    """Morning check: orders that are late, stuck in transit or customs, not picked up by the carrier,
    or have an unresolved customer problem. Most overdue first."""
    return [asdict(a) for a in store.orders_needing_attention(today())]


@mcp.tool(annotations=READ_ONLY)
def sales_summary(since: str, until: str) -> dict:
    """Orders, revenue (excluding cancelled and refunded), average order and top 5 items
    for order dates between since and until (YYYY-MM-DD, inclusive)."""
    return store.sales_summary(since, until)


@mcp.tool(annotations=READ_ONLY)
def list_tickets(status: str | None = "open") -> list[dict]:
    """Support tickets handed over by the customer chat agent. status: open, closed, or empty for all.
    High priority first."""
    return store.list_tickets(status or None)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                      idempotentHint=False, openWorldHint=False))
def add_order_note(order_no: str, note: str) -> dict:
    """Append a dated private note to an order (never overwrites earlier notes).
    Only call after the owner confirmed the exact note text."""
    try:
        return store.add_order_note(order_no, note, today())
    except (KeyError, ValueError) as e:
        return {"error": str(e)}


@mcp.resource("store://policies", name="policies", mime_type="text/markdown",
              description="Customer policies: shipping, returns, subscriptions, discounts, privacy.")
def policies() -> str:
    return store.policies()


@mcp.prompt(title="Draft a reply to a customer")
def reply_to_customer(order_no: str, customer_message: str) -> str:
    """Look up the order and policies, then draft a short, friendly email reply."""
    return (
        f"A customer wrote about order {order_no}:\n\n\"{customer_message}\"\n\n"
        "1. Call get_order for that order and read the store://policies resource.\n"
        "2. Draft a warm reply of at most 6 sentences, based only on the order data and the policies.\n"
        "3. Do not promise refunds or replacements the policy doesn't allow; say what happens next.\n"
        "4. Under the draft, list anything I (the owner) need to do, and offer a note for add_order_note."
    )


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
