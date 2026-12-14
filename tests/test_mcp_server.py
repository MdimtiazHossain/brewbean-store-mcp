"""End-to-end: start the real server over stdio, like Claude Desktop does, and call it."""
import json
import os
import shutil
import sys
from pathlib import Path

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]


def text_of(result):
    return "".join(c.text for c in result.content if getattr(c, "type", "") == "text")


@pytest.fixture
def params(tmp_path):
    for f in (ROOT / "data").iterdir():
        shutil.copy(f, tmp_path / f.name)
    env = {**os.environ, "BREWBEAN_DATA": str(tmp_path), "BREWBEAN_TODAY": "2026-12-15",
           "PYTHONPATH": str(ROOT / "src")}
    return StdioServerParameters(command=sys.executable, args=["-m", "brewbean_mcp.server"], env=env)


def test_server_over_stdio(params):
    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as s:
                await s.initialize()
                tools = {t.name: t for t in (await s.list_tools()).tools}
                assert set(tools) == {"search_products", "stock_report", "get_order", "find_orders",
                                      "orders_needing_attention", "sales_summary", "list_tickets",
                                      "add_order_note"}
                assert tools["get_order"].annotations.read_only_hint is True
                assert tools["add_order_note"].annotations.read_only_hint is False

                r = await s.call_tool("orders_needing_attention", {})
                assert "1008" in text_of(r) and "customs" in text_of(r)

                r = await s.call_tool("add_order_note", {"order_no": "1018", "note": "Called USPS"})
                assert "2026-12-15: Called USPS" in text_of(r)

                res = await s.read_resource("store://policies")
                assert "Love It Guarantee" in res.contents[0].text

                p = await s.get_prompt("reply_to_customer", {"order_no": "1004", "customer_message": "Where is it?"})
                assert "get_order" in p.messages[0].content.text
    anyio.run(run)
