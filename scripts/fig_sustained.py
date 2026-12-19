"""Sustained-throughput figure and table: frame rate and SoC temperature over a `uie-bench time --seconds` run, per
method, one line per cooling condition.

usage: uv run --group plot python scripts/fig_sustained.py OUT.(png|pdf) LABEL=RUN_DIR [LABEL=RUN_DIR ...]

Each RUN_DIR is a `uie-bench time --seconds` output: METHOD/per_frame.csv (iter, frame, ms, t_s from the start of
the timed loop) and METHOD/thermal.csv (t_s from the sampler start, which precedes the ~2 s warm-up; the offset is
left in, it is small against 600 s). Frame rate is 1000 / mean per-frame ms in 10 s bins (counting frames per bin
quantises a 3 fps method by 3 %), shown relative to the run's first 30 s, so methods 100x apart share one axis. The table goes to stdout.

Throttle flags: vcgencmd get_throttled, polled every few seconds. Bits 0-3 are the current state (under-voltage,
frequency capped, throttled, soft temperature limit); bits 16-19 the same since boot.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
# A Times-style font to match the paper (pdfLaTeX sets it in Nimbus Roman, which matplotlib cannot load as CFF
# OpenType; STIX ships with matplotlib). Fonts are embedded as TrueType/Type 42, not Type
# 3, which IEEE PDF eXpress can reject.
matplotlib.rcParams.update({"font.family": "serif", "font.serif": ["STIXGeneral"],
                            "mathtext.fontset": "stix", "pdf.fonttype": 42, "ps.fonttype": 42})
import matplotlib.pyplot as plt
import numpy as np

# Default validated categorical slots 1 and 2 (dataviz palette), plus line style so print in grey still separates them.
STYLE = [dict(color="#257de0", ls="-"), dict(color="#f47230", ls="--")]
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
ORDER = ["raw", "he", "clahe", "grayworld", "grayworld-clahe", "eeye", "mobileie@256", "funiegan@256"]
NAMES = {"raw": "raw (copy)", "he": "HE", "clahe": "CLAHE", "grayworld": "grey-world",
         "grayworld-clahe": "grey-world + CLAHE", "eeye": "eeye", "mobileie@256": "MobileIE@256",
         "funiegan@256": "FUnIE-GAN@256"}
BIN_S, BASE_S, SOFT_LIMIT_C = 10.0, 30.0, 80.0


def load(method_dir: Path) -> dict:
    with open(method_dir / "per_frame.csv") as f:
        rows = list(csv.DictReader(f))
    t = np.array([float(r["t_s"]) for r in rows])
    ms = np.array([float(r["ms"]) for r in rows])
    with open(method_dir / "thermal.csv") as f:
        th = list(csv.DictReader(f))
    tt = np.array([float(r["t_s"]) for r in th])
    temp = np.array([float(r["temp_c"]) if r["temp_c"] else np.nan for r in th])
    vc = [(float(r["t_s"]), int(r["throttled"], 16), float(r["arm_mhz"]) if r["arm_mhz"] else np.nan)
          for r in th if r.get("throttled")]
    return {"t": t, "ms": ms, "tt": tt, "temp": temp, "vc": vc}


def stats(d: dict) -> dict:
    t, ms = d["t"], d["ms"]
    dur = t[-1]
    edges = np.arange(0, dur + BIN_S, BIN_S)
    centers, fps = [], []
    for a, b in zip(edges[:-1], edges[1:]):
        sel = (t >= a) & (t < b)
        if b <= dur and sel.any():
            centers.append((a + b) / 2)
            fps.append(1000 / ms[sel].mean())
    centers, fps = np.array(centers), np.array(fps)
    base = 1000 / ms[t < BASE_S].mean()
    last = 1000 / ms[t > dur - 60].mean()
    vc = [(ts, f, m) for ts, f, m in d["vc"] if ts > 5]  # skip the sample taken before the governor ramped up
    soft = [ts for ts, f, _ in vc if f & 0x8]
    thr = [ts for ts, f, _ in vc if f & 0x6]
    return {"centers": centers, "rel": fps / base, "fps_first30": base, "fps_last60": last,
            "drop_pct": 100 * (1 - last / base), "temp_max": np.nanmax(d["temp"]),
            "first_soft_s": min(soft) if soft else None, "share_soft": len(soft) / len(vc) if vc else np.nan,
            "first_capped_s": min(thr) if thr else None,
            "arm_min": np.nanmin([m for _, _, m in vc]) if vc else np.nan}


def main(argv: list[str]) -> int:
    if len(argv) < 3 or any("=" not in a for a in argv[2:]):
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[1])
    conds = [(a.split("=", 1)[0], Path(a.split("=", 1)[1])) for a in argv[2:]]
    present = {m for _, r in conds for m in ORDER if (r / m / "per_frame.csv").exists()}
    methods = [m for m in ORDER if m in present]
    if not methods:
        print("no finished methods in the given runs", file=sys.stderr)
        return 1

    cols = min(4, len(methods))
    rows = -(-len(methods) // cols)
    # Each method is a pair of panels (rate over temperature); a thin blank row separates the pairs so a title never
    # sits on the panel above it.
    fig, ax3 = plt.subplots(3 * rows - 1, cols, figsize=(3.0 * cols, 3.9 * rows), sharex=True, squeeze=False,
                            gridspec_kw=dict(height_ratios=([1, 1, 0.28] * rows)[:-1], hspace=0.12, wspace=0.28))
    for r in range(1, rows):
        for a in ax3[3 * r - 1]:
            a.axis("off")
    ax = np.array([ax3[i] for i in range(3 * rows - 1) if i % 3 != 2])
    print(f"{'method':20s} {'condition':14s} {'fps 0-30s':>9s} {'fps last60':>10s} {'drop %':>6s} "
          f"{'max C':>6s} {'soft lim from':>13s} {'soft share':>10s} {'capped from':>11s} {'min MHz':>7s}")
    for k, m in enumerate(methods):
        r, c = divmod(k, cols)
        a_fps, a_tmp = ax[2 * r, c], ax[2 * r + 1, c]
        for (label, run), st in zip(conds, STYLE):
            if not (run / m / "per_frame.csv").exists():
                continue
            d = load(run / m)
            s = stats(d)
            print(f"{NAMES[m]:20s} {label:14s} {s['fps_first30']:9.1f} {s['fps_last60']:10.1f} {s['drop_pct']:6.1f} "
                  f"{s['temp_max']:6.1f} {s['first_soft_s'] if s['first_soft_s'] is not None else '-':>13} "
                  f"{s['share_soft']:10.0%} {s['first_capped_s'] if s['first_capped_s'] is not None else '-':>11} "
                  f"{s['arm_min']:7.0f}")
            a_fps.plot(s["centers"], 100 * s["rel"], lw=1.6, label=label, **st)
            a_tmp.plot(d["tt"], d["temp"], lw=1.6, label=label, **st)
        a_fps.set_title(NAMES[m], fontsize=9, color=INK, loc="left")
        a_tmp.axhline(SOFT_LIMIT_C, color=INK2, lw=0.8, ls=":")
        a_tmp.text(5, SOFT_LIMIT_C + 0.6, "80 °C soft limit", fontsize=7, color=INK2, va="bottom")
        a_fps.set_ylim(80, 105)
        a_tmp.set_ylim(35, 88)
        for a in (a_fps, a_tmp):
            a.grid(color=GRID, lw=0.6)
            a.tick_params(labelsize=7, colors=INK2)
            for sp in ("top", "right"):
                a.spines[sp].set_visible(False)
            for sp in ("left", "bottom"):
                a.spines[sp].set_color(INK2)
        if c == 0:
            a_fps.set_ylabel("frame rate,\n% of first 30 s", fontsize=8, color=INK)
            a_tmp.set_ylabel("SoC temperature (°C)", fontsize=8, color=INK)
        if r == rows - 1:
            a_tmp.set_xlabel("time (s)", fontsize=8, color=INK)
    for k in range(len(methods), rows * cols):
        r, c = divmod(k, cols)
        ax[2 * r, c].axis("off")
        ax[2 * r + 1, c].axis("off")
    handles = [plt.Line2D([], [], lw=1.6, **st) for st in STYLE[: len(conds)]]
    fig.legend(handles, [l for l, _ in conds], loc="upper right", ncol=len(conds), fontsize=8, frameon=False)
    fig.savefig(out, dpi=200, bbox_inches="tight")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
