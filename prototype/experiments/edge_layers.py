"""Headless Edge layer check: screenshots at several playback times and with single layers off.

    .venv/Scripts/python prototype/experiments/edge_layers.py http://127.0.0.1:8765 prototype/outputs/playback_demo prototype/outputs/viewer_check/demo 5,26,50
Needs a static server on the repo root. Writes <prefix>_t<sec>.png, <prefix>_off_<layer>.png and <prefix>.json.
"""
import asyncio, base64, json, subprocess, sys, tempfile, time, urllib.request
import websockets

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9334
LAYERS = {"models": "r16Go-models", "paths": "r16Path", "fov": "r16Fov", "fiducials": "r16Fid", "heatmap": "hmVis", "collisions": "colVis"}


async def main(base, run, prefix, times):
    prof = tempfile.mkdtemp(prefix="edgelay_")
    p = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                          f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}", "--no-first-run",
                          "--window-size=1400,1000", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out = {"run": run, "shots": []}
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

            async def shot(name, extra=None):
                s = await cmd("Page.captureScreenshot", format="png")
                f = f"{prefix}_{name}.png"
                open(f, "wb").write(base64.b64decode(s["data"]))
                info = await ev("JSON.stringify({stats:document.getElementById('r16Stats').textContent.slice(0,900),"
                                "msg:document.getElementById('msg').textContent,col:document.getElementById('sCol').textContent,"
                                "hm:document.getElementById('hmInfo').textContent,t:document.getElementById('r16T').value})")
                out["shots"].append({"file": f, "name": name, **json.loads(info)})

            await cmd("Page.enable"); await cmd("Runtime.enable")
            await cmd("Page.navigate", url=f"{base}/prototype/viewer/index.html?run=../{run.replace('prototype/', '')}&pb=1")
            for _ in range(60):
                await asyncio.sleep(1)
                if await ev("document.body.dataset.heatmap ? 1 : 0") or "playback_demo" in run and await ev("document.getElementById('sCap').textContent!=='-'?1:0"):
                    break
            await ev("document.getElementById('r16Go').click()")
            for _ in range(30):
                await asyncio.sleep(1)
                if await ev("document.body.dataset.r16 || ''"):
                    break
            await asyncio.sleep(2)
            out["dataset"] = await ev("JSON.stringify({...document.body.dataset})")

            async def seek(t):
                await ev(f"(()=>{{const s=document.getElementById('r16T'); s.value={t}; s.dispatchEvent(new Event('input'));}})()")
                await asyncio.sleep(2)
            for t in times:
                await seek(t)
                await shot(f"t{t}")
            mid = times[len(times) // 2]
            await seek(mid)
            for name, cid in LAYERS.items():
                if cid.endswith("-models"):
                    cid = "mVis"
                tog = f"(()=>{{const c=document.getElementById('{cid}'); if(!c) return 'missing'; c.checked=!c.checked; c.dispatchEvent(new Event('change',{{bubbles:true}})); return 'ok'}})()"
                r = await ev(tog)
                await asyncio.sleep(1)
                await shot(f"off_{name}" + ("" if r == "ok" else "_MISSING"))
                await ev(tog)
                await asyncio.sleep(1)
    finally:
        p.terminate()
        try:
            p.wait(10)
        except Exception:
            p.kill()
    json.dump(out, open(prefix + ".json", "w"), indent=1)
    print(json.dumps([{k: s[k] for k in ("name", "t", "col")} for s in out["shots"]]))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3], [float(x) for x in sys.argv[4].split(",")]))
