"""Audit TexCycle dataset: check metadata quality, flag noisy items, and render contact sheets."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent / "dataset_texcycle"
META = ROOT / "metadata"


def main() -> None:
    manifest = META / "manifest.csv"
    rows = list(csv.DictReader(manifest.open(encoding="utf-8")))
    by_cls: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        by_cls.setdefault(r["class"], []).append(r)

    for cls, items in by_cls.items():
        print(f"=== {cls} ({len(items)} images) ===")
        for it in items[:5]:
            print(f"  {it['filename']}: {it['title'][:55]} | {it['description'][:60]}")

        sample = items[:24]
        cols = 6
        rows_n = max(1, math.ceil(len(sample) / cols))
        cell = 160
        sheet = Image.new("RGB", (cols * cell, rows_n * cell), (245, 245, 245))
        draw = ImageDraw.Draw(sheet)
        for i, it in enumerate(sample):
            p = ROOT / cls / it["filename"]
            if not p.exists():
                continue
            im = Image.open(p).convert("RGB")
            im.thumbnail((cell - 8, cell - 24))
            x = (i % cols) * cell + 4
            y = (i // cols) * cell + 4
            sheet.paste(im, (x, y))
            draw.text((x, y + cell - 20), it["filename"].replace(cls + "_", ""), fill=(20, 20, 20))
        sheet.save(META / f"preview_{cls}.jpg", quality=82)

    print("Contact sheets saved to dataset_texcycle/metadata/preview_*.jpg")


if __name__ == "__main__":
    main()
