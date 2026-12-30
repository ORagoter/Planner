# Planner — v5.3 Winter Diagnostics

The current project files are in the repository root:

- `index.html` — winter-themed planner with animated snowfall, always-visible MCP diagnostics, and hypermarket-first store selection.
- `lenta_proxy.py` — local same-origin proxy for the official Lenta MCP endpoint.
- `start_lenta_proxy.bat` — Windows launcher that calls the verified `python` command.
- `README.md` — this guide.
- `Планировщик_праздника_Пермь_v3.html` — preserved original version.

## Windows launch

1. Download the repository (Code → Download ZIP) or download the files in the root.
2. Keep `index.html`, `lenta_proxy.py`, and `start_lenta_proxy.bat` in the same folder.
3. Confirm `python --version` works and reports Python 3.8 or newer.
4. Run `start_lenta_proxy.bat`, or start manually in PowerShell with `python lenta_proxy.py`.
5. Open `http://127.0.0.1:8765/`.
6. The local health check is `http://127.0.0.1:8765/health`.

The BAT file is ASCII-only to avoid Windows console code-page parsing issues. It invokes `python` directly and leaves the console open after exit. The proxy binds to `127.0.0.1`, so it runs only on this PC and is not exposed to other devices on the Wi-Fi network.

## Important: health check vs. MCP check

`/health` confirms only that the local Python server is running. It does not test the Internet connection to Lenta MCP, tool discovery, store selection, or product results.

Below the price-update area, the planner now shows a permanently visible **MCP diagnostics** panel. Click **Check MCP and download JSON**. It performs:
- local proxy health check;
- MCP initialize and tools/list;
- store resolver call and hypermarket-first selection;
- one product-search probe using the first active non-restricted basket item.

The check does not apply or change any price in the estimate. It downloads `lenta-mcp-diagnostics.json`. Attach that file to the conversation to diagnose a failed product parse. The diagnostic redacts the full delivery address.

## Store choice for a large basket

The resolver may return hubs for several formats. The planner now prefers a **hyper** hub for a large combined basket, choosing the closest one when more than one hyper hub is returned. A **super** hub is only a fallback if no hyper hub is returned. Other food hubs are a last fallback and are identified as such in diagnostics.

The official Lenta Tech description explains that `storefront_resolve_store` returns the available format hubs for the agent to choose; the hyper format has the larger assortment, while super is designed for a smaller assortment and faster delivery. Selecting a hyper hub improves the chance that one store can assemble a large basket, but it does not guarantee every product is in stock. The planner still checks products against the selected store ID when the MCP search schema supports that parameter.

## Price geography

Prices are eligible for application only when the response confirms the selected store, the delivery address, or Perm as the city. Results explicitly tied to another city or with unknown geography remain blocked from being applied. Check the final price, loyalty-card discount, pack size, availability, delivery slot, and delivery fee in Lenta checkout.

## Notes

- Do not open `index.html` with a double click if you need price refresh; use the local proxy.
- The estimate is saved in browser localStorage. Use JSON export/import to move it between browsers.
- GitHub Pages serves static HTML only and cannot run the Python proxy.
