# Brew & Bean store assistant: an MCP server for Claude

> **For store owners:** ask Claude "what needs my attention today?" and get an answer from your real orders, stock and tickets, not a guess. Read-only by default; the one write action asks you first.
>
> **Tested:** 10 automated tests passing · **Built with:** Python, Model Context Protocol (MCP), Claude Desktop

Ask Claude Desktop (or Claude Code) about your online store in plain English: "Which orders need my attention today?", "What's low in stock?", "How did we do this month?", "Draft a reply to the customer on order 1004". Claude answers from live store data through this MCP server instead of guessing.

Built for the fictional Brew & Bean Coffee Co. demo store (same store as the customer chat agent). 10 automated tests, all passing.

## What the owner can ask

| Ask Claude | Tool it uses |
| --- | --- |
| "Find a low-acid coffee that's in stock" | `search_products` |
| "What's out of stock or running low?" | `stock_report` |
| "Show me order 1004" | `get_order` |
| "All unfulfilled orders" / "What has Olivia ordered?" | `find_orders` |
| "Which orders need attention this morning?" | `orders_needing_attention` |
| "Sales from Dec 1 to Dec 13, and the top sellers" | `sales_summary` |
| "Open support tickets, most urgent first" | `list_tickets` (tickets come from the customer chat agent) |
| "Add a note to 1004: opened USPS claim" | `add_order_note` (the only write tool; Claude must show the note and get a yes first) |
| "Draft a reply for order 1004: 'where is my order?'" | `reply_to_customer` prompt + `store://policies` resource |

`orders_needing_attention` checks the rules an owner would otherwise check by hand: paid but not shipped after 3 business days, no tracking update for 5+ business days, stuck in customs, label created but not picked up, and customer problems that nobody has handled yet. Weekends are skipped.

## Safety choices

- Every read-only tool is marked read-only, so Claude Desktop can run it without asking.
- The single write tool only appends a dated note; it never edits or deletes earlier data, and it writes through a temp file so a crash can't corrupt the orders file.
- The server never sends emails or messages. Claude drafts; the owner sends.

## Install (Windows, about 5 minutes)

1. Install Python 3.11 or newer from python.org (tick "Add python.exe to PATH").
2. In PowerShell:
   ```
   cd D:\MIH\UpWork\portfolio\store-owner-mcp
   python -m pip install -e .
   ```
3. Open Claude Desktop > Settings > Developer > Edit Config, and add this inside the file (keep any servers you already have):
   ```json
   {
     "mcpServers": {
       "brewbean-store": {
         "command": "python",
         "args": ["-m", "brewbean_mcp.server"],
         "env": {
           "BREWBEAN_DATA": "D:\\MIH\\UpWork\\portfolio\\store-owner-mcp\\data",
           "BREWBEAN_TODAY": "2026-12-15"
         }
       }
     }
   }
   ```
   `BREWBEAN_TODAY` freezes the date so the demo data always shows the same late orders. Remove it for a real store.
4. Quit Claude Desktop fully and open it again. Ask: "Which Brew & Bean orders need my attention today?"

Claude Code: `claude mcp add brewbean-store -e BREWBEAN_DATA=<data folder> -- python -m brewbean_mcp.server`

## Tests

```
python -m pip install -e ".[test]"
python -m pytest -q
```

- `tests/test_store.py`: 9 tests for the data rules (business days, late-order rules, sales maths, safe note writing, ticket order).
- `tests/test_mcp_server.py`: starts the real server over stdio like Claude Desktop does, lists the 8 tools, checks the read-only flags, calls a tool, writes a note, reads the policies resource and the reply prompt.

## Using it for a real store

`src/brewbean_mcp/store.py` is the only file that touches data. For a client it becomes a Shopify Admin API or WooCommerce REST client with the same method names; `server.py` and the tools stay the same.

Stack: Python 3.11+, official MCP Python SDK 2.x (`MCPServer`), stdio transport.

---

### Part of the Brew & Bean AI toolkit

Four AI agents built around one demo online store. All data is made up; every score comes from a test set in the repo.

| Project | What it does for a store owner |
| --- | --- |
| [Store support agent](https://github.com/MdimtiazHossain/brewbean-store-support-agent) | Answers customers 24/7, looks up orders safely, hands hard cases to a person |
| [Wholesale lead agent](https://github.com/MdimtiazHossain/brewbean-wholesale-lead-agent) | Sorts wholesale inquiries, prices them, drafts replies you approve |
| [Supplier invoice agent](https://github.com/MdimtiazHossain/brewbean-supplier-invoice-agent) | Reads supplier invoices, catches overcharges and duplicates before you pay |
| [WhatsApp order agent](https://github.com/MdimtiazHossain/brewbean-whatsapp-order-agent) | WhatsApp messages (Banglish too) become confirmed orders, only after the customer says yes |
| [Store assistant for Claude (MCP)](https://github.com/MdimtiazHossain/brewbean-store-mcp) | Ask Claude about orders, stock and sales in plain English |

Want one of these for your store? Contact Imtiaz H. on Upwork or Fiverr.
