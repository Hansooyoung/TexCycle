"""
TexCycle Openverse Multi-Source Candidate Collector (Phase 2)
=============================================================
Targets the 5 underrepresented classes (`benang`, `kain_kecil`, `limbah_cair`,
`sludge`, `majun`) using Openverse API (Flickr CC, Rawpixel CC0, Wikimedia,
WordPress Photo Directory) with `category=photograph`.

Outputs clean candidates into `dataset_staging/<class>/` along with paginated
24-tile contact sheets (`sheet_<class>_1.jpg`, ...) for 100% visual verification
before merging into `dataset_texcycle_verified/`.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parent.parent
VERIFIED_DIR = ROOT / "dataset_texcycle_verified"
STAGING_DIR = ROOT / "dataset_staging"
META_DIR = STAGING_DIR / "metadata"

HEADERS = {
    "User-Agent": "TexCycleDatasetExpander/2.2 (https://github.com/Hansooyoung/TexCycle; academic research)"
}

CLASS_QUERIES: dict[str, list[str]] = {
    "kain_kecil": [
        "fabric scraps",
        "cloth scraps",
        "textile scraps",
        "sewing scraps",
        "shredded fabric",
        "quilting scraps",
        "textile waste",
    ],
    "benang": [
        "sewing thread spools",
        "thread spools",
        "yarn spools",
        "embroidery thread",
        "sewing bobbins",
        "yarn cones",
        "colored yarn",
    ],
    "limbah_cair": [
        "wastewater discharge",
        "industrial wastewater",
        "effluent water",
        "polluted wastewater",
        "sewage effluent",
        "fabric dye vat",
        "indigo dye bath",
        "chemical wastewater",
    ],
    "sludge": [
        "wastewater sludge",
        "sewage sludge",
        "sludge drying",
        "biosolids sludge",
        "mud sludge waste",
        "dewatered sludge",
    ],
    "majun": [
        "oily rags",
        "dirty rags",
        "shop rags",
        "greasy rag",
        "stained rag cloth",
        "workshop rags",
        "mechanic rag",
        "used cleaning rags",
    ],
}

NEGATIVE_KEYWORDS = {
    "diagram", "chart", "graph", "map", "logo", "icon", "flag", "stamp",
    "poster", "flyer", "book", "newspaper", "letter", "screenshot", "cartoon",
    "comic", "painting", "watercolor", "engraving", "drawing", "sketch",
    "illustration", "portrait", "selfie", "statue", "sculpture", "church",
    "cathedral", "mosque", "temple", "castle", "skyscraper", "sunset",
    "sunrise", "beach", "mountain", "forest", "flower", "dog", "cat", "bird",
    "food", "ramen", "curry", "soup", "cake", "pizza", "doll", "toy",
    "guitar", "piano", "car ", "motorcycle", "airplane", "train", "wedding",
    "concert", "festival", "graffiti", "mural", "sign", "billboard",
}

TARGET_CANDIDATES_PER_CLASS = 60
MIN_DIM = 320
MAX_DIM = 800
MIN_SHARPNESS = 11.0


def load_existing_hashes() -> set[str]:
    hashes: set[str] = set()
    if not VERIFIED_DIR.exists():
        return hashes
    for p in VERIFIED_DIR.rglob("*.jpg"):
        if "metadata" in p.parts:
            continue
        hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())
    return hashes


def search_openverse(query: str, page_size: int = 20) -> list[dict[str, Any]]:
    url = "https://api.openverse.org/v1/images/"
    params = {
        "q": query,
        "category": "photograph",
        "page_size": str(page_size),
    }
    try:
        r = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return []
        data = r.json()
    except Exception:
        return []

    out: list[dict[str, Any]] = []
    for item in data.get("results", []):
        lic = (item.get("license") or "").lower()
        if not lic or "nc" in lic or "nd" in lic:
            # Prefer reusable open licenses (cc0, pdm, by, by-sa)
            if lic not in ("by", "by-sa", "cc0", "pdm"):
                continue

        title = (item.get("title") or "").strip()
        tags = [t.get("name", "") for t in (item.get("tags") or []) if isinstance(t, dict)]
        tags_str = ", ".join(tags[:12])
        combined = f"{title} {tags_str}".lower()

        # Skip unlabeled generic filenames without tags
        generic = bool(re.match(r"^(img|dsc|pxl|photo|image|p\d+)[_\-\s]?\d+", title.lower()))
        if (not title or generic) and len(tags) < 2:
            continue

        if any(neg in combined for neg in NEGATIVE_KEYWORDS):
            continue

        w = int(item.get("width") or 0)
        h = int(item.get("height") or 0)
        if w and h:
            if w < MIN_DIM or h < MIN_DIM:
                continue
            ratio = w / max(h, 1)
            if ratio < 0.48 or ratio > 2.1:
                continue

        dl_url = item.get("thumbnail") or item.get("url")
        if not dl_url:
            continue

        out.append(
            {
                "title": title or tags_str[:80],
                "tags": tags_str[:200],
                "license": f"{lic} {item.get('license_version', '')}".strip().upper(),
                "creator": (item.get("creator") or "")[:100],
                "source": item.get("source") or "openverse",
                "source_url": item.get("foreign_landing_url") or item.get("url") or "",
                "download_url": dl_url,
                "fallback_url": item.get("url") or "",
                "query": query,
            }
        )
    return out


def download_and_validate(
    item: dict[str, Any],
) -> tuple[bytes, int, int, float, str] | None:
    for u in (item["download_url"], item["fallback_url"]):
        if not u:
            continue
        try:
            r = requests.get(u, headers=HEADERS, timeout=12)
            if r.status_code != 200 or len(r.content) < 10_000:
                continue
            im = Image.open(io.BytesIO(r.content)).convert("RGB")
            w, h = im.size
            if w < MIN_DIM or h < MIN_DIM:
                continue
            ratio = w / max(h, 1)
            if ratio < 0.48 or ratio > 2.1:
                continue

            gray = im.convert("L")
            mean_lum = ImageStat.Stat(gray).mean[0]
            if mean_lum < 20 or mean_lum > 242:
                continue
            sharpness = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).stddev[0]
            if sharpness < MIN_SHARPNESS:
                continue

            if max(w, h) > MAX_DIM:
                im.thumbnail((MAX_DIM, MAX_DIM), Image.Resampling.LANCZOS)
                w, h = im.size

            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=90, optimize=True)
            data = buf.getvalue()
            sha = hashlib.sha256(data).hexdigest()
            return data, w, h, round(sharpness, 2), sha
        except Exception:
            continue
    return None


def build_contact_sheets(cls: str, records: list[dict[str, Any]]) -> list[str]:
    sheet_paths: list[str] = []
    per_sheet = 24
    cols = 6
    cell = 160
    for page in range(math.ceil(len(records) / per_sheet)):
        chunk = records[page * per_sheet : (page + 1) * per_sheet]
        rows_n = max(1, math.ceil(len(chunk) / cols))
        sheet = Image.new("RGB", (cols * cell, rows_n * cell), (245, 245, 245))
        draw = ImageDraw.Draw(sheet)
        for i, rec in enumerate(chunk):
            p = STAGING_DIR / cls / rec["filename"]
            if not p.exists():
                continue
            im = Image.open(p).convert("RGB")
            im.thumbnail((cell - 8, cell - 24))
            x = (i % cols) * cell + 4
            y = (i // cols) * cell + 4
            sheet.paste(im, (x, y))
            draw.text((x, y + cell - 20), rec["filename"].replace(cls + "_", ""), fill=(15, 15, 15))
        out_path = META_DIR / f"sheet_{cls}_{page + 1}.jpg"
        sheet.save(out_path, quality=82)
        sheet_paths.append(str(out_path))
    return sheet_paths


def collect_class(cls: str, seen_hashes: set[str]) -> list[dict[str, Any]]:
    cls_dir = STAGING_DIR / cls
    cls_dir.mkdir(parents=True, exist_ok=True)

    candidates: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for q in CLASS_QUERIES[cls]:
        for hit in search_openverse(q, page_size=20):
            if hit["download_url"] not in seen_urls:
                seen_urls.add(hit["download_url"])
                candidates.append(hit)
        time.sleep(0.35)

    saved: list[dict[str, Any]] = []
    idx = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(download_and_validate, c): c for c in candidates}
        for fut in as_completed(futures):
            if len(saved) >= TARGET_CANDIDATES_PER_CLASS:
                break
            item = futures[fut]
            res = fut.result()
            if res is None:
                continue
            data, w, h, sharpness, sha = res
            if sha in seen_hashes:
                continue
            seen_hashes.add(sha)

            idx += 1
            fname = f"{cls}_c{idx:03d}.jpg"
            (cls_dir / fname).write_bytes(data)
            saved.append(
                {
                    "class": cls,
                    "filename": fname,
                    "source": f"Openverse ({item['source']})",
                    "license": item["license"],
                    "description": f"{item['title']} | {item['tags']}"[:220],
                    "source_url": item["source_url"],
                    "width": w,
                    "height": h,
                    "sharpness": sharpness,
                    "sha256": sha[:16],
                }
            )

    sheets = build_contact_sheets(cls, saved)
    print(
        f"[{cls:12s}] api_candidates={len(candidates):3d} -> staged={len(saved):3d} | sheets={len(sheets)}",
        flush=True,
    )
    return saved


def main() -> None:
    META_DIR.mkdir(parents=True, exist_ok=True)
    seen_hashes = load_existing_hashes()
    print(f"Loaded {len(seen_hashes)} existing verified image hashes for dedup.", flush=True)

    all_staged: list[dict[str, Any]] = []
    for cls in CLASS_QUERIES:
        all_staged.extend(collect_class(cls, seen_hashes))

    if all_staged:
        mpath = META_DIR / "staging_manifest.csv"
        with mpath.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_staged[0].keys()))
            writer.writeheader()
            writer.writerows(all_staged)

    print(f"\nDONE! Total staged candidates for visual audit: {len(all_staged)}")


if __name__ == "__main__":
    main()
