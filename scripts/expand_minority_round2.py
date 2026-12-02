"""
TexCycle Round 2 Targeted Collector for 4 Minority Classes
==========================================================
Targets `kain_kecil`, `limbah_cair`, `sludge`, and `majun` using both
Wikimedia Commons Categories and Openverse with refined queries that avoid
car clubs, restaurants, and portraits.
"""

from __future__ import annotations

import csv
import hashlib
import io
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
STAGING_R1 = ROOT / "dataset_staging"
STAGING_R2 = ROOT / "dataset_staging_r2"
META_DIR = STAGING_R2 / "metadata"

HEADERS = {
    "User-Agent": "TexCycleDatasetExpanderR2/2.3 (https://github.com/Hansooyoung/TexCycle)"
}

WIKI_CATS: dict[str, list[str]] = {
    "kain_kecil": [
        "Category:Textile_fibers",
        "Category:Fabric_scraps",
        "Category:Scrap_textiles",
        "Category:Textile_recycling",
        "Category:Cotton_fibers",
    ],
    "limbah_cair": [
        "Category:Dyeing_vats",
        "Category:Textile_dyeing",
        "Category:Industrial_wastewater",
        "Category:Water_pollution_by_country",
        "Category:Wastewater_treatment_basins",
    ],
    "sludge": [
        "Category:Sludge_drying_beds",
        "Category:Sewage_sludge",
        "Category:Biosolids",
        "Category:Wastewater_sludge",
    ],
    "majun": [
        "Category:Wiping_cloths",
        "Category:Dishcloths",
        "Category:Dustcloths",
        "Category:Shop_towels",
    ],
}

OPENVERSE_QUERIES: dict[str, list[str]] = {
    "kain_kecil": [
        "quilting fabric scraps pile",
        "cotton fabric remnants",
        "cut fabric pieces sewing",
        "textile offcuts",
        "patchwork scraps",
    ],
    "limbah_cair": [
        "indigo dye vat",
        "fabric dyeing vat",
        "wastewater lagoon",
        "polluted canal water",
        "sewage treatment basin",
    ],
    "sludge": [
        "sewage sludge drying",
        "dewatered biosolids",
        "sludge cake wastewater",
        "industrial mud sludge",
        "wastewater sediment",
    ],
    "majun": [
        "paint rag",
        "dirty towel",
        "stained cloth",
        "oil stain fabric",
        "dirty dishcloth",
        "workshop rag",
        "grease stain cloth",
    ],
}

NEGATIVES = {
    "breakfast club", "classic car", "car show", "automobile", "sedan", "coupe",
    "racing", "motor", "ramen", "curry", "sushi", "oshibori", "restaurant",
    "lunch", "dinner", "cake", "bread", "coffee", "portrait", "headshot",
    "selfie", "politician", "speaker", "conference", "meeting", "boat", "ship",
    "diagram", "chart", "map", "logo", "cartoon", "painting", "drawing", "doll",
    "statue", "church", "cathedral", "cow", "milk", "farm", "corn", "fish",
    "microscope", "micrograph", "sem ", "x-ray",
}

MIN_DIM = 320
MAX_DIM = 800
MIN_SHARPNESS = 11.0


def load_seen_hashes() -> set[str]:
    hashes: set[str] = set()
    for d in (VERIFIED_DIR, STAGING_R1):
        if not d.exists():
            continue
        for p in d.rglob("*.jpg"):
            if "metadata" in p.parts:
                continue
            hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())
    return hashes


def fetch_wiki_cat(cat: str, limit: int = 30) -> list[dict[str, Any]]:
    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "generator": "categorymembers",
                "gcmtitle": cat,
                "gcmtype": "file",
                "gcmlimit": str(limit),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": "800",
            },
            headers=HEADERS,
            timeout=15,
        )
        if r.status_code != 200:
            return []
        pages = r.json().get("query", {}).get("pages", {})
    except Exception:
        return []

    out: list[dict[str, Any]] = []
    for p in pages.values():
        infos = p.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        if (info.get("mime") or "").lower() not in ("image/jpeg", "image/png"):
            continue
        title = p.get("title", "").replace("File:", "")
        ext = info.get("extmetadata") or {}
        desc = re.sub(r"<[^>]+>", " ", ext.get("ImageDescription", {}).get("value", "")).strip()
        lic = ext.get("LicenseShortName", {}).get("value", "")
        if not lic or any(b in lic.lower() for b in ("fair use", "non-free", "copyrighted", "-nc")):
            continue
        if any(n in f"{title} {desc}".lower() for n in NEGATIVES):
            continue
        u = info.get("thumburl") or info.get("url")
        if u:
            out.append({
                "title": title,
                "description": (desc or title)[:220],
                "license": lic,
                "source": f"Wikimedia ({cat})",
                "source_url": info.get("descriptionurl") or u,
                "download_url": u,
            })
    return out


def fetch_openverse(q: str, limit: int = 20) -> list[dict[str, Any]]:
    try:
        r = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": q, "category": "photograph", "page_size": str(limit)},
            headers=HEADERS,
            timeout=15,
        )
        if r.status_code != 200:
            return []
        results = r.json().get("results", [])
    except Exception:
        return []

    out: list[dict[str, Any]] = []
    for it in results:
        lic = (it.get("license") or "").lower()
        if lic not in ("by", "by-sa", "cc0", "pdm"):
            continue
        title = (it.get("title") or "").strip()
        tags = ", ".join(t.get("name", "") for t in (it.get("tags") or []) if isinstance(t, dict))
        if any(n in f"{title} {tags}".lower() for n in NEGATIVES):
            continue
        u = it.get("thumbnail") or it.get("url")
        if u:
            out.append({
                "title": title or q,
                "description": f"{title} | {tags}"[:220],
                "license": f"{lic} {it.get('license_version', '')}".strip().upper(),
                "source": f"Openverse ({it.get('source', 'web')})",
                "source_url": it.get("foreign_landing_url") or u,
                "download_url": u,
            })
    return out


def download_validate(item: dict[str, Any]) -> tuple[bytes, int, int, float, str] | None:
    try:
        r = requests.get(item["download_url"], headers=HEADERS, timeout=12)
        if r.status_code != 200 or len(r.content) < 10_000:
            return None
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        w, h = im.size
        if w < MIN_DIM or h < MIN_DIM:
            return None
        ratio = w / max(h, 1)
        if ratio < 0.48 or ratio > 2.1:
            return None
        gray = im.convert("L")
        lum = ImageStat.Stat(gray).mean[0]
        if lum < 20 or lum > 242:
            return None
        sharp = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).stddev[0]
        if sharp < MIN_SHARPNESS:
            return None
        if max(w, h) > MAX_DIM:
            im.thumbnail((MAX_DIM, MAX_DIM), Image.Resampling.LANCZOS)
            w, h = im.size
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=90, optimize=True)
        data = buf.getvalue()
        return data, w, h, round(sharp, 2), hashlib.sha256(data).hexdigest()
    except Exception:
        return None


def make_sheets(cls: str, recs: list[dict[str, Any]]) -> int:
    per = 24
    cols = 6
    cell = 160
    pages = math.ceil(len(recs) / per)
    for pg in range(pages):
        chunk = recs[pg * per : (pg + 1) * per]
        rows_n = max(1, math.ceil(len(chunk) / cols))
        sheet = Image.new("RGB", (cols * cell, rows_n * cell), (245, 245, 245))
        draw = ImageDraw.Draw(sheet)
        for i, rec in enumerate(chunk):
            p = STAGING_R2 / cls / rec["filename"]
            if not p.exists():
                continue
            im = Image.open(p).convert("RGB")
            im.thumbnail((cell - 8, cell - 24))
            x = (i % cols) * cell + 4
            y = (i // cols) * cell + 4
            sheet.paste(im, (x, y))
            draw.text((x, y + cell - 20), rec["filename"].replace(cls + "_", ""), fill=(15, 15, 15))
        sheet.save(META_DIR / f"r2_{cls}_{pg + 1}.jpg", quality=82)
    return pages


def main() -> None:
    META_DIR.mkdir(parents=True, exist_ok=True)
    seen_hashes = load_seen_hashes()
    all_recs: list[dict[str, Any]] = []

    for cls in ("kain_kecil", "limbah_cair", "sludge", "majun"):
        (STAGING_R2 / cls).mkdir(parents=True, exist_ok=True)
        cands: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for cat in WIKI_CATS[cls]:
            for h in fetch_wiki_cat(cat, 30):
                if h["download_url"] not in seen_urls:
                    seen_urls.add(h["download_url"])
                    cands.append(h)
            time.sleep(0.2)
        for q in OPENVERSE_QUERIES[cls]:
            for h in fetch_openverse(q, 20):
                if h["download_url"] not in seen_urls:
                    seen_urls.add(h["download_url"])
                    cands.append(h)
            time.sleep(0.3)

        saved: list[dict[str, Any]] = []
        idx = 0
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(download_validate, c): c for c in cands}
            for fut in as_completed(futs):
                if len(saved) >= 48:
                    break
                it = futs[fut]
                res = fut.result()
                if not res:
                    continue
                data, w, h, sharp, sha = res
                if sha in seen_hashes:
                    continue
                seen_hashes.add(sha)
                idx += 1
                fname = f"{cls}_r2_{idx:03d}.jpg"
                (STAGING_R2 / cls / fname).write_bytes(data)
                saved.append({
                    "class": cls,
                    "filename": fname,
                    "source": it["source"],
                    "license": it["license"],
                    "description": it["description"],
                    "source_url": it["source_url"],
                    "width": w,
                    "height": h,
                    "sharpness": sharp,
                    "sha256": sha[:16],
                })
        n_sheets = make_sheets(cls, saved)
        print(f"[{cls:12s}] cands={len(cands):3d} -> r2_staged={len(saved):3d} | sheets={n_sheets}", flush=True)
        all_recs.extend(saved)

    if all_recs:
        with (META_DIR / "r2_manifest.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(all_recs[0].keys()))
            w.writeheader()
            w.writerows(all_recs)
    print(f"DONE Round 2! Total staged: {len(all_recs)}")


if __name__ == "__main__":
    main()
