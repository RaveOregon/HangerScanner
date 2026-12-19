"""Headless Edge close-ups of every layout H proxy on a saved playback run.

    .venv/Scripts/python prototype/experiments/edge_proxies.py http://127.0.0.1:8765 prototype/outputs/playback_demo_h_near prototype/outputs/viewer_h/check 26
Needs a static server on the repo root. Uses the window.__view test hook in the viewer. Writes <prefix>_<n>_<label>.png and <prefix>.json.
"""
import asyncio, base64, json, re, subprocess, sys, tempfile, time, urllib.request
import websockets

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9335
KEEP = ("MotionCam", "ground0 (", "ground1 (", "crane0 (", "RTC360", "AT960", "T-Mac", "proxy", "PROXY")


async def main(base, run, prefix, t):
    prof = tempfile.mkdtemp(prefix="edgeprx_")
    p = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                          f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}", "--no-first-run",
                          "--window-size=1100,800", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out = {"run": run, "shots": []}
    try:
        for _ in range(40):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                ws_url = next(x["webSocketDebuggerUrl"] for x in tabs if x["type"] == "page")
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

            await cmd("Page.enable"); await cmd("Runtime.enable")
            await cmd("Page.navigate", url=f"{base}/prototype/viewer/index.html?run=../{run.replace('prototype/', '')}&pb=1")
            await asyncio.sleep(6)
            await ev("document.getElementById('r16Go').click()")
            for _ in range(30):
                await asyncio.sleep(1)
                if await ev("document.body.dataset.r16 || ''"):
                    break
            await ev(f"(()=>{{const s=document.getElementById('r16T'); s.value={t}; s.dispatchEvent(new Event('input'));}})()")
            await ev("(()=>{for (const id of ['colVis','r16Fov','r16Path']) {const c=document.getElementById(id); if(c&&c.checked){c.checked=false; c.dispatchEvent(new Event('change',{bubbles:true}));}}})()")
            await asyncio.sleep(2)
            items = json.loads(await ev("""JSON.stringify(window.__view.r16.mh.items.map((it,i)=>{const b=new (it.root.constructor)(); const p=it.root.getWorldPosition(new (it.root.position.constructor)());
              return {i, label: it.label && it.label.el.textContent, pos: p.toArray()}}))"""))
            out["items"] = items
            for it in items:
                lab = it["label"] or ""
                if not any(k in lab for k in KEEP) or "RANGER" in lab or "base (" in lab:
                    continue
                size = 1.0 if "AT960" in lab or "RTC360" in lab else 0.8
                await ev(f"""(()=>{{const v=window.__view, it=v.r16.mh.items[{it['i']}]; const V=it.root.position.constructor;
                  const bb=[...[0]].length; const c=it.root.getWorldPosition(new V()); v.controls.target.copy(c).add(new V(0,0,{size/2*0.6 if 'AT960' in lab or 'RTC360' in lab else 0}));
                  v.camera.position.copy(c).add(new V({size*0.9},{-size*1.1},{-0.5 if 'crane0 (' in lab else 0.3 if 'ground' in lab else size*0.7})); v.camera.up.set(0,0,1); v.controls.update();}})()""")
                await asyncio.sleep(1.5)
                s = await cmd("Page.captureScreenshot", format="png")
                name = re.sub(r"[^A-Za-z0-9]+", "_", lab)[:40]
                f = f"{prefix}_{it['i']}_{name}.png".replace("check_","check2_") if False else f"{prefix}_{it['i']}_{name}.png"
                open(f, "wb").write(base64.b64decode(s["data"]))
                out["shots"].append({"file": f, "label": lab, "pos": it["pos"]})
    finally:
        p.kill()
    json.dump(out, open(f"{prefix}.json", "w"), indent=1)
    for s in out["shots"]:
        print(s["file"], s["label"], [round(x, 2) for x in s["pos"]])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]))