"""Take screenshots and check for console errors and horizontal overflow. Needs Playwright + Chrome (not required for the site or tests)."""
import sys, threading, http.server, socketserver, functools
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
OUT = DOCS / "screenshots"
OUT.mkdir(exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k):
        pass


H = functools.partial(Quiet, directory=str(DOCS))
srv = socketserver.TCPServer(("127.0.0.1", 8731), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
pages = ["index.html", "en.html", "zh.html", "field-check.html"]
problems = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for tag, vp in (("desktop", dict(width=1440, height=900)), ("mobile", dict(width=390, height=844))):
        ctx = b.new_context(viewport=vp, device_scale_factor=1)
        for pg in pages:
            page = ctx.new_page()
            errs = []
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(f"http://127.0.0.1:8731/{pg}")
            page.wait_for_load_state("networkidle")
            ow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if ow > 1:
                problems.append(f"{tag} {pg}: horizontal overflow {ow}px")
            if errs:
                problems.append(f"{tag} {pg}: console errors {errs}")
            name = pg.replace(".html", "")
            page.screenshot(path=str(OUT / f"{name}-{tag}-top.png"))
            if pg == "index.html":
                page.locator("#fig-contract").scroll_into_view_if_needed()
                for cid in ("contract", "revisions", "compound", "spot", "share", "hbm", "margin", "idc", "cxmt"):
                    page.locator(f"#fig-{cid}").screenshot(path=str(OUT / f"chart-{cid}-{tag}.png"))
                page.locator("table.scen").screenshot(path=str(OUT / f"table-scenarios-{tag}.png"))
                page.locator("table.chain").screenshot(path=str(OUT / f"table-chain-{tag}.png"))
                if tag == "desktop":
                    page.locator("#fig-contract .mark").nth(3).hover()
                    page.wait_for_timeout(150)
                    page.locator("#fig-contract").screenshot(path=str(OUT / "chart-contract-hover.png"))
                    page.screenshot(path=str(OUT / "index-desktop-full.png"), full_page=True)
                else:
                    page.screenshot(path=str(OUT / "index-mobile-full.png"), full_page=True)
            page.close()
        ctx.close()
    # print preview PDF of zh page and field check
    ctx = b.new_context()
    for pg in ("zh.html", "field-check.html"):
        page = ctx.new_page()
        page.goto(f"http://127.0.0.1:8731/{pg}")
        page.pdf(path=str(OUT / (pg.replace(".html", "") + ".pdf")), format="A4")
        page.close()
    b.close()
srv.shutdown()
print("problems:", problems or "none")
sys.exit(1 if problems else 0)
