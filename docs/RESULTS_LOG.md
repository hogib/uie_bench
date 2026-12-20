# Results log

Dated record of what was run, what came out, and what it rules in or out. Newest last. Run folders are under
`runs/` on the laptop (gitignored) unless another host is named. **Provenance:** entries drafted by Claude
(Opus 5.5) from the runs they cite; record this for the IEEE AI disclosure.

## 2026-12-18 — VO on AQUALOC harbour, development sequences 01 and 04

**Setup.** ORB-SLAM3 monocular (KannalaBrandt8 fisheye, settings from the Kalibr file), headless runner
`vo/orbslam3/mono_folder`, frames fed at the recorded 20 fps, 4 runs in parallel at `nice 19` on udap2. Enhanced
sequences come from `uie-bench enhance` (one pass per sequence, so eeye's temporal state is continuous). Score:
ATE RMSE after Sim(3) Umeyama alignment against the COLMAP reference (one pose per 5 frames), always with coverage,
because `SaveTrajectoryEuRoC` keeps only the largest map. The reference has no stated accuracy (Ferrera 2019:
reprojection error 0.69–0.90 px only), so centimetre differences are leads, not results.

**Dev matrix** (`runs/2026-12-18-vo-dev-matrix`, commit 7b6f3f0; 2 sequences × raw/HE/CLAHE/eeye × 5 runs, 40/40
finished). ATE RMSE in metres, median [range]:

| | #01 (all methods: 99.7 % tracked, 1 map, no loss) | #04 (haze and collision at frames ~1959–2270) |
|---|---|---|
| raw | 0.132 [0.099–0.152] | loses track, 2 maps, merged 5/5; coverage 97.7 %; 0.034–0.088 |
| HE | 0.122 [0.110–0.153] | loses track, never merged (0/5); coverage 51.6 % |
| CLAHE | 0.090 [0.080–0.109] | merged 4/5 (coverage 98.7 %) |
| eeye | 0.110 [0.031–0.130] | **r1, r5 never lose track and are wrong: 3.25 / 3.47 m**; r2–r4 lose track, not merged |

- CLAHE is below raw on #01 in 23 of 25 run pairs, by about 4 cm. Lead only (see the reference caveat).
- No loop closure fired in any run. ORB-SLAM3 time per frame: about 11 ms raw, 13–14 ms enhanced.

**Silent failure check added to `vo-score`** (commit 5ffdd7e): lost episodes, maps, merges, loops, and the
path-length ratio (estimated / true, after alignment) per 15 s window; a window outside [0.5, 2] is "off". On the dev
matrix only eeye r1 and r5 on #04 have windows off (7/14 each, minimum ratios 0.14 and 0.01). Every other run has
0 windows off, ratios 0.90–1.11, except eeye r2 on #04, minimum 0.58 (close to the cut-off).

**What the eeye failures are not:**
1. *The static dark corner* (`runs/2026-12-18-vo-h04-cornermask`): top-right corner inpainted (disc r = 64 px,
   OpenCV TELEA) in raw and eeye, 5 runs each. Masked eeye still fails silently in 3/5 (ATE 1.2–3.5 m). Masked raw
   behaves like raw (4/4 lose track once, merge, 4–7 cm). One masked raw run crashed inside ORB-SLAM3 (Sophus
   `SO3::exp` NaN abort, status 134), the only crash in 61 ORB-SLAM3 runs so far.
2. *A handful of clustered points* (`runs/2026-12-18-vo-h04-tracked`, commit e05dbfe, which logs per-frame
   keypoints, inlier map points and their spread over an 8×8 grid): raw has 0 tracked points from frame 1959 and
   loses track. The eeye runs that fail silently hold **30–100 inliers over 10–25 of 64 cells** through the whole
   haze. Figure: `runs/2026-12-18-vo-h04-tracked/tracked_haze.png`. This batch: eeye 3/5 silent (r1, r2, r5:
   3.5 m, path ratio 0.01–0.06), raw 0/5.
3. *Features fixed in the image* (sensor pattern, port dust): ORB matches between frames 5 apart in the haze move
   21–26 px, none under 1 px, for raw, HE, CLAHE and eeye alike.

**Not shown, plausible:** points triangulated in haze with poor depth let the monocular scale collapse. A strict
ratio-test matcher finds only 7–14 matches per pair in eeye's haze frames, against ORB-SLAM3's 30–100 guided matches.

**Result as it stands.** On #04, unmasked eeye fails silently in 5 of 10 runs (both batches); raw in 0 of 14
(including masked raw). Enhancement can keep a tracker running through haze where it would otherwise stop, and the
trajectory it then produces can be wrong by metres while the tracker reports OK. Without the path-ratio check this
would be scored as full coverage.

## 2026-12-18 — Pi 4: bare board, then the cooler

**Bare-board sustained run** (Pi `~/uie_bench/runs/2026-12-18-sustained-bare`, copied to `runs/`; 1280×720, 4
threads, 10 min per method, `--cooling bare-open-air`, Brackish input as the latency runs). Stopped by hand after
HE, as intended (the bare board is not a paper condition; the sealed box is the worst case), so the folder has no
DONE; raw and HE are complete.

| Method | fps, first 30 s | fps, last 60 s | Peak | Soft limit (flag 0x8) |
|---|---|---|---|---|
| raw (copy) | 929 | 928 | 64 °C | never |
| HE | 122.5 | 113.5 (−7 %) | 84 °C | from 265 s, then on for the rest; clock down to 1629 MHz |

HE also steps down ~3 % at about 80 s, at 73 °C, before any flag. Cause not known; compare with the cooled run.

**Cooler fitted** about 21:20 (heatsink + fan; model and fan pin to record). Fitted with the board powered, then
rebooted at 21:28 so `get_throttled` starts at `0x0`. Idle temperature fell from 47 °C (bare) to 37–38 °C.
First cooled latency set (`runs/2026-12-18-light-cooled` on the Pi): same medians as bare within 1–2 %, as expected
for 600-frame runs; temperature after CLAHE 51.6 °C against 65.7 °C bare; the whole set took 49 s against 5 min 18 s,
the difference being cooldown waits. Cooled latency (4 sets) and sustained runs: `runs/2026-12-18-cooled.sh` on
the Pi, log `runs/2026-12-18-cooled.log`.

**Correction (2026-12-19): the fan was miswired from fitting until about 22:37.** The user moved the red lead to
pin 4 (5 V) then; the temperature in the grey-world + CLAHE run fell from 61 to 54 °C from 170 s into it, under the
same load. So these 2026-12-18 runs are **"heatsink, fan miswired"** (fan state unknown: off, or slow), not the cooled
condition: all `2026-12-18-light-cooled*` and `2026-12-18-mobileie-cooled` latency runs, and the sustained raw, HE,
CLAHE, grey-world and grey-world + CLAHE. Sustained eeye, MobileIE@256 and FUnIE-GAN@256 ran with the fan working.
The affected runs are repeated with the fan on 5 V in `2026-12-19-*` (`runs/2026-12-19-cooled-rerun.sh` on the Pi,
label `heatsink-fan-5v`). Idle temperature: 47 °C bare, 37–38 °C miswired, 33.6 °C with the fan on 5 V.

**Cooled sustained runs, as first recorded** (`runs/2026-12-18-sustained-cooled`, finished 23:15; `get_throttled` still `0x0` at the
end, so no throttle or soft-limit event since the reboot). Rate in the last minute against the first 30 s, peak
temperature:

| Method | fps (wall, `summary.json`) | Rate change | Peak |
|---|---|---|---|
| raw (copy) | 930 | 0 % | 57 °C |
| HE | 121 | 0 % (bare: −7 %, 84 °C) | 69 °C |
| CLAHE | 67.0 | −1.5 %, after ~480 s, clock at 1800 MHz | 73 °C |
| grey-world | 354 | 0 % | 59 °C |
| grey-world + CLAHE | 56.6 | 0 % | 63 °C, then falling to 54 °C from ~200 s under the same load (the fan being rewired, see the correction above) |
| eeye | 358 | 0 % | 59 °C |
| MobileIE@256 | 13.2 | 0 % | 55 °C |
| FUnIE-GAN@256 | 2.9 | 0 % | 59 °C |

With the fan nothing throttles in 10 minutes and the hottest method (CLAHE) stays 7 °C under the soft limit. The bare
board's early 3 % HE step at 80 s does not occur with the fan, and the clock was at 1800 MHz then, so it is thermal
but not a clock cap; cause not established. Figure: `runs/2026-12-18-sustained-bare-vs-cooled.png`.

**Cooled sustained runs, fan on 5 V** (`runs/2026-12-19-sustained-cooled`, 00:45–01:35 on 2026-12-19, start at
idle 33.6 °C; `get_throttled` `0x0` at the end). Raw, HE, CLAHE, grey-world and grey-world + CLAHE are from this
rerun; eeye, MobileIE@256 and FUnIE-GAN@256 from 2026-12-18, which ran with the fan working.

| Method | fps (wall, `summary.json`) | Rate change, last 60 s vs first 30 s | Peak, 5 V | Peak, miswired | Peak, bare |
|---|---|---|---|---|---|
| raw (copy) | 928 | 0 % | 47 °C | 57 °C | 64 °C |
| HE | 121.5 | 0 % (bare: −7 %) | 54 °C | 69 °C | 84 °C |
| CLAHE | 66.4 | 0 % | 58 °C | 73 °C | – |
| grey-world | 354 | 0 % | 51 °C | 59 °C | – |
| grey-world + CLAHE | 56.4 | 0 % | 56 °C | 63 °C | – |
| eeye | 358 | 0 % | 59 °C | – | – |
| MobileIE@256 | 13.2 | 0 % | 55 °C | – | – |
| FUnIE-GAN@256 | 2.9 | 0 % | 59 °C | – | – |

"0 %" is within ±0.5 %. With the fan on 5 V every method runs 10 minutes at 1800 MHz with no flag, and the hottest
(eeye, FUnIE-GAN@256) peak about 21 °C under the soft limit. The miswired runs reached the same frame rates, so the
2026-12-18 fps numbers stand; only their temperatures overstate the cooled condition. Raw starts at 47 °C and cools
to 43 °C: the cooldown gate is 50 °C, above what the fan holds a copy loop at. Figure:
`runs/2026-12-19-sustained-bare-vs-cooled.png` (bare = `2026-12-18-sustained-bare`; cooled = the five rerun methods
plus the three 2026-12-18 ones, combined through a folder of symlinks, since the script takes one folder per
condition).

**Latency, fan on 5 V** (`2026-12-19-light-cooled{,-rep1..3}`, `-light-cooled-funiegan256{,-rep1..3}`,
`-mobileie-cooled`). Median p50 over the four repetitions against bare (2026-12-17): within 1 % for every light
method, MobileIE@256 76.4 vs 76.2 ms, MobileIE (full size) 870 vs 880 ms; FUnIE-GAN@256 347 vs 336 ms (+3 %, repetition
p50s 340–354 vs 332–345 ms). The miswired runs agree with both within the same margins. As expected, cooling does not
change short-run latency; it only matters for sustained load.

Figure script: `scripts/fig_sustained.py` (frame rate relative to the first 30 s and SoC temperature, per method,
one line per condition).

## 2026-12-19 — Full-reference scoring: pipeline check on UIEB (development data)

**Purpose:** check `uie-bench fullref` end to end before the freeze, on every frozen method, so 3D TURBID can be
scored mechanically. Not a result for the paper: UIEB is development data, its references were chosen among
enhanced outputs, and MobileIE was trained on it.

**Run:** `runs/2026-12-19-uieb-fullref` (laptop, `nice 19`, 4 threads, 63 min; code of 4b095bd, run from the
uncommitted tree just before that commit). 890 pairs from `~/data/uieb/{raw,reference}-890` (`runs/2026-12-19-uieb-pairs.csv`),
all the same size, none excluded; 8,900 scores, none missing or infinite.

| Method | SSIM (luma), median | PSNR (dB) | CIEDE2000 | Beats raw on SSIM / PSNR / CIEDE2000 (of 890) |
|---|---|---|---|---|
| raw | 0.873 | 16.72 | 14.34 | — |
| HE | 0.863 | 15.86 | 15.74 | 418 / 378 / 317 |
| CLAHE | 0.901 | 17.40 | 13.68 | 575 / 565 / 533 |
| grey-world | 0.693 | 13.49 | 19.30 | 45 / 145 / 250 |
| grey-world + CLAHE | 0.883 | 15.89 | 15.51 | 434 / 330 / 384 |
| eeye (still) | 0.934 | 20.05 | 11.28 | 640 / 663 / 652 |
| MobileIE@256 | 0.793 | 21.32 | 8.94 | 310 / 735 / 744 |
| MobileIE | 0.956 | 22.49 | 8.26 | 793 / 781 / 762 |
| FUnIE-GAN@256 | 0.689 | 16.62 | 16.07 | 5 / 422 / 368 |
| FUnIE-GAN | 0.843 | 17.02 | 15.73 | 204 / 457 / 375 |

**What it shows about the pipeline:**
- MobileIE, trained on UIEB, scores best by far, as it should if the model's colour order, value range and resizing
  are wired correctly; a channel swap would have sunk it.
- Resizing to 256 and back costs SSIM heavily (MobileIE 0.956 → 0.793, FUnIE-GAN 0.843 → 0.689) while PSNR and
  colour difference hold: the round trip blurs structure, not colour.
- The 72 odd-width images: eeye with the one-column padding rule against eeye on the image cropped to even width
  differ by 0.05–0.18 grey levels on average (max 5) over 8 images, through the image statistics. The rule is
  sound. Odd-width images gain less over raw for CLAHE too, which never pads, so that is their content.

The scoring code is ready for 3D TURBID.

## 2026-12-19 — VO pipeline check on AQUALOC archaeological dev sequence 06

**Purpose:** check the second VO site end to end (camera settings, image format, enhancement, ORB-SLAM3, scoring)
before the freeze. Nothing was tuned on it and it is not reported.

**Run:** udap2, `uie_bench_runs/2026-12-19-vo-a06-dev.sh` (bench 7525306 plus the SITE change to `run_matrix.sh`,
committed afterwards as 451de3a); settings sha256 `22b17fb426f484d5`, runner `79dd6e48bb0f0f2f`. HE, CLAHE, eeye
enhanced the 3,385 frames in under a minute each; 40 ORB-SLAM3 runs (raw, HE, CLAHE, eeye × 10), 4 at a time,
12:55–13:27; **40/40 finished, no crash**. Scored on the laptop, `runs/2026-12-19-vo-a06-dev/*/score.json`.

| | Coverage, median [range] | ATE (m), median [range] | Runs that lost track | Runs with path windows off |
|---|---|---|---|---|
| raw | 0.99 [0.79–0.99] | 0.13 [0.03–0.97] | 2 | 0 |
| HE | 0.64 [0.26–0.99] | 0.03 [0.03–0.86] | 9 | 1 (r5, which also lost track) |
| CLAHE | 0.99 [0.36–0.99] | 0.09 [0.03–4.39] | 2 | 2 (r2 never lost track, 11/12 off, ATE 4.4 m; r4) |
| eeye | 0.61 [0.28–0.99] | 1.09 [0.03–4.38] | 7 | 6 (r2, r8 never lost track, 10–11/12 off, ATE 4.2–4.4 m; r1, r5, r7, r9) |

**What it shows about the pipeline:**
- Initialisation, tracking and scoring work with this camera (PinHole settings) and image format; 9–12 path
  windows per run, so the gap-limit fix (1bc148c) was needed and works. Without it no window would have been
  scored.
- The silent-failure check fires here too: runs with full coverage and the tracker never lost, whose path collapses
  (ratios down to 0.05). No loop closure or map merge fired in any run.
- Raw ATE spreads from 3 cm to 0.97 m at full coverage with every path window in range: drift that the path check
  does not flag and ATE does. Short-coverage runs have small ATE: coverage must sit beside ATE, as the protocol says.

No change to the protocol follows from this. The archaeological site is ready for the frozen test runs.

## 2026-12-19 — 3D TURBID: full-reference quality on held-out stills (test)

**Purpose:** the frozen quality test (docs/FREEZE.md §3). First run of any method on 3D TURBID: the split
(`splits/3dturbid.json`, e18d93f) was committed before it.

**Run:** udap2, `uie_bench_runs/2026-12-19-3dturbid-fullref`, `uie-bench fullref` at the `freeze` commit 07a7c1d,
clean tree; 8 threads, 14:15–15:10. Pairs file sha256 `6d6a7c1f5d70696d…`; all 120 input hashes in `run.json` match
the split. 60 pairs (Chlorophyll front view 21, DeepBlue 20, Milk 19; the Chlorophyll side view is excluded by the
split, no reference), all the same size as their reference, none excluded; 600 scores. Fetched to
`runs/2026-12-19-3dturbid-fullref-udap2`.
- A first attempt on the laptop was stopped at 20 of 60 pairs (18 GB resident at 9.5 megapixels, against the rule
  that heavy work goes to udap2); kept as `runs/2026-12-19-3dturbid-fullref` with a `STOPPED` file. On the 234 rows
  both runs scored, 218 agree to all six printed digits; 16, all networks, differ in the last digit (at most 2e-5),
  which is ONNX Runtime on two CPUs.
- `--save-images` wrote nothing in either run (bug fixed after the freeze, see docs/FREEZE.md). Scores are unaffected.

**Pooled over the three scenes:**

| Method | SSIM (luma), median [IQR] | PSNR (dB) | CIEDE2000 | Beats raw on SSIM / PSNR / CIEDE2000 (of 60) |
|---|---|---|---|---|
| raw | 0.833 [0.755–0.923] | 20.0 [12.6–26.0] | 9.9 [5.0–23.2] | — |
| HE | 0.695 [0.444–0.762] | 12.5 [10.9–14.2] | 17.6 [14.0–24.7] | 0 / 0 / 0 |
| CLAHE | 0.834 [0.706–0.885] | 20.4 [13.5–23.2] | 7.9 [6.4–21.8] | 14 / 40 / 42 |
| grey-world | 0.832 [0.337–0.922] | 19.7 [8.6–25.2] | 10.9 [6.2–31.3] | 11 / 1 / 6 |
| grey-world + CLAHE | 0.835 [0.419–0.892] | 20.7 [9.4–23.4] | 8.5 [6.2–29.2] | 15 / 21 / 18 |
| eeye (still) | 0.819 [0.725–0.872] | 19.2 [17.9–20.3] | 9.8 [7.9–11.9] | 12 / 20 / 32 |
| MobileIE@256 | 0.836 [0.820–0.846] | 19.4 [17.4–22.7] | 9.8 [7.9–14.7] | 26 / 26 / 27 |
| MobileIE | 0.834 [0.777–0.910] | 19.3 [17.3–21.4] | 10.4 [7.3–15.3] | 28 / 20 / 22 |
| FUnIE-GAN@256 | 0.823 [0.774–0.845] | 17.6 [14.4–18.8] | 21.5 [20.9–23.8] | 19 / 20 / 0 |
| FUnIE-GAN | 0.812 [0.768–0.909] | 18.5 [14.1–19.9] | 20.6 [18.3–24.8] | 20 / 20 / 0 |

**Per scene** (medians; beats raw on SSIM/PSNR/ΔE):

| Method | Chlorophyll-front (n=21): SSIM / PSNR / ΔE, beats raw | DeepBlue (n=20): SSIM / PSNR / ΔE, beats raw | Milk (n=19): SSIM / PSNR / ΔE, beats raw |
|---|---|---|---|
| raw | 0.903 / 26.7 / 4.7 | 0.743 / 11.7 / 25.0 | 0.874 / 19.7 / 10.2 |
| HE | 0.752 / 14.4 / 13.9; 0/0/0 | 0.253 / 10.7 / 27.2; 0/0/0 | 0.749 / 12.3 / 18.1; 0/0/0 |
| CLAHE | 0.862 / 23.8 / 6.0; 2/7/8 | 0.646 / 12.5 / 24.1; 0/20/20 | 0.884 / 20.5 / 8.0; 12/13/14 |
| grey-world | 0.903 / 26.3 / 4.9; 10/0/6 | 0.271 / 8.2 / 32.5; 0/0/0 | 0.871 / 19.4 / 11.2; 1/1/0 |
| grey-world + CLAHE | 0.865 / 24.1 / 5.9; 2/7/8 | 0.341 / 8.6 / 31.3; 0/0/0 | 0.895 / 21.0 / 8.8; 13/14/10 |
| eeye (still) | 0.868 / 20.3 / 7.5; 0/0/1 | 0.674 / 18.2 / 13.3; 2/20/20 | 0.853 / 18.3 / 9.8; 10/0/11 |
| MobileIE@256 | 0.843 / 23.1 / 7.4; 6/6/6 | 0.802 / 15.6 / 18.1; 20/20/20 | 0.861 / 19.3 / 10.1; 0/0/1 |
| MobileIE | 0.898 / 21.7 / 6.6; 2/0/2 | 0.724 / 15.5 / 18.6; 13/20/20 | 0.896 / 19.0 / 10.7; 13/0/0 |
| FUnIE-GAN@256 | 0.839 / 18.9 / 20.8; 0/0/0 | 0.764 / 12.8 / 25.9; 18/20/0 | 0.845 / 17.6 / 21.5; 1/0/0 |
| FUnIE-GAN | 0.892 / 20.0 / 18.2; 0/0/0 | 0.752 / 12.9 / 26.2; 20/20/0 | 0.857 / 18.3 / 20.8; 0/0/0 |

**What it shows:**
- The scenes differ in kind. Chlorophyll and Milk start near the reference and degrade steadily along the
  series (raw PSNR 39 → 21 dB and 36 → 17 dB). DeepBlue has a strong colour cast from its first image
  (raw PSNR 13 dB, ΔE 22) that changes little. The pooled medians mix the two and barely separate the methods.
- **Where they help:** on Chlorophyll and Milk, no method beats raw on colour difference before Chlorophyll image 14
  or Milk image 7; on the mildly degraded images every method costs fidelity. From there CLAHE wins on every later
  image of both scenes, eeye on every image from Milk a10 but only the last Chlorophyll image, MobileIE@256 from
  Chlorophyll 16 and on Milk only a11; grey-world + CLAHE wins on Milk 7 to a16 and loses again on the last four.
- **DeepBlue:** eeye beats raw on PSNR and ΔE in all 20 pairs and has the lowest colour difference of any method
  (ΔE 13.3 against raw 25.0), but beats raw on SSIM in only 2. MobileIE@256 is the only method that beats raw on
  all three in all 20. CLAHE improves PSNR and ΔE slightly, never SSIM. Grey-world, alone or before CLAHE, makes the
  cast worse (ΔE 31–33, SSIM 0.27–0.34).
- **HE** is worse than raw on every pair and every metric.
- **FUnIE-GAN** never improves colour difference (ΔE 18–26 in every scene, against raw's 4.7 on Chlorophyll): its
  output has a colour balance of its own, far from this reference.
- Resizing to 256 and back narrows each network's spread: MobileIE@256 has the tightest SSIM IQR of all
  (0.820–0.846), lower than full size on the clean end, higher on DeepBlue.

## 2026-12-19 — Pi 4: FUnIE-GAN at 1280×720 with the heatsink and fans; bare-board results out of the paper

**Run** (Pi `~/uie_bench/runs/2026-12-19-funiegan-full-cooled-rep{1,2,3}`, copied to `runs/`; script
`runs/2026-12-19-funiegan-full-cooled.sh`, log `runs/2026-12-19-funiegan-full-cooled.log`; 17:44–18:10). Same
arguments as the MobileIE repeats: Brackish timing clip, 1280×720, 4 threads, `--warmup 5 --frames 100`,
`--cooling heatsink-fan-5v`, cooldown to 50 °C. Pi checkout `4306d58`, as for every earlier timing run.

| repetition | p50 (ms) | p99 (ms) | CPU ms/frame | peak °C |
|---|---|---|---|---|
| rep1 | 4931.9 | 5020.6 | 17459 | 56.0 |
| rep2 | 4784.1 | 4874.0 | 17128 | 57.5 |
| rep3 | 4912.2 | 4996.4 | 17525 | 57.5 |
| **median** | **4912.2** | **4996.4** | **17459** | |

`get_throttled` 0x0 before and after every repetition, and 1800 MHz throughout. The only earlier full-size run
(2026-12-17, bare board, 5234 ms) was throttled to as little as 900 MHz at 85 °C. With the fan the time is 14.3× that
at 256×256 (343.8 ms) for 14.4× the pixels after padding to 1280×736.

**Paper decision (H. Oğuz Bolat):** the bare board is not a paper condition, so no bare-board result is reported.
Table I is now the medians of the three cooled repetitions (`2026-12-19-light-cooled-rep{1,2,3}`,
`-light-cooled-funiegan256-rep{1,2,3}`, `-mobileie-cooled-rep{1,2,3}`, and the runs above). Every one ran at
1800 MHz with `get_throttled` 0x0. The bare-board latency and sustained runs above stay in this log as development
records.

## 2026-12-19 — VO on AQUALOC harbour, held-out sequences 02, 03, 05, 06, 07 (test)

**Run:** udap2, checkout clean at `freeze` (`07a7c1d`), ORB-SLAM3 `4452a3c` through `vo/orbslam3/mono_folder.cc`,
KannalaBrandt8 settings. Driver `2026-12-19-vo-test.sh harbour "02 03 05 06 07"`, 15:12–18:35, 4 runs in parallel at
nice 19. Methods raw, HE, CLAHE and the electric-eye correction, 10 repeats each: 200 runs, every one finished, no
crash. Results copied to `runs/2026-12-19-vo-test-harbour/` (run folders, without the enhanced images).

**Scoring:** `uie-bench vo-table --score --site harbour --data ~/data/Harbor_sites_sequences` on the laptop at
`f6f5bbe` (clean; scoring code unchanged since the freeze), output `runs/2026-12-19-vo-test-harbour-table/`:
200 scored, 0 crash, 0 unscored, 0 missing. `vo_table.json` holds the sha256 of every run's `score.json`. Sim(3)
Umeyama ATE; a run is a silent failure if any 15-s window's path-length ratio leaves [0.5, 2]. ATE is the median
and range over the runs that did not fail silently (n in brackets).

| seq | method | silent | lost | loops | coverage med [min–max] | ATE m, median [min–max] (n) |
|---|---|---|---|---|---|---|
| 02 | Raw | 0 | 0 | 1 | 1.00 [1.00–1.00] | 0.051 [0.047–0.057] (10) |
| 02 | HE | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.069 [0.055–0.073] (10) |
| 02 | CLAHE | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.046 [0.040–0.057] (10) |
| 02 | Electric-eye | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.049 [0.044–0.060] (10) |
| 03 | Raw | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.009 [0.008–0.010] (10) |
| 03 | HE | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.009 [0.007–0.018] (10) |
| 03 | CLAHE | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.009 [0.008–0.010] (10) |
| 03 | Electric-eye | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.009 [0.008–0.011] (10) |
| 05 | Raw | 0 | 0 | 9 | 1.00 [1.00–1.00] | 0.045 [0.041–0.200] (10) |
| 05 | HE | 0 | 0 | 6 | 1.00 [1.00–1.00] | 0.125 [0.110–0.141] (10) |
| 05 | CLAHE | 0 | 0 | 1 | 1.00 [1.00–1.00] | 0.131 [0.117–0.140] (10) |
| 05 | Electric-eye | 0 | 0 | 4 | 1.00 [1.00–1.00] | 0.130 [0.063–0.145] (10) |
| 06 | Raw | 0 | 0 | 0 | 0.99 [0.99–0.99] | 0.019 [0.014–0.027] (10) |
| 06 | HE | 1 | 0 | 0 | 0.99 [0.99–0.99] | 0.018 [0.015–0.025] (9) |
| 06 | CLAHE | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.013 [0.011–0.017] (10) |
| 06 | Electric-eye | 0 | 0 | 0 | 0.99 [0.99–0.99] | 0.016 [0.015–0.021] (10) |
| 07 | Raw | 0 | 10 | 0 | 0.44 [0.43–0.44] | 0.010 [0.006–0.049] (10) |
| 07 | HE | 5 | 10 | 0 | 0.65 [0.46–0.65] | 0.148 [0.045–0.312] (5) |
| 07 | CLAHE | 1 | 10 | 0 | 0.65 [0.65–0.65] | 0.028 [0.017–0.032] (9) |
| 07 | Electric-eye | 2 | 10 | 0 | 0.65 [0.46–0.65] | 0.050 [0.027–0.395] (8) |

"lost" counts runs in which ORB-SLAM3 lost track at least once; "loops" counts runs with at least one loop closure.

**Findings:**
- **02, 03, 06:** no method changes the outcome much. Every run covers the whole reference, and the medians differ by
  at most 2.3 cm (HE worse on 02: 0.069 m against raw's 0.051 m).
- **05:** every enhancement roughly triples the median error, 0.045 m raw against 0.125–0.131 m. Raw closed a loop in
  9 of 10 runs, HE in 6, the electric-eye correction in 4 and CLAHE in 1, but loop closure does not explain the gap.
  Enhanced runs that closed a loop still had 0.115–0.145 m, except one electric-eye run (0.063 m). Raw's two high runs
  are r4 (0.157 m, its only run without a loop closure) and r3 (0.200 m, with one). The cause is a scale
  break, below.
- **07:** every run of every method loses track. Raw keeps 44 % of the reference; every enhancement keeps up to 65 %,
  but brings silent failures: HE 5 of 10, the electric-eye correction 2, CLAHE 1, raw none. Coverage differs, so the
  ATEs on 07 cover different stretches and are not comparable across methods.
- On this site enhancement never improves the error where raw tracks, and where it lengthens the track it adds
  trajectories that go wrong while the tracker reports success.

**Sequence 05 diagnosis** (after scoring; changes no result). `scripts/vo_scale_profile.py --runs
runs/2026-12-19-vo-test-harbour --prefix h05 --segments 16`, with the sequence's reference and image CSV:
- **Local tracking is equally good.** Each 11-s segment aligned alone is within 1–4 mm of the reference for every
  method, except the stretch from 43 to 65 s (9–26 mm for all methods) and HE's last segment (92 mm).
- **The scale breaks at 43–65 s.** Relative to the scale of the run's second half, raw's first 43 s run at 1.01–1.02;
  HE, CLAHE and the electric-eye correction run at 1.05–1.09. After 65 s every method's scale is steady. One Sim(3)
  for the whole run cannot fit both parts, so the enhanced runs' error is 0.19–0.26 m at both ends (the sequence
  starts and ends 0.36 m apart) against 0.03–0.05 m for raw.
- **It explains the runs.** Over all 40 runs, the scale of the first quarter relative to the rest correlates with the
  ATE at r = 0.90. Raw's two high runs (0.157, 0.200 m) are its two with a 6–7 % break; the one good enhanced run,
  electric-eye r3 (0.063 m), is the only enhanced run with a small one (1.6 %). Loops that were detected did close:
  the estimated start-to-end distance is 0.30–0.36 m in every run with a loop, as in the reference.
- **The stretch is poor in texture.** Around 45–55 s the camera is higher above the seabed and the frames are hazy:
  variance of the Laplacian 29–48 at frames 900–1100 against 133–298 at frames 300 and 1500. Tracked features dip
  there for raw, CLAHE and the electric-eye correction (median 267–281 per eighth of the sequence, against 296–388
  elsewhere); HE stays at 301–342 throughout. Over the whole sequence the enhanced runs track about 10 % fewer features
  than raw (median 319–334 against 365). Why enhancement shifts the scale more across this stretch is not
  established.

**Sequence 07 diagnosis** (after scoring; changes no result). `scripts/vo_track_events.py --runs
runs/2026-12-19-vo-test-harbour --prefix h07`, with the sequence's reference and image CSV. Times from the first frame:
- **37 s:** every run of every method loses track, as a dark structure fills most of the view (frame at 37 s: mean
  48, half the frame black). ORB-SLAM3 starts a new map at 40 s, and that is the map every run saves.
- **89 s:** hazy open water with almost no texture (variance of the Laplacian 25 at 88–89.5 s, against 130–640 at
  45–75 s). Every raw run loses track at 88.7–89.5 s, so its map covers 40–89 s (coverage 0.43–0.44). 26 of 30
  enhanced runs track through it to the end (HE 7, CLAHE 10, electric-eye 9; coverage 0.65); the other 4 (HE 3,
  electric-eye 1) lose track at 91–92 s (coverage 0.46).
- **100–113 s:** in the runs that tracked through, the path ratio of the last window is 0.05–0.66 in all 7 HE runs,
  0.31–0.54 in 4 of 9 electric-eye runs and 0.33 in 1 of 10 CLAHE runs; the other runs stay at 0.98–1.02. Eight
  fall below 0.5 and are the silent failures in the table (HE 5, electric-eye 2, CLAHE 1). Four more (HE 0.63 and
  0.66, electric-eye 0.51 and 0.54) stay just inside the threshold, with ATE 0.27–0.40 m against 0.02–0.05 m for the
  runs that keep their path.
- So enhancement keeps the tracker running through a stretch where raw stops, but what it tracks there is often
  wrong: the trajectory after it loses most of its scale. The path-ratio windows of `score.json` are counted from the
  start of the saved map (40 s here), so `start_s` 60 is 100 s on the sequence's clock.

## 2026-12-17 — Warping error on 15 Brackish clips (logged 2026-12-19)

This run is the source of the paper's Table III. It was not logged when it ran; the number check of 2026-12-19
found the gap. Logged now from the run's own files; no number was recomputed by other code.

**Run:** laptop, `uie-bench warp`, `runs/2026-12-17-warp-brackish-15clips/` (`warp.csv`, `per_pair.csv`,
`run.json`), 19:45–20:04 UTC. Fifteen Brackish clips, three from each of the five categories evenly spaced in name
order, first 60 frames at 1280×720; flow OpenCV DIS and a forward-backward occlusion mask, both from the raw frames
and used for every method.

**Code:** `run.json` records `b8c13b5` with a dirty tree (`cli.py`, `methods.py` changed; `quality.py` and its
test not yet tracked). That work was committed as `78b3d5e` at 19:53 UTC, eight minutes after the run started. No
file of the methods, the frame loading or the warping error changed between `78b3d5e` and `freeze`, so the methods
are the frozen ones, provided the run's tree matched `78b3d5e`. That last step is not verified; a rerun at `freeze`
would settle it. **Settled 2026-12-20:** the rerun at `freeze` reproduces it (entry of that date).

**Results** (ratio to the raw clip's warping error, median and range over the 15 clips; the mask kept a median
96.9 % of the pixels):

| method | median | range | against |
|---|---|---|---|
| raw resized to 256 and back | 0.53 | 0.45–0.77 | raw |
| grey-world | 0.89 | 0.81–0.92 | raw |
| HE | 2.72 | 2.18–3.87 | raw |
| electric-eye correction | 3.44 | 2.51–4.87 | raw |
| without its filter | 3.58 | 2.75–4.83 | raw |
| grey-world + CLAHE | 3.54 | 2.53–4.03 | raw |
| CLAHE | 3.89 | 2.75–4.42 | raw |
| MobileIE@256 | 1.51 | 0.97–2.76 | raw resized to 256 |
| FUnIE-GAN@256 | 3.11 | 1.94–4.08 | raw resized to 256 |
| MobileIE | 1.59 | 1.01–2.31 | raw |
| FUnIE-GAN | 6.95 | 4.62–9.85 | raw |

The filter over time lowered the electric-eye correction's error by a median 3.7 % against the same correction
without it, on 11 of the 15 clips. Table III of the paper gives the networks at 256 against raw (0.81 and 1.70); the
text gives them against raw resized the same way (1.5 and 3.1).

**Design note:** `docs/STUDY_DESIGN.md` planned Brackish as a supporting row, with AQUALOC as the main video set for
stability. The paper's stability results use Brackish only; AQUALOC is used for visual odometry.

## 2026-12-20 — VO on AQUALOC archaeological site, held-out sequences 01–05, 07–10 (test)

**Run:** udap2, checkout clean at `freeze` (`07a7c1d`), ORB-SLAM3 `4452a3c` through `vo/orbslam3/mono_folder.cc`,
`vo/settings/aqualoc_archaeo_mono.yaml`. Driver `2026-12-19-vo-test.sh archaeo "01 02 03 04 05 07 08 09 10"`,
started 18:39 on 2026-12-19 (enhanced frames written by 19:43), done 09:59 on 2026-12-20 (udap2 local time), 4 runs
in parallel at nice 19. Methods raw, HE, CLAHE and the electric-eye correction, 10 repeats each: 360 runs, 5 crashed
(HE on 05 r10, 07 r5, 09 r3 and r10; electric-eye on 10 r8). Every crash is the same ORB-SLAM3 abort mid-sequence,
a NaN rotation (`Sophus ... SO3::exp failed! omega: -nan`). Crashes count as failed and are not repeated. Results
copied to `runs/2026-12-19-vo-test-archaeo/`.

**Scoring:** `uie-bench vo-table --score --site archaeo --data ~/data/Archaeological_site_sequences` on the laptop at
`b699027` (clean; `vo.py` unchanged since the freeze), output `runs/2026-12-19-vo-test-archaeo-table/`: 355 scored,
5 crash, 0 unscored, 0 missing. Measures as for the harbour test.

| seq | method | finished / crashed | silent | lost | loops | coverage med [min–max] | ATE m, median [min–max] (n) |
|---|---|---|---|---|---|---|---|
| 01 | Raw | 10 / 0 | 3 | 9 | 1 | 0.63 [0.43–1.00] | 0.024 [0.010–0.028] (7) |
| 01 | HE | 10 / 0 | 5 | 10 | 0 | 0.47 [0.42–0.53] | 0.013 [0.011–0.015] (5) |
| 01 | CLAHE | 10 / 0 | 1 | 3 | 0 | 1.00 [0.52–1.00] | 0.151 [0.025–0.452] (9) |
| 01 | Electric-eye | 10 / 0 | 5 | 8 | 0 | 0.53 [0.44–1.00] | 0.219 [0.013–0.531] (5) |
| 02 | Raw | 10 / 0 | 6 | 10 | 0 | 0.36 [0.31–0.60] | 0.011 [0.010–0.021] (4) |
| 02 | HE | 10 / 0 | 1 | 10 | 0 | 0.38 [0.36–0.39] | 0.059 [0.047–0.068] (9) |
| 02 | CLAHE | 10 / 0 | 0 | 10 | 0 | 0.38 [0.37–0.51] | 0.028 [0.015–0.049] (10) |
| 02 | Electric-eye | 10 / 0 | 0 | 10 | 0 | 0.46 [0.37–0.46] | 0.036 [0.026–0.146] (10) |
| 03 | Raw | 10 / 0 | 0 | 10 | 0 | 0.82 [0.82–0.82] | 0.083 [0.071–0.091] (10) |
| 03 | HE | 10 / 0 | 0 | 10 | 0 | 0.82 [0.30–0.83] | 0.079 [0.026–0.097] (10) |
| 03 | CLAHE | 10 / 0 | 0 | 10 | 0 | 0.82 [0.82–0.82] | 0.086 [0.073–0.093] (10) |
| 03 | Electric-eye | 10 / 0 | 0 | 10 | 2 | 0.82 [0.82–0.82] | 0.083 [0.017–0.095] (10) |
| 04 | Raw | 10 / 0 | 10 | 10 | 0 | 0.83 [0.25–0.98] | -- (0) |
| 04 | HE | 10 / 0 | 10 | 10 | 0 | 0.83 [0.45–0.99] | -- (0) |
| 04 | CLAHE | 10 / 0 | 10 | 10 | 0 | 0.90 [0.26–0.90] | -- (0) |
| 04 | Electric-eye | 10 / 0 | 10 | 10 | 0 | 0.90 [0.47–0.90] | -- (0) |
| 05 | Raw | 10 / 0 | 0 | 1 | 0 | 1.00 [0.27–1.00] | 0.078 [0.046–0.119] (10) |
| 05 | HE | 9 / 1 | 1 | 1 | 0 | 1.00 [0.60–1.00] | 0.051 [0.043–0.217] (8) |
| 05 | CLAHE | 10 / 0 | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.028 [0.024–0.033] (10) |
| 05 | Electric-eye | 10 / 0 | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.039 [0.038–0.043] (10) |
| 07 | Raw | 10 / 0 | 0 | 0 | 10 | 1.00 [1.00–1.00] | 0.153 [0.082–0.211] (10) |
| 07 | HE | 9 / 1 | 3 | 9 | 0 | 0.93 [0.92–0.99] | 0.301 [0.237–0.431] (6) |
| 07 | CLAHE | 10 / 0 | 0 | 0 | 10 | 1.00 [1.00–1.00] | 0.142 [0.117–0.186] (10) |
| 07 | Electric-eye | 10 / 0 | 1 | 1 | 9 | 0.99 [0.99–0.99] | 0.195 [0.139–0.241] (9) |
| 08 | Raw | 10 / 0 | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.043 [0.041–0.047] (10) |
| 08 | HE | 10 / 0 | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.138 [0.106–0.170] (10) |
| 08 | CLAHE | 10 / 0 | 0 | 0 | 0 | 0.99 [0.99–0.99] | 0.047 [0.043–0.058] (10) |
| 08 | Electric-eye | 10 / 0 | 0 | 0 | 0 | 0.98 [0.98–0.98] | 0.049 [0.044–0.054] (10) |
| 09 | Raw | 10 / 0 | 10 | 1 | 0 | 1.00 [0.78–1.00] | -- (0) |
| 09 | HE | 8 / 2 | 8 | 8 | 0 | 0.72 [0.68–0.79] | -- (0) |
| 09 | CLAHE | 10 / 0 | 10 | 0 | 0 | 1.00 [1.00–1.00] | -- (0) |
| 09 | Electric-eye | 10 / 0 | 10 | 0 | 0 | 1.00 [1.00–1.00] | -- (0) |
| 10 | Raw | 10 / 0 | 10 | 0 | 0 | 1.00 [1.00–1.00] | -- (0) |
| 10 | HE | 10 / 0 | 2 | 10 | 0 | 0.66 [0.63–0.71] | 0.154 [0.117–0.209] (8) |
| 10 | CLAHE | 10 / 0 | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.323 [0.299–0.376] (10) |
| 10 | Electric-eye | 9 / 1 | 0 | 0 | 0 | 1.00 [1.00–1.00] | 0.326 [0.282–0.352] (9) |

**Sequences 04 and 09 are dropped from the comparison** (docs/FREEZE.md, change 2). Every finished run of every method
on them is a silent failure (two HE runs on 09 crashed), each in a window where the reference alone holds the ratio
below 0.5. `scripts/vo_reference_check.py --site archaeo`:

| seq | poses | path / 5-pose moving average | worst 15-s window | spikes | verdict |
|---|---|---|---|---|---|
| 01 | 875 | 1.05 | 1.39 | none | ok |
| 02 | 445 | 1.02 | 1.14 | none | ok |
| 03 | 311 | 0.99 | 1.27 | none | ok |
| 04 | 552 | 1.44 | 2.31 | 61 s, 0.82 m | fail |
| 05 | 183 | 1.05 | 1.28 | none | ok |
| 07 | 528 | 1.01 | 1.36 | none | ok |
| 08 | 377 | 1.00 | 1.41 | none | ok |
| 09 | 316 | 1.08 | 3.20 | 136 s and 147 s, 2.26 m | fail |
| 10 | 693 | 1.01 | 1.20 | none | ok |

The five held-out harbour references all pass (1.01–1.03, worst window 1.07 at most, no spike), so the harbour
results stand.
- **09:** each spike is one reference pose 2.3 m off the track, with its neighbours in line. It adds about 5 m of
  false path to the window at 135 s, and every run's ratio there is 0.32–0.34 (38 of 38 runs that reached it). The
  window at 120 s holds two smaller zigzags (0.36-m steps between 0.18-m ones at 131 and 133 s); there 26 of the 38
  runs fall just below 0.5 (0.491–0.499) and the rest reach 0.547. The estimates follow the reference step for step
  on either side.
- **04:** the reference steps alternate between about 0.13 m and 0.4–0.8 m while the estimates move smoothly, so a
  run that tracks well scores about 0.45. The window at 375 s is below 0.5 in 9 of 10 runs of HE, CLAHE and the
  electric-eye correction, and 8 of raw's. Some runs also collapse for real: windows below 0.1, which the reference's
  jitter (worst window 2.31) cannot cause, in all 10 raw runs, 4 HE (r2, r7, r8, r9), 3 CLAHE (r1, r6, r10) and 1
  electric-eye (r9). Every run is flagged anyway, so 04's error cannot be scored. (Corrected 2026-12-20 after the
  number audit; the first version said the two could not be separated.)

**Findings on the seven remaining sequences:**
- **03, 05, 07, 08:** every method covers most of the reference (0.82 for all on 03; at least 0.93 on the others),
  so the errors compare. On 03 and 08, raw, CLAHE and the electric-eye correction are within 0.7 cm. On 05, CLAHE
  and the electric-eye correction cut raw's error from 0.078 m to 0.028 and 0.039 m, with ranges that do not
  overlap raw's. On 07, CLAHE matches raw (0.142 against 0.153 m) and the electric-eye correction is 4 cm worse
  (0.195 m, one silent failure). HE is the worst on 07 (0.301 m, 3 silent failures, one crash) and 08 (0.138 m
  against 0.043 m).
- **10:** every raw run fails silently in the first window. Its estimated path over the first 15 s is 2.6–3.0 times
  the reference's; per 5-s block after Sim(3) alignment the scale starts at 3.7–4.3, crosses 1 at about 15–20 s, falls to about
  0.5 at 25–40 s (r4, r5 and r6 have a second off window at 30 s, 0.48–0.50) and steadies near 0.9 only after
  about 45 s. (Corrected 2026-12-20 after the number audit; the first version said it settled at 16–18 s.) CLAHE
  and electric-eye runs have the right scale from the first second (first-window ratio 0.93–0.96) and none fails
  silently; one electric-eye run crashed. Every HE run loses track (coverage 0.66), 2 fail silently. CLAHE and the electric-eye correction
  reach 0.323 and 0.326 m over the whole sequence.
- **01, 02:** most runs lose track and coverage differs between methods (01: raw 0.63, HE 0.47, CLAHE 1.00,
  electric-eye 0.53; 02: 0.36–0.46), so the errors are not comparable. Silent failures: 01 raw 3, HE 5, CLAHE 1,
  electric-eye 5; 02 raw 6, HE 1, none for the others.
- **Totals over the seven (70 runs per method):** silent failures raw 19 (10 of them on 10), HE 12, electric-eye 6,
  CLAHE 1; crashes HE 2, electric-eye 1.
- Against the harbour: there raw never failed silently and enhancement never reduced the error. Here raw fails most
  often, and CLAHE and the electric-eye correction reduce the error on one sequence (05) and avoid raw's failed start
  on another (10). HE is the least reliable enhancement at both sites. No method is best at both.

## 2026-12-20 — 3D TURBID rerun with the image-output fix (FREEZE change 1)

**Run:** udap2, `uie-bench fullref` at `2436ca9` (clean; since `freeze`, `src/` changed only in `cli.py`, the
`--save-images` fix and the `vo-table` command, and the new `vo_table.py`), the same arguments as the first run (8
threads, all nine methods, `--save-images`), nice 19, 10:21–11:17 UTC. Output
`uie_bench_runs/2026-12-20-3dturbid-fullref-rerun`, copied to `runs/2026-12-20-3dturbid-fullref-rerun`.

**Check:** the pairs file has the same sha256 as the first run's, and `software` and `native` in `run.json` are
identical. All 600 rows of `per_image.csv` (SSIM, PSNR, CIEDE2000, image size) are identical to the first run's
(`runs/2026-12-19-3dturbid-fullref-udap2`) to every printed digit, the networks included. 600 enhanced images were
written (`images/<method>/<scene>/<n>.png`). Change 1 is closed: the fix restores the image output and changes no
score.

## 2026-12-20 — Warping error rerun at `freeze` (verifies the 2026-12-17 run)

**Run:** udap2, a separate worktree at `freeze` (`07a7c1d`, clean; the ONNX models copied in, byte-identical to the
laptop's), `uie-bench warp` with the original arguments (the same 15 clips, 60 frames, 2 threads, 12 methods), nice
19, 14:25–14:41 local time. The clips were copied from the laptop; their sha256 match the original run's `inputs`.
Output `uie_bench_runs/2026-12-20-warp-brackish-15clips-freeze`, copied without frames to
`runs/2026-12-20-warp-brackish-15clips-freeze`.

**Check against `runs/2026-12-17-warp-brackish-15clips`:** 180 rows each, the same clips and methods. 155 rows are
identical in every column. The other 25 are all network rows (MobileIE@256 10, FUnIE-GAN@256 8, MobileIE 6, FUnIE-GAN
1), with E_warp at most 1.2e-5 apart in relative terms and ratios at most 1e-4 apart: ONNX Runtime on another CPU, as
for 3D TURBID. Every raw, classical and electric-eye row is identical, as are the flow masks. The per-method medians
of the ratio to raw are identical to two decimals, so Table III stands. The 2026-12-17 run used the frozen methods.
