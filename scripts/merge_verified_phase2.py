"""
Merge visually-approved Phase 2 images from `dataset_staging/` and
`dataset_staging_r2/` into `dataset_texcycle_verified/` and rebuild manifest.
"""

from __future__ import annotations

import csv
import json
import math
import shutil
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
VERIFIED = ROOT / "dataset_texcycle_verified"
META = VERIFIED / "metadata"
R1 = ROOT / "dataset_staging"
R2 = ROOT / "dataset_staging_r2"

# Hand-approved after visual contact-sheet inspection (source_root, src_rel_path, target_class)
APPROVED_ADDITIONS: list[tuple[Path, str, str]] = [
    # --- benang (+30 verified thread/yarn spools & cones from Openverse R1) ---
    *[
        (R1, f"benang/benang_c{n:03d}.jpg", "benang")
        for n in [
            1, 2, 3, 4, 5, 6, 7, 8, 11, 13, 14, 15, 16, 17, 18, 19,
            22, 23, 24, 25, 28, 32, 33, 34, 36, 37, 38, 40, 41, 44,
        ]
    ],
    # --- kain_kecil (+3 R1 + 2 R2 fiber/scrap strands) ---
    (R1, "kain_kecil/kain_kecil_c002.jpg", "kain_kecil"),
    (R1, "kain_kecil/kain_kecil_c004.jpg", "kain_kecil"),
    (R1, "kain_kecil/kain_kecil_c008.jpg", "kain_kecil"),
    (R2, "kain_kecil/kain_kecil_r2_017.jpg", "kain_kecil"),
    (R2, "kain_kecil/kain_kecil_r2_020.jpg", "kain_kecil"),
    # --- limbah_cair (+4 verified wastewater basins from R1) ---
    (R1, "limbah_cair/limbah_cair_c007.jpg", "limbah_cair"),
    (R1, "limbah_cair/limbah_cair_c018.jpg", "limbah_cair"),
    (R1, "limbah_cair/limbah_cair_c020.jpg", "limbah_cair"),
    (R1, "limbah_cair/limbah_cair_c048.jpg", "limbah_cair"),
    # --- sludge (+8 verified sludge/biosolids from R1 + 9 verified drying beds from R2) ---
    (R1, "limbah_cair/limbah_cair_c004.jpg", "sludge"),
    (R1, "limbah_cair/limbah_cair_c008.jpg", "sludge"),
    (R1, "limbah_cair/limbah_cair_c015.jpg", "sludge"),
    (R1, "limbah_cair/limbah_cair_c016.jpg", "sludge"),
    (R1, "limbah_cair/limbah_cair_c017.jpg", "sludge"),
    (R1, "limbah_cair/limbah_cair_c045.jpg", "sludge"),
    (R1, "limbah_cair/limbah_cair_c047.jpg", "sludge"),
    (R1, "sludge/sludge_c002.jpg", "sludge"),
    *[
        (R2, f"sludge/sludge_r2_{n:03d}.jpg", "sludge")
        for n in [3, 7, 9, 12, 13, 14, 15, 16, 19]
    ],
    # --- majun (+10 verified wiping/rag cloths from R2) ---
    *[
        (R2, f"majun/majun_r2_{n:03d}.jpg", "majun")
        for n in [1, 3, 4, 5, 7, 8, 9, 10, 11, 13]
    ],
]


def load_meta_map(csv_path: Path) -> dict[str, dict[str, str]]:
    if not csv_path.exists():
        return {}
    return {
        f"{r['class']}/{r['filename']}": r
        for r in csv.DictReader(csv_path.open(encoding="utf-8"))
    }


def rebuild_contact_sheet(cls: str) -> int:
    files = sorted((VERIFIED / cls).glob("*.jpg"))
    sample = files[:24]
    if not sample:
        return 0
    cols = 6
    rows_n = math.ceil(len(sample) / cols)
    cell = 160
    sheet = Image.new("RGB", (cols * cell, rows_n * cell), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(sample):
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell - 8, cell - 24))
        x = (i % cols) * cell + 4
        y = (i // cols) * cell + 4
        sheet.paste(im, (x, y))
        draw.text((x, y + cell - 20), p.name.replace(cls + "_", ""), fill=(15, 15, 15))
    sheet.save(META / f"preview_{cls}.jpg", quality=82)
    return len(files)


def main() -> None:
    manifest_path = META / "manifest.csv"
    existing_rows = list(csv.DictReader(manifest_path.open(encoding="utf-8")))
    existing_shas = {r.get("sha256", "") for r in existing_rows if r.get("sha256")}

    r1_meta = load_meta_map(R1 / "metadata" / "staging_manifest.csv")
    r2_meta = load_meta_map(R2 / "metadata" / "r2_manifest.csv")

    # Determine next index per class
    counters: dict[str, int] = {}
    for cls_dir in VERIFIED.iterdir():
        if cls_dir.is_dir() and cls_dir.name != "metadata":
            counters[cls_dir.name] = len(list(cls_dir.glob("*.jpg")))

    added = 0
    for src_root, rel_path, target_cls in APPROVED_ADDITIONS:
        src_file = src_root / rel_path
        if not src_file.exists():
            continue
        meta_lookup = r1_meta if src_root == R1 else r2_meta
        meta = meta_lookup.get(rel_path, {})
        sha = meta.get("sha256", "")
        if sha and sha in existing_shas:
            continue

        counters[target_cls] = counters.get(target_cls, 0) + 1
        new_name = f"{target_cls}_{counters[target_cls]:03d}.jpg"
        shutil.copy2(src_file, VERIFIED / target_cls / new_name)
        if sha:
            existing_shas.add(sha)

        existing_rows.append(
            {
                "class": target_cls,
                "filename": new_name,
                "source": meta.get("source", "Openverse / Wikimedia (Visually Verified)"),
                "license": meta.get("license", "CC / Open"),
                "description": meta.get("description", new_name)[:220],
                "source_url": meta.get("source_url", ""),
                "width": meta.get("width", ""),
                "height": meta.get("height", ""),
                "sha256": sha,
            }
        )
        added += 1

    # Write updated manifest
    fieldnames = list(existing_rows[0].keys())
    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(existing_rows)

    # Rebuild contact sheets & summary
    final_counts: dict[str, int] = {}
    for cls in sorted(counters.keys()):
        final_counts[cls] = rebuild_contact_sheet(cls)

    summary = {
        "total_verified_images": sum(final_counts.values()),
        "added_in_phase2": added,
        "classes": final_counts,
        "sources": [
            "Wikimedia Commons (Visually Audited Contact Sheets)",
            "Openverse CC Photograph API (Flickr CC, Rawpixel CC0, WordPress Photo Directory — Visually Audited)",
            "HuggingFace: jiangbingo/textile-color-difference-dataset",
            "HuggingFace: garythung/trashnet (cardboard & plastic)",
        ],
    }
    (META / "dataset_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"Added {added} visually-verified images!")
    for c, n in final_counts.items():
        print(f"  {c:12s}: {n:3d}")
    print(f"NEW TOTAL: {sum(final_counts.values())} verified clean images")


if __name__ == "__main__":
    main()
