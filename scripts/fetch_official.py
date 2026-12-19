"""Download public challenge assets through the participant gate.

Set HSC_ID and HSC_EMAIL in the environment. This script never starts the
48-hour window and never writes credentials or session tokens to disk.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import urllib.parse
import urllib.request

BASE = "https://gmr-hack-26.vercel.app"
VERIFY_ENDPOINT = (
    "https://script.google.com/macros/s/"
    "AKfycbz4N1Yl57apvj8VaEFPuiPvwqeIrmbfjT0my5JFw8CbeQGclXzvDgQmZde5418YQuzmlw/exec"
)
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "official"


def fetch(url: str, token: str | None = None) -> tuple[bytes, dict[str, str]]:
    headers = {"User-Agent": "HangerScan-Homework/1.0"}
    if token:
        headers["Cookie"] = f"hsc_gate={token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read(), dict(response.headers)


def verify() -> str:
    participant_id = os.environ.get("HSC_ID")
    email = os.environ.get("HSC_EMAIL")
    if not participant_id or not email:
        raise SystemExit("Set HSC_ID and HSC_EMAIL first.")
    query = urllib.parse.urlencode(
        {"action": "verify", "id": participant_id, "email": email}
    )
    body, _ = fetch(f"{VERIFY_ENDPOINT}?{query}")
    result = json.loads(body)
    print(f"Verified: {result.get('ok')}; deadline: {result.get('deadline')}")
    if not result.get("ok") or not result.get("token"):
        raise SystemExit(f"Access failed: {result.get('error', 'unknown')}")
    return result["token"]


def main() -> int:
    token = verify()
    body, _ = fetch(BASE + "/", token)
    html = body.decode("utf-8", "replace")
    if "data-gate-shell" in html:
        raise SystemExit("The gate cookie was not accepted.")

    links = sorted(set(re.findall(r"""(?:href|src)=["']([^"']+)["']""", html)))
    print("Site links:")
    for link in links:
        if not link.startswith(("http://", "https://", "#", "mailto:", "data:")):
            print(" ", link)

    pages = {"/"}
    for link in links:
        if link.startswith("/") and not Path(link).suffix:
            pages.add(link)

    downloads: dict[str, str] = {}
    for page in sorted(pages):
        page_body, _ = fetch(BASE + page, token)
        page_html = page_body.decode("utf-8", "replace")
        if page == "/sample-submission":
            manifest_body, _ = fetch(BASE + "/sample/manifest.json", token)
            manifest = json.loads(manifest_body)
            asset_names = [
                manifest["scene"]["aircraft_stl"],
                manifest.get("downloads", {}).get("ply"),
            ]
            for asset_name in filter(None, asset_names):
                url = urllib.parse.urljoin(BASE + "/sample/", asset_name)
                downloads[url] = page
        for link in re.findall(r"""(?:href|src)=["']([^"']+)["']""", page_html):
            path = urllib.parse.urlparse(link).path.lower()
            if path.endswith((".stl", ".ply", ".pdf")):
                downloads[urllib.parse.urljoin(BASE + page, link)] = page

    if not downloads:
        print("No direct asset links found.", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for url, page in sorted(downloads.items()):
        name = Path(urllib.parse.urlparse(url).path).name
        destination = OUT_DIR / name
        content, headers = fetch(url, token)
        disposition = headers.get("Content-Disposition", "")
        match = re.search(r'filename="?([^";]+)', disposition)
        if match:
            destination = OUT_DIR / Path(match.group(1)).name
        destination.write_bytes(content)
        print(f"Downloaded {destination.name} ({len(content):,} bytes) from {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
