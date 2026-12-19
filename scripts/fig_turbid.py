"""Fig.: colour difference to the clean reference on 3D TURBID, relative to the raw image, along each series.

    uv run python scripts/fig_turbid.py runs/2026-12-19-3dturbid-fullref-udap2/per_image.csv paper/figs/turbid_de.pdf

One panel per method; in each, one line per series: CIEDE2000(method) - CIEDE2000(raw) per image, against the image's
position in its series, 1 for the clearest (the archive's file numbers are Chlorophyll 1-21, DeepBlue 1-20, Milk 2-20,
so Milk's position is its file number minus 1; the paper's text counts by position). Below zero the method
is closer to the reference than the raw image. Values come only from per_image.csv (uie-bench fullref).
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

matplotlib.rcParams.update({"font.family": "serif", "font.serif": ["STIXGeneral"],
                            "mathtext.fontset": "stix", "pdf.fonttype": 42})

INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
SERIES: list[tuple[str, str, dict[str, Any]]] = [("Chlorophyll-front", "Chlorophyll", dict(color="#257de0", ls="-", marker="o")),
          ("Milk", "Milk", dict(color="#f47230", ls="--", marker="s")),
          ("DeepBlue", "DeepBlue", dict(color="#1f1f1f", ls=":", marker="^"))]
PANELS = [("eeye-still", "Electric-eye correction"), ("clahe", "CLAHE"), ("grayworld", "Grey-world"),
          ("he", "HE"), ("mobileie@256", "MobileIE at 256 by 256"), ("funiegan@256", "FUnIE-GAN at 256 by 256")]


def number(image_id: str) -> int:
    return int(re.sub(r"\D", "", image_id.split("/")[1]))


def main(argv: list[str]) -> int:
    src, out = Path(argv[0]), Path(argv[1])
    rows = list(csv.DictReader(open(src)))
    raw = {r["id"]: float(r["ciede2000"]) for r in rows if r["method"] == "raw"}
    fig, axes = plt.subplots(3, 2, figsize=(3.5, 4.2), sharex=True, sharey=True)
    for ax, (m, title) in zip(axes.flat, PANELS):
        ax.axhline(0, color=INK2, lw=0.8)
        for scene, _, st in SERIES:
            pts = sorted((number(r["id"]), float(r["ciede2000"]) - raw[r["id"]])
                         for r in rows if r["method"] == m and r["scene"] == scene)
            if not pts:
                raise SystemExit(f"no rows for {m} on {scene}")
            ax.plot(range(1, len(pts) + 1), [p[1] for p in pts], lw=1.2, ms=2.5, **st)
        ax.set_title(title, fontsize=8, color=INK, loc="left", pad=2)
        ax.grid(color=GRID, lw=0.5)
        ax.tick_params(labelsize=7, colors=INK2, length=2)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(INK2)
    for ax in axes[-1]:
        ax.set_xlabel("image in series (more turbid →)", fontsize=7.5, color=INK)
    for ax in axes[:, 0]:
        ax.set_ylabel(r"$\Delta E$ minus raw's", fontsize=7.5, color=INK)
    handles = [Line2D([], [], lw=1.2, ms=3, **st) for _, _, st in SERIES]
    fig.legend(handles, [n for _, n, _ in SERIES], loc="upper center", ncol=3, fontsize=7.5, frameon=False,
               bbox_to_anchor=(0.55, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.96), h_pad=0.6, w_pad=0.4)
    fig.savefig(out, bbox_inches="tight")
    fig.savefig(out.with_suffix(".png"), dpi=200, bbox_inches="tight")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
