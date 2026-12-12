"""Idempotent, concurrent PDF downloader with a manifest (sha256 + size + etag).

Re-running only fetches missing/changed files, so the nightly refresh job is cheap.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import httpx

from ..config import settings
from .catalog import CatalogEntry

MANIFEST = "manifest.json"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


async def _fetch(client: httpx.AsyncClient, e: CatalogEntry, out: Path, sem: asyncio.Semaphore,
                 manifest: dict, retries: int = 3) -> None:
    dest = out / e.filename
    if dest.exists() and manifest.get(e.filename, {}).get("sha256") == _sha256(dest):
        return
    async with sem:
        for attempt in range(1, retries + 1):
            try:
                r = await client.get(e.url)
                r.raise_for_status()
                if not r.content.startswith(b"%PDF"):
                    raise ValueError("response is not a PDF")
                dest.write_bytes(r.content)
                manifest[e.filename] = {"id": e.id, "url": e.url, "bytes": len(r.content),
                                        "sha256": _sha256(dest), "etag": r.headers.get("etag")}
                print(f"[download] ok   {e.filename} ({len(r.content)//1024} KB)")
                return
            except Exception as exc:  # retry with backoff
                if attempt == retries:
                    print(f"[download] FAIL {e.filename}: {exc}")
                    manifest.setdefault("_failed", []).append(e.filename)
                else:
                    await asyncio.sleep(2 ** attempt)


async def download_all(entries: list[CatalogEntry], out: Path | None = None) -> dict:
    out = out or settings.raw_dir
    out.mkdir(parents=True, exist_ok=True)
    mpath = out / MANIFEST
    manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
    manifest.pop("_failed", None)
    sem = asyncio.Semaphore(settings.download_concurrency)
    headers = {"User-Agent": "Mozilla/5.0 (stwkg research pipeline)"}
    async with httpx.AsyncClient(timeout=settings.http_timeout_s, follow_redirects=True, headers=headers) as c:
        await asyncio.gather(*[_fetch(c, e, out, sem, manifest) for e in entries])
    mpath.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def download(entries: list[CatalogEntry]) -> dict:
    return asyncio.run(download_all(entries))
