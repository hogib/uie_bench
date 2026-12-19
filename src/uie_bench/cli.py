"""uie-bench time: per-frame latency, sustained throughput and CPU cost of enhancers, with thermal state logged.

    uv run uie-bench time --input FRAMES --out runs/NAME --method clahe --method eeye [...]

Each method's results go to OUT/<method>/ (written as OUT/<method>.tmp/, renamed when complete):
summary.json, per_frame.csv, thermal.csv. OUT/run.json records the machine, software, code version, arguments
and input hashes. OUT/run.log is the line-buffered progress log (tail -f it). OUT/DONE marks a finished run.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2

from . import envinfo, methods, thermal
from .eeye import DEFAULT_EE_VIS, run_ee_vis, write_yuv
from .frames import load_frames, parse_size, sha256_file
from .timing import run_timed


class Log:
    def __init__(self, path: Path):
        self.f = open(path, "a", buffering=1)

    def __call__(self, msg: str) -> None:
        line = f"{datetime.now().strftime('%H:%M:%S')} {msg}"
        self.f.write(line + "\n")
        print(line, file=sys.stderr, flush=True)


def _status(sampler: thermal.Sampler) -> str:
    s = sampler.latest
    if s is None:
        return ""
    parts = []
    if s.temp_c is not None:
        parts.append(f"{s.temp_c:.1f} C")
    actual = next((x.arm_mhz for x in reversed(sampler.samples[-10:]) if x.arm_mhz is not None), None)
    if actual is not None:
        parts.append(f"{actual:.0f} MHz actual")
    elif s.mhz is not None:
        parts.append(f"{s.mhz:.0f} MHz")
    if s.throttled:
        parts.append(f"throttled={hex(s.throttled)}")
    return "  " + "  ".join(parts) if parts else ""


def cmd_time(a: argparse.Namespace) -> int:
    size = parse_size(a.size)
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        print(f"uie-bench: {out} exists and is not empty; choose a new --out", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    log = Log(out / "run.log")
    print(f"uie-bench: progress log: {out / 'run.log'}", file=sys.stderr)

    cv2.setNumThreads(a.threads)
    frames, sources = load_frames(a.input, size, a.max_input_frames)
    if not frames:
        log(f"no frames read from {a.input}")
        return 1
    log(f"loaded {len(frames)} frames at {size[0]}x{size[1]} from {a.input}")

    ee_vis = Path(a.ee_vis)
    record = {
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "argv": sys.argv,
        "args": vars(a) | {"func": None},
        "code": envinfo.code_version(),
        "machine": envinfo.machine(),
        "software": envinfo.software(),
        "native": envinfo.native_build(ee_vis) if any(m in methods.NATIVE for m in a.method) else None,
        "inputs": {"path": str(a.input), "frames": len(frames),
                   "files": [{"path": str(p), "sha256": sha256_file(p)} for p in sources]},
        "thermal_condition": {"cooling": a.cooling, "ambient_c": a.ambient_c},
        "throttled_since_boot_start": thermal.vcgencmd_throttled(),
        "methods_done": [],
    }
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    if record["code"]["dirty"]:
        log("warning: uncommitted changes in uie_bench; the run record lists them")

    yuv = None
    for name in a.method:
        if a.cooldown_temp is not None:
            thermal.wait_cool(a.cooldown_temp, a.cooldown_max, log)
        tmp = out / f"{name}.tmp"
        tmp.mkdir()
        sampler = thermal.Sampler(tmp / "thermal.csv", a.thermal_interval, a.vc_interval).start()
        log(f"{name}: start, {a.threads} threads, warmup {a.warmup} calls and {a.warmup_min_s} s, "
            + (f"{a.seconds} s" if a.seconds else f"{a.frames or len(frames)} frames"))
        t0 = time.monotonic()
        try:
            if name in methods.NATIVE:
                if yuv is None:
                    yuv = out / "_frames.yuv"
                    write_yuv(frames, yuv)
                summary = run_ee_vis(ee_vis, yuv, size, still=name == "eeye-still", threads=a.threads,
                                     warmup=a.warmup, warmup_min_s=a.warmup_min_s, iterations=a.frames,
                                     seconds=a.seconds, fps=a.fps,
                                     csv=tmp / "per_frame.csv", log=log)
            else:
                fn = methods.make(name, a.threads)
                fw: dict = {}
                run = run_timed(fn, frames, warmup=a.warmup, warmup_min_s=a.warmup_min_s, iterations=a.frames,
                                seconds=a.seconds, log=log,
                                label=name, log_every=a.log_every, status=lambda: _status(sampler),
                                on_start=lambda: fw.__setitem__("start", thermal.firmware_reading()),
                                on_end=lambda: fw.__setitem__("end", thermal.firmware_reading()))
                run.write_csv(tmp / "per_frame.csv")
                summary = {"method": name, "frames_loaded": len(frames), "warmup_min_s": a.warmup_min_s,
                           "width": size[0], "height": size[1], "threads": a.threads} | run.summary()
                summary["firmware"] = fw
        finally:
            sampler.stop()
        summary["thermal"] = sampler.summary()
        summary["elapsed_s"] = round(time.monotonic() - t0, 2)
        (tmp / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
        final = out / name
        tmp.rename(final)
        fw = summary.get("firmware") or {}
        clocks = "/".join("?" if (fw.get(k) or {}).get("arm_mhz") is None else f"{fw[k]['arm_mhz']:.0f}"
                          for k in ("start", "end"))
        log(f"{name}: done  p50 {summary['ms_p50']:.3f} ms  p99 {summary['ms_p99']:.3f} ms  "
            f"{summary['fps']:.1f} fps  {summary['cpu_s_per_frame'] * 1e3:.3f} CPU-ms/frame  "
            f"clock start/end {clocks} MHz  -> {final}")
        record["methods_done"].append(name)
        (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")

    if yuv is not None:
        yuv.unlink()
    record["throttled_since_boot_end"] = thermal.vcgencmd_throttled()
    record["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    (out / "DONE").write_text(record["finished_utc"] + "\n")
    log(f"all done: {out}")
    return 0


def _clip_fps(path: str) -> float | None:
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) if cap.isOpened() else 0.0
    cap.release()
    return fps if fps and fps > 0 else None


def cmd_warp(a: argparse.Namespace) -> int:
    """Warping error of each method's output on each clip, against the raw clip's own flow."""
    import numpy as np

    from . import quality
    from .eeye import enhance as ee_enhance

    size = parse_size(a.size)
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        print(f"uie-bench: {out} exists and is not empty; choose a new --out", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    log = Log(out / "run.log")
    print(f"uie-bench: progress log: {out / 'run.log'}", file=sys.stderr)
    cv2.setNumThreads(a.threads)

    ee_vis = Path(a.ee_vis)
    record = {
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "argv": sys.argv,
        "args": vars(a) | {"func": None},
        "code": envinfo.code_version(),
        "machine": envinfo.machine(),
        "software": envinfo.software(),
        "native": envinfo.native_build(ee_vis) if any(m in methods.NATIVE for m in a.method) else None,
        "inputs": [],
        "clips_done": [],
    }
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    if record["code"]["dirty"]:
        log("warning: uncommitted changes in uie_bench; the run record lists them")

    rows_path, pairs_path = out / "warp.csv.tmp", out / "per_pair.csv.tmp"
    rows = open(rows_path, "w", buffering=1)
    rows.write("clip,method,pairs,e_warp,e_warp_raw,ratio_to_raw,mask_fraction\n")
    pairs = open(pairs_path, "w", buffering=1)
    pairs.write("clip,method,t,e_warp\n")
    fns = {m: methods.make(m, a.threads) for m in a.method if m not in methods.NATIVE}
    produced = 0
    for clip in a.input:
        frames, sources = load_frames(clip, size, a.max_input_frames)
        if len(frames) < 2:
            log(f"{clip}: fewer than 2 frames, skipped")
            continue
        fps = a.fps or _clip_fps(clip) or 30.0
        name = Path(clip).stem
        record["inputs"].append({"clip": clip, "frames": len(frames), "fps": fps,
                                 "sha256": [sha256_file(p) for p in sources]})
        t0 = time.monotonic()
        corr = quality.correspondences(frames)
        frac = quality.mask_fraction(corr)
        raw_err = float(np.nanmean(quality.pair_errors(frames, corr)))
        log(f"{name}: {len(frames)} frames at {fps:g} fps, flow in {time.monotonic() - t0:.1f} s, "
            f"{frac:.0%} of pixels unoccluded, raw E_warp {raw_err:.5f}")
        shots = out / "frames" / name
        shots.mkdir(parents=True, exist_ok=True)
        mid = len(frames) // 2
        cv2.imwrite(str(shots / "raw.jpg"), cv2.resize(frames[mid], (size[0] // 2, size[1] // 2)),
                    [cv2.IMWRITE_JPEG_QUALITY, 90])
        for m in a.method:
            t1 = time.monotonic()
            if m in methods.NATIVE:
                enhanced = ee_enhance(frames, out, still=m == "eeye-still", ee_vis=ee_vis, fps=fps,
                                      threads=a.threads)
                for f in ("ee_in.yuv", "ee_out.yuv"):
                    (out / f).unlink(missing_ok=True)
            else:
                enhanced = [fns[m](f) for f in frames]
            errs = quality.pair_errors(enhanced, corr)
            e = float(np.nanmean(errs))
            ratio = e / raw_err if raw_err > 0 else float("nan")
            rows.write(f"{name},{m},{len(errs)},{e:.6g},{raw_err:.6g},{ratio:.4f},{frac:.4f}\n")
            pairs.writelines(f"{name},{m},{t},{v:.6g}\n" for t, v in enumerate(errs))
            cv2.imwrite(str(shots / f"{m}.jpg"), cv2.resize(enhanced[mid], (size[0] // 2, size[1] // 2)),
                        [cv2.IMWRITE_JPEG_QUALITY, 90])
            produced += 1
            log(f"{name}: {m}: E_warp {e:.5f} ({ratio:.2f} x raw) in {time.monotonic() - t1:.1f} s")
        record["clips_done"].append(name)
        (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")

    rows.close()
    pairs.close()
    if not produced:
        log("nothing scored")
        return 1
    rows_path.rename(out / "warp.csv")
    pairs_path.rename(out / "per_pair.csv")
    record["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    (out / "DONE").write_text(record["finished_utc"] + "\n")
    log(f"all done: {out}")
    return 0


def cmd_enhance(a: argparse.Namespace) -> int:
    """One method over a whole image sequence, written as OUT/images/ under the input's file names."""
    from .enhance import enhance_sequence, list_images

    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        print(f"uie-bench: {out} exists and is not empty; choose a new --out", file=sys.stderr)
        return 2
    files = list_images(Path(a.input), a.max_frames)
    if not files:
        print(f"uie-bench: no images in {a.input}", file=sys.stderr)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    log = Log(out / "run.log")
    print(f"uie-bench: progress log: {out / 'run.log'}", file=sys.stderr)
    cv2.setNumThreads(a.threads)
    ee_vis = Path(a.ee_vis)
    record = {
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "argv": sys.argv,
        "args": vars(a) | {"func": None},
        "code": envinfo.code_version(),
        "machine": envinfo.machine(),
        "software": envinfo.software(),
        "native": envinfo.native_build(ee_vis) if a.method in methods.NATIVE else None,
        "frames": len(files),
        "first": files[0].name,
        "last": files[-1].name,
    }
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    if record["code"]["dirty"]:
        log("warning: uncommitted changes in uie_bench; the run record lists them")
    log(f"{a.method}: {len(files)} frames from {a.input} at {a.fps:g} fps")
    if a.hash_inputs:
        record["sha256"] = {f.name: sha256_file(f) for f in files}
        log("input hashes recorded")
    tmp = out / "images.tmp"
    tmp.mkdir()
    t0 = time.monotonic()
    n = enhance_sequence(files, tmp, a.method, fps=a.fps, threads=a.threads, ee_vis=ee_vis, log=log)
    if n != len(files) or len(list(tmp.iterdir())) != len(files):
        log(f"wrote {len(list(tmp.iterdir()))} files for {len(files)} frames")
        return 1
    tmp.rename(out / "images")
    record["wall_s"] = round(time.monotonic() - t0, 1)
    record["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    (out / "DONE").write_text(record["finished_utc"] + "\n")
    log(f"all done: {n} frames in {record['wall_s']} s -> {out / 'images'}")
    return 0


def _read_pairs(path: Path) -> list[dict]:
    """id,scene,degraded,reference rows; relative paths are taken from the CSV's folder."""
    import csv

    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    need = {"id", "scene", "degraded", "reference"}
    if not rows or not need <= set(rows[0]):
        raise ValueError(f"{path}: need a header with {', '.join(sorted(need))} and at least one row")
    for r in rows:
        for k in ("degraded", "reference"):
            p = Path(r[k])
            r[k] = p if p.is_absolute() else path.parent / p
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"{path}: ids are not unique")
    return rows


def _eeye_still_image(bgr, workdir: Path, ee_vis: Path, still: bool):
    """eeye on one image. 4:2:2 needs an even width: an odd one gets its last column repeated, cut off after."""
    from .eeye import enhance as ee_enhance

    odd = bgr.shape[1] % 2
    img = cv2.copyMakeBorder(bgr, 0, 0, 0, 1, cv2.BORDER_REPLICATE) if odd else bgr
    out = ee_enhance([img], workdir, still=still, ee_vis=ee_vis)[0]
    for f in ("ee_in.yuv", "ee_out.yuv"):
        (workdir / f).unlink(missing_ok=True)
    return out[:, :-1] if odd else out


def cmd_fullref(a: argparse.Namespace) -> int:
    """Full-reference quality (SSIM, PSNR, CIEDE2000) of each method's output on image pairs."""
    import csv

    from . import fullref

    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        print(f"uie-bench: {out} exists and is not empty; choose a new --out", file=sys.stderr)
        return 2
    pairs = _read_pairs(Path(a.pairs))
    out.mkdir(parents=True, exist_ok=True)
    log = Log(out / "run.log")
    print(f"uie-bench: progress log: {out / 'run.log'}", file=sys.stderr)
    cv2.setNumThreads(a.threads)
    ee_vis = Path(a.ee_vis)
    meths = list(dict.fromkeys(["raw"] + a.method))  # raw always, first: "beats raw" needs it
    record = {
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "argv": sys.argv,
        "args": vars(a) | {"func": None},
        "code": envinfo.code_version(),
        "machine": envinfo.machine(),
        "software": envinfo.software(),
        "native": envinfo.native_build(ee_vis) if any(m in methods.NATIVE for m in meths) else None,
        "pairs_sha256": sha256_file(Path(a.pairs)),
        "inputs": {},
        "excluded": [],
    }
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    if record["code"]["dirty"]:
        log("warning: uncommitted changes in uie_bench; the run record lists them")
    fns = {m: methods.make(m, a.threads) for m in meths if m not in methods.NATIVE}
    keys = list(fullref.METRICS)
    tmp = out / "per_image.csv.tmp"
    f = open(tmp, "w", buffering=1, newline="")
    w = csv.writer(f)
    w.writerow(["id", "scene", "method", "height", "width"] + keys)
    rows: list[dict] = []
    t0 = time.monotonic()
    for i, p in enumerate(pairs):
        deg = cv2.imread(str(p["degraded"]), cv2.IMREAD_COLOR)
        ref = cv2.imread(str(p["reference"]), cv2.IMREAD_COLOR)
        reason = ("unreadable degraded image" if deg is None else "unreadable reference" if ref is None else
                  f"size {deg.shape[1]}x{deg.shape[0]} against reference {ref.shape[1]}x{ref.shape[0]}"
                  if deg.shape != ref.shape else None)
        if reason:
            record["excluded"].append({"id": p["id"], "reason": reason})
            log(f"{p['id']}: excluded, {reason}")
            continue
        assert deg is not None and ref is not None
        record["inputs"][p["id"]] = {"degraded": sha256_file(p["degraded"]), "reference": sha256_file(p["reference"])}
        for m in meths:
            if m in methods.NATIVE:
                enh = _eeye_still_image(deg, out, ee_vis, still=m == "eeye-still")
            else:
                enh = fns[m](deg)
            s = fullref.score(enh, ref)
            row = {"id": p["id"], "scene": p["scene"], "method": m} | s
            rows.append(row)
            w.writerow([p["id"], p["scene"], m, deg.shape[0], deg.shape[1]] + [f"{s[k]:.6g}" for k in keys])
            if a.save_images:
                # IDs may hold a slash (scene/frame): make the image's own folder, and fail loudly, since
                # cv2.imwrite returns False instead of raising.
                dest = out / "images" / m / f"{p['id']}.png"
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not cv2.imwrite(str(dest), enh):
                    raise RuntimeError(f"could not write {dest}")
        if (i + 1) % a.log_every == 0 or i + 1 == len(pairs):
            log(f"{i + 1}/{len(pairs)} pairs in {time.monotonic() - t0:.0f} s")
    f.close()
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    if not rows:
        log("nothing scored")
        return 1
    tmp.rename(out / "per_image.csv")
    summary = fullref.summarise(rows, meths)
    cols = list(dict.fromkeys(k for r in summary for k in r))
    with open(out / "summary.csv", "w", newline="") as sf:
        sw = csv.DictWriter(sf, fieldnames=cols)
        sw.writeheader()
        sw.writerows({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()} for r in summary)
    for r in summary:
        if r["group"] == "all":
            log(f"{r['method']}: n={r['n']}  SSIM {r['ssim_median']:.4f}  PSNR {r['psnr_median']:.2f} dB  "
                f"CIEDE2000 {r['ciede2000_median']:.2f}"
                + (f"  beats raw on {r['ssim_beats_raw']}/{r['psnr_beats_raw']}/{r['ciede2000_beats_raw']}"
                   if r["method"] != "raw" else ""))
    record["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (out / "run.json").write_text(json.dumps(record, indent=1) + "\n")
    (out / "DONE").write_text(record["finished_utc"] + "\n")
    log(f"all done: {len(rows)} scores, {len(record['excluded'])} pairs excluded -> {out}")
    return 0


def cmd_vo_settings(a: argparse.Namespace) -> int:
    from . import vo

    cam = vo.read_kalibr_camera(a.calib)
    text = vo.orbslam3_settings(cam, a.fps, source=str(a.calib))
    out = Path(a.out)
    if out.exists():
        print(f"uie-bench: {out} exists; choose a new --out", file=sys.stderr)
        return 2
    out.write_text(text)
    print(f"uie-bench: wrote {out}", file=sys.stderr)
    return 0


def cmd_vo_score(a: argparse.Namespace) -> int:
    from . import vo

    if not (Path(a.run) / "DONE").exists():
        print(f"uie-bench: {a.run} has no DONE marker; the run did not finish", file=sys.stderr)
        return 1
    res = vo.write_score(a.run, a.gt, a.csv, a.log)
    print(json.dumps(res, indent=1))
    return 0


def cmd_vo_table(a: argparse.Namespace) -> int:
    from . import vo_table

    matrix, out = Path(a.matrix), Path(a.out)
    if out.exists():
        print(f"uie-bench: {out} exists; choose a new --out", file=sys.stderr)
        return 2
    seqs, meths = a.seqs.split(), a.methods.split()
    rows = vo_table.collect(matrix, a.site, seqs, meths, a.reps)
    if a.score:
        if not a.data:
            print("uie-bench: --score needs --data (the site's AQUALOC folder)", file=sys.stderr)
            return 2
        if vo_table.main_score_missing(matrix, a.site, Path(a.data), rows,
                                       log=lambda m: print(f"uie-bench: {m}", file=sys.stderr)) < 0:
            return 1
        rows = vo_table.collect(matrix, a.site, seqs, meths, a.reps)
    bad = vo_table.problems(rows)
    if bad:
        print("uie-bench: not every expected run is scored or crashed; no table written:\n  " + "\n  ".join(bad),
              file=sys.stderr)
        return 1
    summary = vo_table.summarise(rows, seqs, meths)
    record = {
        "made_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "argv": sys.argv,
        "args": vars(a) | {"func": None},
        "code": envinfo.code_version(),
        "matrix_done": (matrix / "DONE").read_text().strip() if (matrix / "DONE").exists() else None,
        "runs": vo_table.report(rows),
        "score_sha256": {r["run"]: sha256_file(matrix / r["run"] / "score.json")
                         for r in rows if r["status"] == "scored"},
    }
    vo_table.write(out, rows, summary, a.site, record)
    print(f"uie-bench: {vo_table.report(rows)}; wrote {out}", file=sys.stderr)
    print((out / "table.md").read_text())
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="uie-bench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("time", help="time enhancers on frames held in memory")
    t.add_argument("--input", required=True, help="a folder of images or a video file")
    t.add_argument("--out", required=True, help="a new or empty directory for the results")
    t.add_argument("--method", action="append", required=True, type=methods.check,
                   help="repeat for several; they run in the order given. Classical: "
                        + ", ".join(methods.ALL) + ". Learned: an exported model in models/ as NAME (frame "
                        "resolution, padded) or NAME@N (resized to NxN and back)")
    t.add_argument("--size", default="1280x720", help="WxH, both even (default 1280x720)")
    t.add_argument("--threads", type=int, default=4)
    t.add_argument("--warmup", type=int, default=20, help="untimed calls first (default 20)")
    t.add_argument("--warmup-min-s", type=float, default=2.0,
                   help="and at least this many seconds of them, so the CPU governor has raised the clock "
                        "(default 2)")
    g = t.add_mutually_exclusive_group()
    g.add_argument("--frames", type=int, help="timed calls (default: one pass over the loaded frames)")
    g.add_argument("--seconds", type=float, help="time-bound run instead, for sustained throughput")
    t.add_argument("--max-input-frames", type=int, default=60, help="frames loaded into memory (default 60)")
    t.add_argument("--fps", type=float, default=30, help="capture rate the frames stand for (eeye's smoothing)")
    t.add_argument("--log-every", type=int, default=100)
    t.add_argument("--thermal-interval", type=float, default=1.0, help="thermal sampling period (s)")
    t.add_argument("--vc-interval", type=float, default=5.0,
                   help="how often to ask the Pi firmware (vcgencmd) for its actual clock and throttle flags "
                        "(s, 0: never)")
    t.add_argument("--cooldown-temp", type=float, help="before each method, wait until the SoC is this cool (C)")
    t.add_argument("--cooldown-max", type=float, default=300, help="longest cooldown wait (s, default 300)")
    t.add_argument("--ee-vis", default=str(DEFAULT_EE_VIS), help="the native runner (make -C native)")
    t.add_argument("--cooling", required=True,
                   help="the board's thermal condition, recorded with the run, e.g. bare-open-air, fan, sealed-box")
    t.add_argument("--ambient-c", type=float, help="room or enclosure temperature (C), if measured")
    t.set_defaults(func=cmd_time)

    w = sub.add_parser("warp", help="temporal stability: flow warping error of each method's output")
    w.add_argument("--input", action="append", required=True, help="a video clip; repeat for several")
    w.add_argument("--out", required=True, help="a new or empty directory for the results")
    w.add_argument("--method", action="append", required=True, type=methods.check,
                   help="repeat for several (raw is always scored, as the reference)")
    w.add_argument("--size", default="1280x720", help="WxH, both even (default 1280x720)")
    w.add_argument("--max-input-frames", type=int, default=60, help="frames per clip, from its start (default 60)")
    w.add_argument("--fps", type=float, help="capture rate for eeye's smoothing (default: the clip's own)")
    w.add_argument("--threads", type=int, default=2)
    w.add_argument("--ee-vis", default=str(DEFAULT_EE_VIS), help="the native runner (make -C native)")
    w.set_defaults(func=cmd_warp)

    e = sub.add_parser("enhance", help="one method over a whole image sequence, to disk (input for VO runs)")
    e.add_argument("--input", required=True, help="a folder of images, in name order")
    e.add_argument("--out", required=True, help="a new or empty directory; frames go to OUT/images/")
    e.add_argument("--method", required=True, type=methods.check)
    e.add_argument("--fps", type=float, required=True, help="the sequence's frame rate (eeye's smoothing)")
    e.add_argument("--threads", type=int, default=1)
    e.add_argument("--max-frames", type=int, help="only the first N (for tests)")
    e.add_argument("--hash-inputs", action="store_true", help="record each input file's sha256 in run.json")
    e.add_argument("--ee-vis", default=str(DEFAULT_EE_VIS), help="the native runner (make -C native)")
    e.set_defaults(func=cmd_enhance)

    q = sub.add_parser("fullref", help="full-reference quality (SSIM, PSNR, CIEDE2000) on degraded/reference pairs")
    q.add_argument("--pairs", required=True, help="CSV with id,scene,degraded,reference (paths may be relative to it)")
    q.add_argument("--out", required=True, help="a new or empty directory for the results")
    q.add_argument("--method", action="append", required=True, type=methods.check,
                   help="repeat for several (raw is always scored, as the reference)")
    q.add_argument("--threads", type=int, default=4)
    q.add_argument("--save-images", action="store_true", help="write each output to OUT/images/METHOD/ID.png")
    q.add_argument("--log-every", type=int, default=50)
    q.add_argument("--ee-vis", default=str(DEFAULT_EE_VIS), help="the native runner (make -C native)")
    q.set_defaults(func=cmd_fullref)

    s = sub.add_parser("vo-settings", help="ORB-SLAM3 monocular settings from a Kalibr camera file (AQUALOC)")
    s.add_argument("--calib", required=True, help="e.g. harbor_calibration_files/harbor_camera_calib.yaml")
    s.add_argument("--fps", type=float, required=True, help="the sequence's frame rate")
    s.add_argument("--out", required=True, help="the settings YAML to write (must not exist)")
    s.set_defaults(func=cmd_vo_settings)

    v = sub.add_parser("vo-score", help="ATE (Sim(3)-aligned) and coverage of a mono_folder run")
    v.add_argument("--run", required=True, help="a mono_folder output directory")
    v.add_argument("--gt", required=True, help="AQUALOC new_*_colmap_traj_sequence_NN.txt")
    v.add_argument("--csv", required=True, help="the sequence's image CSV (maps frame index to timestamp)")
    v.add_argument("--log", help="the run's console output, for map merges (default: RUN.log, if present)")
    v.set_defaults(func=cmd_vo_score)

    vt = sub.add_parser("vo-table", help="the frozen VO report from a run_matrix.sh output folder")
    vt.add_argument("--matrix", required=True, help="the run_matrix.sh output folder")
    vt.add_argument("--site", required=True, choices=["harbour", "archaeo"])
    vt.add_argument("--seqs", required=True, help='e.g. "02 03 05 06 07"')
    vt.add_argument("--methods", required=True, help='e.g. "raw he clahe eeye"')
    vt.add_argument("--reps", type=int, required=True, help="repeats per sequence and method")
    vt.add_argument("--score", action="store_true", help="first score finished runs that have no score.json")
    vt.add_argument("--data", help="the site's AQUALOC folder (reference trajectories, image CSVs), for --score")
    vt.add_argument("--out", required=True, help="a new folder for the tables")
    vt.set_defaults(func=cmd_vo_table)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
