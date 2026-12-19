"""Headless Edge check of the run viewer through CDP (needs a static server on the repo root).

    .venv/Scripts/python prototype/experiments/edge_check.py http://127.0.0.1:8765 outputs/run_outputs_check/run shot.png
Prints a JSON dict of what rendered (body data-* flags, region rows, heatmap info, collision text, playback stats).
"""
import asyncio
import json
import subprocess
import sys
import tempfile
import time
import urllib.request

import websockets

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9333


async def main(base, run, shot):
    prof = tempfile.mkdtemp(prefix="edgechk_")
    p = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                          f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}", "--no-first-run",
                          "--window-size=1400,1000", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.5)
        async with websockets.connect(ws_url, max_size=50_000_000) as ws:
            n = 0

            async def cmd(m, **params):
                nonlocal n
                n += 1
                await ws.send(json.dumps({"id": n, "method": m, "params": params}))
                while True:
                    r = json.loads(await ws.recv())
                    if r.get("id") == n:
                        return r.get("result", r)

            async def ev(expr):
                r = await cmd("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
                return r.get("result", {}).get("value")
            await cmd("Page.enable")
            await cmd("Runtime.enable")
            await cmd("Page.navigate", url=f"{base}/prototype/viewer/index.html?run=../{run.replace('prototype/', '')}&pb=1")
            for _ in range(60):
                await asyncio.sleep(1)
                if await ev("document.body.dataset.heatmap && document.body.dataset.regions ? 1 : 0"):
                    break
            await ev("document.getElementById('r16Go').click()")
            for _ in range(30):
                await asyncio.sleep(1)
                if await ev("document.body.dataset.r16 || ''"):
                    break
            await asyncio.sleep(2)
            if len(sys.argv) > 4:  # seek playback to this time (s) and report the stats again
                await ev(f"(()=>{{const s=document.getElementById('r16T'); s.value={float(sys.argv[4])}; s.dispatchEvent(new Event('input'));}})()")
                await asyncio.sleep(2)
            info = await ev("""JSON.stringify({dataset: {...document.body.dataset}, msg: document.getElementById('msg').textContent,
              hmInfo: document.getElementById('hmInfo').textContent,
              regionRows: document.querySelectorAll('#regTable tr').length,
              regionText: document.getElementById('regTable').innerText.slice(0, 400),
              collisions: document.getElementById('sCol').textContent,
              collisionLabels: document.querySelectorAll('body > div[style*="pointer-events"] div').length,
              captured: document.getElementById('sCap').textContent,
              r16Stats: document.getElementById('r16Stats').textContent.slice(0, 500),
              r16Visible: document.getElementById('r16Ctl').style.display})""")
            shotr = await cmd("Page.captureScreenshot", format="png")
            import base64
            open(shot, "wb").write(base64.b64decode(shotr["data"]))
            print(info)
    finally:
        p.terminate()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3]))
