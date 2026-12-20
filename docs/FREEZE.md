# Method freeze record

**Status: DECLARED.** Drafted by Claude (Opus 5.5) on 2026-12-19 and declared by the user the same day; record
this for the IEEE AI disclosure.

- Declared by: H. Oğuz Bolat
- Date and code commit: 2026-12-19, the commit tagged `freeze` (parent 4a5d091). Before declaring, every frozen
  method ran on development data: UIEB through `uie-bench fullref`, and ORB-SLAM3 on harbour 01, 04 and
  archaeological 06 (`docs/RESULTS_LOG.md`, 2026-12-18 and 2026-12-19).

**What the freeze means.** From the declared commit on, the methods, their parameters, the models, the VO settings
and the scoring rules below are fixed. The held-out sets (3D TURBID; AQUALOC harbour 02, 03, 05, 06, 07; AQUALOC archaeological 01–05, 07–10) may then be
downloaded, opened and run, and every rule below is applied to them unchanged. A change after the freeze is made only
to fix a bug that stops a run from producing output or produces wrong output independently of any result (a crash,
a wrong file read). It is recorded at the end of this file with its date, its reason and the runs it affects, and
those runs are repeated. No parameter, method, sequence, image or metric is added, dropped or tuned because of a test
result. A result that looks wrong is reported, not fixed.

## 1. Methods

All from the code at the frozen commit. Classical methods run on 8-bit BGR through OpenCV
(`src/uie_bench/methods.py`); a method's colour conversions are part of it.

| Name in the code | Method | Parameters |
|---|---|---|
| `raw` | none (a copy) | — |
| `he` | Histogram equalization of Y in YCrCb | OpenCV `equalizeHist` |
| `clahe` | CLAHE of L in CIELAB | clip limit 2.0, 8×8 tiles |
| `grayworld` | Grey-world white balance | OpenCV `xphoto` GrayworldWB, defaults |
| `grayworld-clahe` | Grey-world, then CLAHE as above | — |
| `eeye` | electric-eye correction with its filter over time | vendored, unmodified: electric-eye `ef0632a`, files and hashes in `native/vendor/electric-eye/PROVENANCE.md`; run by `native/ee_vis.c` on YUV 4:2:2 |
| `eeye-still` | the same correction without the filter | as above, `--still` |
| `funiegan`, `funiegan@256` | FUnIE-GAN generator, at the image's size and at 256×256 with resizing in and out | `models/funiegan.onnx`, sha256 `27d76e5988048495…`, from upstream `8f934c8` weights (sidecar `models/funiegan.json`) |
| `mobileie`, `mobileie@256` | MobileIE, UIEB weights, likewise | `models/mobileie.onnx`, sha256 `8966cae888f77a13…`, from upstream `7030d12` (sidecar `models/mobileie.json`) |

Resizing for `@256`: `INTER_AREA` down, `INTER_LINEAR` back (`src/uie_bench/learned.py`). FUnIE-GAN pads to a
multiple of 32 by reflection, split between opposite sides.

**Dropped, not part of the paper:** fusion (Ancuti 2018) and UDCP (numpy only, never ported), Shallow-UWnet (never
built), Retinex, Qing 2016, UVENet, UVE-LUT. Not built by the freeze means out.

## 2. Quality on 3D TURBID (held out)

**Before download is allowed:** the full-reference scoring code (below) is written and tested on development images
(UIEB) at the frozen commit. Nothing about 3D TURBID is known to us beyond Lin et al. 2022: tank scenes with true
clean-water references, 4 scenes, 19 turbidity levels. The protocol does not depend on more than that.

- **Images:** every degraded image the dataset provides that has a clean reference of the same scene. At download,
  before any method runs, the file list, sizes and sha256 are written to `splits/3dturbid.json`, with how each
  degraded image was paired with its reference. If pairing is ambiguous, or an image has no reference, it is listed
  as excluded with the reason, and the exclusion rule is the only judgement made on the data.
- **Methods:** all of section 1, with `eeye-still` for the correction (a still has no sequence for the filter to
  follow). The learned networks run both at the image's size and at 256×256. Each image goes through each method
  once, at its native size. eeye works on 4:2:2, which needs an even width: an image of odd width gets its last
  column repeated for eeye and the extra column cut from the output.
- **Code:** `uie-bench fullref --pairs PAIRS.csv` (`src/uie_bench/fullref.py`, tests in `tests/test_fullref.py`).
  The pairs CSV (id, scene, degraded, reference) is written from `splits/3dturbid.json`. A pair whose images differ
  in size is excluded by the code and listed in the run record.
- **Metrics,** each against the clean reference, on 8-bit sRGB:
  - SSIM on luma (BT.601), Gaussian window σ = 1.5, K1 = 0.01, K2 = 0.03, data range 255 (the settings of Wang
    et al. 2004, to be read in full before the paper cites them);
  - PSNR over RGB;
  - mean CIEDE2000 colour difference over pixels (CIELAB, D65).
- **Reported:** per method, the median and interquartile range over images, per scene and pooled, and the number of
  images on which it beats raw on each metric. Quality is plotted against the Pi 4 latency (median ms, Table I) as
  the quality–cost figure. No metric is reported on 3D TURBID that is not in this list.
- If reference and degraded image differ in size or framing, that is recorded and the image is excluded under the
  rule above, not aligned by hand.

## 3. Visual odometry on AQUALOC: harbour and archaeological sites

Two test sites, one protocol. Everything as on the harbour development matrix (`docs/RESULTS_LOG.md`, 2026-12-18),
applied unchanged; only the camera settings differ, and they come from each site's calibration file.

- **Harbour** (System A, 3–4 m deep; camera monochrome 640×512 at 20 fps, fisheye): `splits/aqualoc_harbour.json`,
  dev 01, 04; test 02, 03, 05, 06, 07. Settings `vo/settings/aqualoc_harbour_mono.yaml`.
- **Archaeological sites** (System B on the Perseo ROV, 270 m and 380 m deep, artificial light only; camera
  monochrome 968×608 at 20 fps, pinhole with radial-tangential distortion; Ferrera et al. 2019, §2 and Table 2):
  `splits/aqualoc_archaeo.json`, **dev 06** (2'49", second site), **test 01–05, 07–10** (77 min in
  all). Reference: COLMAP, one pose in 20 frames, scaled by the pressure sensor. Settings written by
  `uie-bench vo-settings` from `archaeo_camera_calib.yaml` (ORB-SLAM3 `PinHole`, k1, k2, p1, p2) with the same ORB
  values, and checked on dev 06 only for running end to end: nothing is tuned there. Known content, from the paper:
  sand clouds stirred by the thrusters, a shadow in the left corner, fish, and the ROV's arms in view in 01 and 04.

- **Methods:** `raw`, `he`, `clahe`, `eeye`. Grey-world does nothing to monochrome frames; the learned networks
  would get grey frames unlike their training data. Each method enhances the whole sequence in order, in one pass
  (`uie-bench enhance`), so the correction's filter runs from the first frame. Grey frames enter as three equal
  channels and are written back as grey PNG.
- **Tracker:** ORB-SLAM3 `4452a3c` (v1.0), runner `vo/orbslam3/mono_folder.cc` (sha256 `79dd6e48bb0f0f2f…`),
  harbour settings `vo/settings/aqualoc_harbour_mono.yaml` (sha256 `3528071ed3b35b54…`: KannalaBrandt8, EuRoC
  monocular ORB values, 1000 features), archaeological settings `vo/settings/aqualoc_archaeo_mono.yaml` (sha256 `22b17fb426f484d5…`: PinHole, same ORB values),
  loop closing on, no viewer. Frames fed at the recorded 20 fps; 4 runs in parallel at
  `nice 19` on udap2, as on dev.
- **Repeats:** 10 runs per sequence and method (200 harbour, 360 archaeological). A crash counts as a failed run
  and is not rerun.
- **Scoring** (`uie-bench vo-score`): ATE RMSE after Sim(3) Umeyama alignment to the COLMAP reference, over the
  reference poses the largest map covers; coverage; lost-tracking episodes, maps, merges, loop closures; the
  path-length ratio per 15 s window, a window outside [0.5, 2] being off, and a run with any window off a silent
  failure.
- **Reported:** per site, sequence and method, the count of completed runs, silent failures and crashes; median and range
  of coverage; median and range of ATE over runs that are not silent failures, never without coverage beside it.
  The reference's accuracy is not stated (Ferrera et al. 2019), so differences of a few centimetres are not claimed.

**Not in the frozen experiment:** the budget-coupled condition (enhancement and tracking together on the Pi). It is
not built. If it is built later, it is a new condition on the frozen methods, run on the test sequences under the
same scoring, and reported as added after the freeze.

## 4. Not affected by the freeze

Timing on the Pi (latency, sustained runs; no sealed-box condition, user decision 2026-12-19) uses no held-out data and may go
on; any new timing run uses the frozen methods. The stability results on Brackish are development data and are
reported as such.

## Changes after the freeze

1. **2026-12-19, `fullref --save-images` wrote no images** (found on the 3D TURBID run). Pair IDs there hold a
   slash (`Chlorophyll-front/1`), so each image was written into a scene folder that did not exist, and
   `cv2.imwrite` returns False instead of raising. Fixed: the image's own folder is made, and a failed write stops
   the run. A test now covers an ID with a slash. Independent of any result: it touches only the optional image
   output, never a score, and no method or parameter changes. Affected: the image output of
   `2026-12-19-3dturbid-fullref`; its scores stand. The images are regenerated by repeating that run with the
   fix when udap2 is free, and its scores must match the first run's.
   **Closed 2026-12-20:** the rerun at `2436ca9` wrote all 600 images, and its 600 scores are identical to the first
   run's (docs/RESULTS_LOG.md, 2026-12-20).
2. **2026-12-20, archaeological sequences 04 and 09 dropped from the comparison** (found on the archaeological VO
   test, `2026-12-19-vo-test-archaeo`, after scoring). Every finished run of every method on both was a silent
   failure (two HE runs on 09 crashed), each in a window where the reference alone holds the ratio below 0.5. On 09
   the reference is the only cause. On 04 some runs also lose their path for real (windows below 0.1 in all 10 raw
   runs, 4 HE, 3 CLAHE, 1 electric-eye), but every run is flagged whatever it did, so its error cannot be scored:
   - 09: two single reference poses (136 and 147 s from the first pose) jump 2.3 m away and come back. Each adds
     about 5 m of false path to one 15-s window and caps every run's path ratio there at 0.32–0.34. The estimates
     follow the reference step for step on either side.
   - 04: the reference zigzags. Its path is 1.44 times that of its own 5-pose moving average (17 of 43 windows above
     1.6), so runs that track well score about 0.45 in the window at 375 s. It also has one 0.82-m spike at 61 s.
   The decision rule uses the reference alone, so it cannot depend on a method: `scripts/vo_reference_check.py`
   fails a sequence with a spike (a pose that jumps more than 4 times the median step and 0.3 m away and back) or a
   whole-sequence path above 1.4 times its moving average. It fails 04 and 09 and passes the other seven
   archaeological sequences (1.05 at most, no spike) and all five held-out harbour sequences (1.03 at most, no
   spike). The rule was written after seeing that every method failed on 04 and 09; it was not applied blind.
   No scoring code, threshold, method or run changes. The seven remaining sequences are scored exactly as frozen.
   All nine stay in `runs/2026-12-19-vo-test-archaeo-table/` and in the results log, with this diagnosis. The
   reference was not edited.
