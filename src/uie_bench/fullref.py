"""Full-reference quality of an enhanced still against its clean reference (the 3D TURBID protocol, docs/FREEZE.md §2).

Each metric takes two 8-bit BGR images of the same size:

- `ssim_luma`: SSIM (Wang et al. 2004) on BT.601 luma computed in floating point, Gaussian window sigma 1.5,
  K1 = 0.01, K2 = 0.03, data range 255, population covariances (scikit-image with the paper's settings).
- `psnr_rgb`: PSNR over all three channels, peak 255; infinite for identical images.
- `ciede2000`: mean CIEDE2000 difference over pixels, sRGB -> CIELAB under D65 (scikit-image).

Higher is better for SSIM and PSNR, lower for CIEDE2000.
"""
from __future__ import annotations

import math

import numpy as np

_BT601 = np.array([0.114, 0.587, 0.299])  # B, G, R weights


def _check(a: np.ndarray, b: np.ndarray) -> None:
    if a.shape != b.shape or a.ndim != 3 or a.shape[2] != 3:
        raise ValueError(f"need two BGR images of one size, got {a.shape} and {b.shape}")
    if a.dtype != np.uint8 or b.dtype != np.uint8:
        raise ValueError("need 8-bit images")


def luma(bgr: np.ndarray) -> np.ndarray:
    return bgr.astype(np.float64) @ _BT601


def ssim_luma(a: np.ndarray, b: np.ndarray) -> float:
    from skimage.metrics import structural_similarity

    _check(a, b)
    return float(structural_similarity(luma(a), luma(b), data_range=255.0, gaussian_weights=True, sigma=1.5,
                                       use_sample_covariance=False, K1=0.01, K2=0.03))


def psnr_rgb(a: np.ndarray, b: np.ndarray) -> float:
    _check(a, b)
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    return math.inf if mse == 0 else 10 * math.log10(255.0 ** 2 / mse)


def ciede2000(a: np.ndarray, b: np.ndarray) -> float:
    from skimage.color import deltaE_ciede2000, rgb2lab

    _check(a, b)
    la = rgb2lab(a[:, :, ::-1].astype(np.float64) / 255.0, illuminant="D65")
    lb = rgb2lab(b[:, :, ::-1].astype(np.float64) / 255.0, illuminant="D65")
    return float(np.mean(deltaE_ciede2000(la, lb)))


METRICS = {"ssim": ssim_luma, "psnr": psnr_rgb, "ciede2000": ciede2000}
HIGHER_IS_BETTER = {"ssim": True, "psnr": True, "ciede2000": False}


def score(enhanced: np.ndarray, reference: np.ndarray) -> dict[str, float]:
    return {name: fn(enhanced, reference) for name, fn in METRICS.items()}


def summarise(rows: list[dict], methods: list[str]) -> list[dict]:
    """Per method and group ("all" plus each scene): n, median and quartiles of each metric, and on how many images
    the method beats raw (ties count as not beating). `rows` hold id, scene, method and the metric values."""
    by = {(r["method"], r["id"]): r for r in rows}
    scenes = sorted({r["scene"] for r in rows})
    out = []
    for m in methods:
        for group in ["all"] + scenes:
            mine = [r for r in rows if r["method"] == m and (group == "all" or r["scene"] == group)]
            if not mine:
                continue
            row = {"method": m, "group": group, "n": len(mine)}
            for k, higher in HIGHER_IS_BETTER.items():
                v = np.array([r[k] for r in mine], dtype=np.float64)
                q1, med, q3 = np.percentile(v, [25, 50, 75])
                row |= {f"{k}_median": med, f"{k}_q1": q1, f"{k}_q3": q3}
                if m != "raw":
                    raw = [by.get(("raw", r["id"])) for r in mine]
                    pairs = [(r[k], rr[k]) for r, rr in zip(mine, raw) if rr is not None]
                    row[f"{k}_beats_raw"] = sum((x > y) if higher else (x < y) for x, y in pairs)
            out.append(row)
    return out
