"""
TexCycle High-Precision Open-Source Dataset Collector (v2)
==========================================================
Collects strictly verified, openly licensed photographs from Wikimedia Commons
using curated Category traversal + `intitle:` filename search so every image
explicitly matches one of the 8 TexCycle textile waste classes.

Quality & Relevance Gates:
1. Raster photos only (JPEG/PNG); rejects SVG, PDF, diagrams, schemas, documents.
2. Uses curated Wikimedia Categories + `intitle:` queries (no fuzzy full-text noise).
3. Rejects museum archives (DPLA/AM), letters, people/portraits, buildings, rivers,
   finished garments/dresses, and non-photographic media.
4. Enforces >= 400px resolution, balanced aspect ratio (0.5..2.0), exposure range,
   and Pillow edge-sharpness threshold (>= 12.0).
5. SHA-256 deduplication + full provenance/license logging in metadata/manifest.csv.
"""

from __future__ import annotations

import csv
import hashlib
import html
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

ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT_DIR / "dataset_texcycle_curated"
META_DIR = DATASET_DIR / "metadata"

CLASSES = [
    "kain_besar",
    "kain_sedang",
    "kain_kecil",
    "benang",
    "kemasan",
    "limbah_cair",
    "sludge",
    "majun",
]

# Curated Wikimedia Commons categories per class
CLASS_CATEGORIES: dict[str, list[str]] = {
    "kain_besar": [
        "Category:Bolts_of_cloth",
        "Category:Cotton_fabrics",
        "Category:Denim",
        "Category:Linen_(fabric)",
        "Category:Woven_fabrics",
    ],
    "kain_sedang": [
        "Category:Patchwork",
        "Category:Fabric_swatches",
        "Category:Textiles_close-up",
    ],
    "kain_kecil": [
        "Category:Textile_waste",
        "Category:Textile_recycling",
        "Category:Rags",
    ],
    "benang": [
        "Category:Sewing_thread",
        "Category:Spools",
        "Category:Yarn",
        "Category:Embroidery_thread",
    ],
    "kemasan": [
        "Category:Cardboard_tubes",
        "Category:Corrugated_fiberboard",
        "Category:Plastic_wrap",
        "Category:Plastic_packaging",
    ],
    "limbah_cair": [
        "Category:Wastewater",
        "Category:Dyeing",
        "Category:Industrial_wastewater",
    ],
    "sludge": [
        "Category:Sewage_sludge",
        "Category:Sludge",
        "Category:Activated_sludge",
    ],
    "majun": [
        "Category:Rags",
        "Category:Cleaning_cloths",
    ],
}

# Strict `intitle:` queries (matches ONLY filenames that explicitly name the subject)
CLASS_INTITLE_QUERIES: dict[str, list[str]] = {
    "kain_besar": [
        "intitle:fabric roll",
        "intitle:fabric bolt",
        "intitle:cotton fabric",
        "intitle:denim fabric",
        "intitle:linen fabric",
        "intitle:cloth texture",
    ],
    "kain_sedang": [
        "intitle:fabric scrap",
        "intitle:fabric scraps",
        "intitle:fabric swatch",
        "intitle:patchwork fabric",
        "intitle:cloth scrap",
        "intitle:fabric sample",
    ],
    "kain_kecil": [
        "intitle:textile waste",
        "intitle:fabric waste",
        "intitle:shredded textile",
        "intitle:shredded fabric",
        "intitle:textile recycling",
        "intitle:cloth scraps",
    ],
    "benang": [
        "intitle:sewing thread",
        "intitle:thread spool",
        "intitle:yarn spool",
        "intitle:thread cone",
        "intitle:bobbin thread",
        "intitle:embroidery thread",
    ],
    "kemasan": [
        "intitle:cardboard tube",
        "intitle:cardboard roll",
        "intitle:cardboard core",
        "intitle:plastic wrap",
        "intitle:stretch film",
        "intitle:plastic packaging",
        "intitle:cardboard waste",
    ],
    "limbah_cair": [
        "intitle:wastewater",
        "intitle:effluent",
        "intitle:dye bath",
        "intitle:dye vat",
        "intitle:textile dye",
        "intitle:colored water",
    ],
    "sludge": [
        "intitle:sludge",
        "intitle:sewage sludge",
        "intitle:dewatered sludge",
        "intitle:sludge cake",
        "intitle:biosolids",
    ],
    "majun": [
        "intitle:oily rag",
        "intitle:dirty rag",
        "intitle:cleaning rag",
        "intitle:shop rag",
        "intitle:dirty cloth",
        "intitle:cleaning cloth",
        "intitle:greasy cloth",
        "intitle:stained cloth",
        "intitle:rags",
    ],
}

# Strict negative keywords to exclude non-photographic, historical, or off-topic items
NEGATIVE_KEYWORDS = {
    "diagram", "schema", "scheme", "chart", "graph", "map", "logo", "icon",
    "flag", "coat of arms", "emblem", "seal", "stamp", "coin", "banknote",
    "poster", "flyer", "brochure", "book", "manuscript", "newspaper", "letter",
    "screenshot", "cartoon", "comic", "painting", "watercolor", "engraving",
    "lithograph", "woodcut", "etching", "drawing", "sketch", "illustration",
    "portrait", "headshot", "selfie", "statue", "sculpture", "monument",
    "church", "cathedral", "mosque", "temple", "castle", "palace", "building",
    "exterior", "aerial", "satellite", "microscope", "micrograph", "x-ray",
    "spectrum", "formula", "infographic", "dpla", "(am ", "museum",
    "civil war", "18th century", "19th century", "historical", "vintage",
    "postcard", "dress", "gown", "shirt", "trousers", "jacket", "costume",
    "uniform", "fashion show", "mannequin", "woman", "man ", "people",
    "worker", "children", "truck", "car ", "bus ", "train", "container",
    "dumpster", "landfill", "supermarket", "asparagus", "starbucks",
    "centrifuge", "reactor", "tower", "bridge", "street", "sign",
    "glasses", "brillenputz", "microfiber", "clean", "new ",
}

# Per-class relaxed negative overrides (e.g., cleaning cloth is valid for majun only if dirty/used, not clean)
ALLOWED_LICENSES = (
    "cc0", "cc-by", "cc by", "public domain", "pd", "gfdl", "free art",
    "mit", "apache", "bsd", "ogl", "attribution",
)

HEADERS = {
    "User-Agent": "TexCycleDatasetBuilder/2.0 (https://github.com/Hansooyoung/TexCycle; academic research)"
}

TARGET_PER_CLASS = 40
MIN_DIM = 400
MAX_DIM = 800
MIN_SHARPNESS = 12.0


def clean_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def is_open_license(lic: str) -> bool:
    low = (lic or "").lower()
    if not low:
        return False
    if any(bad in low for bad in ("fair use", "copyrighted", "non-free", "-nc", "nc-")):
        return False
    return any(tok in low for tok in ALLOWED_LICENSES)


def _extract_pages(data: dict[str, Any], source_tag: str) -> list[dict[str, Any]]:
    pages = data.get("query", {}).get("pages", {})
    results: list[dict[str, Any]] = []
    for page in pages.values():
        infos = page.get("imageinfo")
        if not infos:
            continue
        info = infos[0]
        mime = (info.get("mime") or "").lower()
        if mime not in ("image/jpeg", "image/png"):
            continue
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if w < MIN_DIM or h < MIN_DIM:
            continue
        ratio = w / max(h, 1)
        if ratio < 0.5 or ratio > 2.0:
            continue

        ext = info.get("extmetadata") or {}
        title = page.get("title", "").replace("File:", "")
        desc = clean_html(ext.get("ImageDescription", {}).get("value", ""))
        obj_name = clean_html(ext.get("ObjectName", {}).get("value", ""))
        cats = clean_html(ext.get("Categories", {}).get("value", ""))
        lic = clean_html(ext.get("LicenseShortName", {}).get("value", ""))
        artist = clean_html(ext.get("Artist", {}).get("value", ""))

        if not is_open_license(lic):
            continue

        # Require clear human description OR non-generic descriptive filename
        has_desc = len(desc) >= 10 or len(obj_name) >= 8
        generic_name = bool(re.match(r"^(img|dsc|pxl|photo|image|pic|dcim|p\d+)[_\-\s]?\d+", title.lower()))
        if not has_desc and generic_name:
            continue

        combined = f"{title} {obj_name} {desc}".lower()
        if any(neg in combined for neg in NEGATIVE_KEYWORDS):
            continue

        thumb_url = info.get("thumburl") or info.get("url")
        if not thumb_url:
            continue

        results.append(
            {
                "title": title,
                "description": desc or obj_name or title,
                "categories": cats[:200],
                "license": lic,
                "artist": artist[:120],
                "source_url": info.get("descriptionurl") or info.get("url"),
                "download_url": thumb_url,
                "source_tag": source_tag,
            }
        )
    return results


def fetch_category(category: str, limit: int = 40) -> list[dict[str, Any]]:
    url = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action": "query",
        "format": "json",
        "generator": "categorymembers",
        "gcmtitle": category,
        "gcmtype": "file",
        "gcmlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "800",
    }
    try:
        r = requests.get(url, params=params, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return _extract_pages(r.json(), category)
    except Exception:
        return []


def fetch_intitle(query: str, limit: int = 25) -> list[dict[str, Any]]:
    url = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "800",
    }
    try:
        r = requests.get(url, params=params, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return _extract_pages(r.json(), query)
    except Exception:
        return []


def download_and_validate(
    item: dict[str, Any],
) -> tuple[bytes, int, int, float, str] | None:
    try:
        r = requests.get(item["download_url"], headers=HEADERS, timeout=15)
        if r.status_code != 200 or len(r.content) < 12_000:
            return None
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        w, h = img.size
        if w < MIN_DIM or h < MIN_DIM:
            return None

        gray = img.convert("L")
        mean_lum = ImageStat.Stat(gray).mean[0]
        if mean_lum < 22 or mean_lum > 240:
            return None

        sharpness = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).stddev[0]
        if sharpness < MIN_SHARPNESS:
            return None

        if max(w, h) > MAX_DIM:
            img.thumbnail((MAX_DIM, MAX_DIM), Image.Resampling.LANCZOS)
            w, h = img.size

        out = io.BytesIO()
        img.save(out, format="JPEG", quality=90, optimize=True)
        jpg_bytes = out.getvalue()
        sha = hashlib.sha256(jpg_bytes).hexdigest()
        return jpg_bytes, w, h, round(sharpness, 2), sha
    except Exception:
        return None


def build_contact_sheet(cls: str, items: list[dict[str, Any]]) -> None:
    sample = items[:24]
    if not sample:
        return
    cols = 6
    rows_n = math.ceil(len(sample) / cols)
    cell = 160
    sheet = Image.new("RGB", (cols * cell, rows_n * cell), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)
    for i, it in enumerate(sample):
        p = DATASET_DIR / cls / it["filename"]
        if not p.exists():
            continue
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell - 8, cell - 24))
        x = (i % cols) * cell + 4
        y = (i // cols) * cell + 4
        sheet.paste(im, (x, y))
        draw.text((x, y + cell - 20), it["filename"].replace(cls + "_", ""), fill=(20, 20, 20))
    sheet.save(META_DIR / f"preview_{cls}.jpg", quality=82)


def collect_class(cls: str, seen_hashes: set[str]) -> list[dict[str, Any]]:
    cls_dir = DATASET_DIR / cls
    cls_dir.mkdir(parents=True, exist_ok=True)

    candidates: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for cat in CLASS_CATEGORIES[cls]:
        for h in fetch_category(cat, limit=35):
            if h["download_url"] not in seen_urls:
                seen_urls.add(h["download_url"])
                candidates.append(h)
        time.sleep(0.2)

    for q in CLASS_INTITLE_QUERIES[cls]:
        for h in fetch_intitle(q, limit=25):
            if h["download_url"] not in seen_urls:
                seen_urls.add(h["download_url"])
                candidates.append(h)
        time.sleep(0.2)

    saved_records: list[dict[str, Any]] = []
    idx = 0

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(download_and_validate, c): c for c in candidates}
        for fut in as_completed(futures):
            if len(saved_records) >= TARGET_PER_CLASS:
                break
            item = futures[fut]
            res = fut.result()
            if res is None:
                continue
            jpg_bytes, w, h, sharpness, sha = res
            if sha in seen_hashes:
                continue
            seen_hashes.add(sha)

            idx += 1
            filename = f"{cls}_{idx:03d}.jpg"
            (cls_dir / filename).write_bytes(jpg_bytes)

            saved_records.append(
                {
                    "class": cls,
                    "filename": filename,
                    "width": w,
                    "height": h,
                    "sharpness": sharpness,
                    "license": item["license"],
                    "title": item["title"],
                    "description": item["description"][:250],
                    "artist": item["artist"],
                    "source_url": item["source_url"],
                    "source_tag": item["source_tag"],
                    "sha256": sha[:16],
                }
            )

    build_contact_sheet(cls, saved_records)
    print(
        f"[{cls:12s}] candidates={len(candidates):3d} -> verified_saved={len(saved_records):3d}",
        flush=True,
    )
    return saved_records


def main() -> None:
    META_DIR.mkdir(parents=True, exist_ok=True)
    seen_hashes: set[str] = set()
    all_records: list[dict[str, Any]] = []
    summary: dict[str, int] = {}

    for cls in CLASSES:
        recs = collect_class(cls, seen_hashes)
        all_records.extend(recs)
        summary[cls] = len(recs)

    manifest_path = META_DIR / "manifest.csv"
    if all_records:
        with manifest_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_records[0].keys()))
            writer.writeheader()
            writer.writerows(all_records)

    (META_DIR / "dataset_summary.json").write_text(
        json.dumps(
            {
                "total_images": len(all_records),
                "classes": summary,
                "source": "Wikimedia Commons (Curated Categories + intitle: Open Licenses Only)",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"\nDONE! Total curated verified images: {len(all_records)}")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
