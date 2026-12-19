# Study design: real-time underwater enhancement on a Raspberry Pi CPU

Draft 1, 2026-12-17. **Provenance:** drafted by Claude (Opus 5.5) from the literature read on 2026-12-17
(`~/Manuscripts/uie_lit/READ_LOG.md`); record this for the IEEE AI disclosure. Facts marked *(agent)* come from
search-agent summaries and have not been read in full yet; verify them before relying on them.

## 1. Claim the paper can defend

Prior Pi timings of underwater enhancement exist but are narrow:
- Kis 2021: one DCP-type method, 640×480, about 30 ms, on a Pi 4.
- Aguirre-Castro 2022: Python Retinex, up to 1280×960, 15–123 s per image, on a Pi 4.
- Yar 2021: 16 Python methods on a Pi 3B, resolution not stated.
- Iqbal 2026 *(agent)*: CLAHE and others inside a detection loop on a Pi 5.
- Chen 2019 *(agent)*: one CycleGAN on a Pi 3B+.

Energy per frame was measured for tiny networks on an Apple M3 at 256² (Guo 2026), not on an ARM board. Learned
lightweight models have been timed on GPUs, Jetsons and a phone SoC (MobileIE, *(agent)*), not on a Pi CPU. No video
enhancement paper reports CPU-only runtime at native resolution together with temporal metrics. UVEMamba and UVE-LUT
time on desktop GPUs at 256²; UVENet and T-PhISH-Net say they are not real-time.

**What the paper can claim:**
1. One measurement protocol across classical **and** learned enhancers, each in an efficient CPU implementation, at
   1280×720 on Pi 4 and Pi 5. It reports:
   - latency, median and 99th percentile;
   - sustained frame rate in a sealed, ROV-like enclosure;
   - measured board energy per frame.
2. Quality per unit of cost: full-reference quality on stills and video, plus temporal stability, as a Pareto front.
3. **Visual odometry under the budget.** Enhancement is evaluated where its CPU time is charged against the frame rate
   VO receives on the same Pi; no paper found does this.

Do not claim "first Pi timing" or "first energy measurement".

## 0. Decisions so far (2026-12-17)

- **Method freeze declared 2026-12-19** (`docs/FREEZE.md`, git tag `freeze`): the held-out sets may now be opened.

- **Hardware:** one Raspberry Pi 4 Model B Rev 1.5, at `testpi4@testpi4` over ssh.
  - 4 GB RAM; arm_freq 1800 MHz; Debian 13 (trixie), 64-bit kernel 6.18.
  - Governor `ondemand`.
  - `get_throttled=0x80000`: the soft temperature limit has been hit since boot, so cooling matters.
  - **Cooling (2026-12-18):** bare board until 21:20, then a generic heatsink with two fans fitted (no model given); fan on pin 4 (5 V) since
    ~22:37, miswired before that (`docs/RESULTS_LOG.md`).
    Bare-board latency runs (2026-12-17) stay valid as the bare condition; the bare board reaches the soft limit
    after 265 s of HE (`docs/RESULTS_LOG.md`). The paper's conditions are bare and cooled. **No sealed-box condition** (user decision 2026-12-19: no box
    available; a conference paper): the paper names it as a limitation.
  - 3.5 GB of disk free.
  - 4 user sessions were open at the time of checking; check whether others use the board during runs.
- **No Pi 5 yet.** Pi 5 rows are deferred unless the vehicle's Pi 5 is available.
- **No power meter.** Energy per frame is **not measured** until one is available. CPU-seconds per frame is reported
  instead, labelled as such and not as energy. The Pi 4 has no on-board power telemetry, so a USB-C logging meter is
  the only route.
- **VO:** AQUALOC only (monochrome, so luminance enhancers only).
- **Venue:** OCEANS 2027 Aberdeen, Student Poster Competition (21–24 June 2027, P&J Live).
  - Abstract due **15 January 2027**; notification March 2027; final paper due **24 May 2027**.
  - The page limit is not on the conference site; it is in the submission portal.
  - A full paper and poster are needed only if selected (about 20 of 100+).
  - The paper is eligible for IEEE Xplore.
- **Held-out test set: 3D TURBID.** It is not downloaded, inspected or evaluated until the user declares the method
  freeze. Development uses UIEB and Brackish only.
- **AQUALOC harbour split (2026-12-18), in `splits/aqualoc_harbour.json`:** whole sequences, never cut in time.
  - Development: 01 and 04. Test: 02, 03, 05, 06 and 07.
  - Test sequences are held out like 3D TURBID: not opened, run or evaluated until the method freeze.
  - Prior use: the JOE manuscript evaluated eeye on the first 60 s of sequence 01, a development sequence; eeye was
    not tuned or trained on it. No test sequence has been used before.
- **VO protocol for the test sequences (decided 2026-12-18):**
  - 10 runs per sequence and method (the #04 silent-failure rate moved between 2/5 and 3/5 across batches of 5);
  - an ORB-SLAM3 crash counts as a failed run and is not rerun;
  - a path-length ratio window outside [0.5, 2] is off; a run with any window off is a silent failure;
  - loop closing stays on, as shipped (it never fired on the development sequences).

## 1a. Conference scope: what goes in, and what is cut

A conference paper carries about three results. Sections 2–7 below list everything considered; **this section
decides**. Everything marked *deferred* goes to a later journal extension.

**In (three results, about 3 tables and 2 figures):**
1. **Cost table:** about 8 enhancers on the Pi 4 at 1280×720, 4 threads. Add the Pi 5 if one becomes available.
   - Columns: median and p99 ms, sustained frames per second in the sealed box, CPU-seconds per frame.
   - Add J/frame only if a meter is obtained.
   - One figure: frames per second over 10 minutes, showing throttling.
2. **Quality–cost Pareto figure:**
   - quality: SSIM and PSNR on 3D TURBID (true references);
   - temporal: warping error relative to raw, on one video set;
   - cost: the x-axis.
3. **VO under the budget:** one back end (ORB-SLAM3) on AQUALOC, plus one colour set if time allows.
   - Compare raw, CLAHE, and the 2–3 best entries of the Pareto front.
   - Two conditions: offline and budget-coupled on the Pi.

**Enhancers (about 8):** raw, HE, CLAHE, grey-world + CLAHE, eeye correction, fusion (only if ported to C++),
FUnIE-GAN, MobileIE. Add Shallow-UWnet if time allows.

**Deferred:**
- second VO back end;
- 640×480 rows (keep one footnote number for comparison with Kis 2021);
- the `ondemand` governor condition;
- Retinex, UDCP, Qing 2016, UVENet, UVE-LUT;
- int8 sweeps beyond one int8 row per learned model;
- no-reference metrics beyond one sentence;
- the second and third video sets;
- the pipeline/dropped-frames condition, which is covered by the budget-coupled VO.

## 2. Research questions

- **RQ1 Cost.** For each enhancer on Pi 4 and Pi 5 at 1280×720 and 640×480:
  - per-frame latency, median and p99, on 1 and 4 threads;
  - sustained frame rate over 10 minutes, actively cooled and in a sealed box;
  - energy per frame and board power.
  
  The 640×480 rows allow comparison with Kis 2021 and other 640×480 reports.
- **RQ2 Quality per cost.** Full-reference quality on stills with true references and on video with pseudo-references,
  plus temporal stability relative to the input, all plotted against RQ1 cost.
- **RQ3 Downstream.** Does enhancement improve VO, and does it still help once its CPU time lowers the frame rate VO
  gets? Compare against **CLAHE**, not just raw input: CLAHE is already used in underwater SLAM front ends (Shi 2026
  applies adaptive HE plus gamma; Cho & Kim 2017 end with CLAHE).

## 3. Enhancers

| Group | Method | Implementation for the Pi | Notes |
|---|---|---|---|
| reference | raw (identity) | none | Every temporal metric is relative to this |
| classical | HE, CLAHE, grey-world, grey-world + CLAHE | OpenCV, C++ | CLAHE was the best method of 10 in Lin 2022's crowdsourced study |
| classical | eeye correction, with and without its parameter filter | C, from electric-eye (vendor with provenance) | Ours: one entry among many; disclose |
| classical | Retinex SSR / MSR | OpenCV C++ | Links to Aguirre-Castro 2022 |
| classical | Fusion (Ancuti 2018), UDCP | **currently numpy**; reimplement in C++ or label "reference only, not a speed result" | Our implementations; audited 2026-11-27 |
| classical, temporal | Qing 2016 (DCP, first-order filter on background light α = 0.7, transmission propagated by guided filter) | C++ | Optional: a cheap video method with parameter smoothing |
| learned | FUnIE-GAN | ONNX Runtime or TFLite (XNNPACK), fp32 and int8 | MIT, weights available *(agent)* |
| learned | Shallow-UWnet | same | MIT *(agent)* |
| learned | MobileIE | same; has a TFLite path | Apache-2.0, UIEB weights *(agent)* |
| learned, video | UVENet | try; expected to be too heavy (ConvNeXt encoder, says it is not real-time) | Code at github.com/ddz16/UVENet; licence unchecked |
| learned, video | UVE-LUT | only if the code is released ("will be available") | LUT-based, uses CUDA in the paper |

Fairness rules:
- Each method runs in its fastest reasonable CPU form.
- Implementation language and library versions are reported.
- Thread count is the same across methods.
- Input and output are the same YUV/RGB buffer in memory; no file I/O is timed.

## 4. Hardware and measurement protocol

- **Boards:** Pi 4 (Cortex-A72) and Pi 5 (Cortex-A76). Record OS, kernel and firmware. Check the vehicle's stock
  companion computer and say so.
- **Cooling conditions:**
  - (a) active cooler: best case;
  - (b) sealed box with no airflow: stands in for a vehicle housing.
  
  Log SoC temperature, ARM clock and `vcgencmd get_throttled` once a second. `bench/rov/psample.py` in electric-eye
  already does this; vendor it.
- **Latency:** warm-up, then 1,000 frames; median and p99; 1 and 4 threads; `performance` governor. Repeat with
  `ondemand` as a second condition.
- **Sustained throughput:** 10-minute loop at 1280×720; plot frame rate against time until the temperature levels off.
- **Energy:**
  - logging USB-C inline meter;
  - idle baseline measured immediately before each run;
  - E/frame = (P̄_active − P̄_idle)·T/N, following Guo 2026's protocol (40 s loops, idle subtraction);
  - also report total board power, since the vehicle pays for that.
- **Pipeline condition:** enhancement inside a 30 fps capture loop; report dropped frames.
- **Repeats:** at least 3 runs per condition; report the spread.

## 5. Datasets: development and frozen test sets

Before any constant is tuned, decide which sets are development and which are **frozen test**. UIEB, Brackish and
the first 60 s of AQUALOC harbour 01 have already been seen in the JOE paper, so they cannot serve as clean test sets
for anything we tune. AQUALOC harbour 02, 03 and 05–07 were not used there and are the VO test set.

| Set | Use | References | Notes |
|---|---|---|---|
| UIEB-890 | stills, dev | pseudo (human-chosen among 12 methods) | Non-commercial; learned models were trained on it, so leakage |
| 3D TURBID | stills, **test** | **true**: same tank scene in clean water, 4 scenes × 19 turbidity levels | From Lin 2022; get from amandaduarte.com.br/turbid |
| UVEB test | video, test | pseudo-GT | Native 2K–4K, downsample to 720p; UVEMamba and UVE-LUT use subsets |
| UVMulti | video, test | UVEB-style refs + depth *(agent)* | 100 ROV videos at native 1280×720 *(agent)*; strong candidate |
| MVK subset | video, test, no reference | none | 1,379 moving-camera dive videos, 720p–4K, 30 fps, about 30 s each; temporal and no-reference only |
| Brackish | video, dev; **supporting row only** (2026-12-18) | none | Fixed camera, so warping error mostly measures global flicker. Kept because it is the only colour video; AQUALOC harbour is the headline video set |
| AQUALOC harbour | VO + video; dev 01, 04; **test** 02, 03, 05–07 | COLMAP SfM baseline, one pose every 5 frames | **Monochrome**, 640×512, 20 Hz; luminance methods only. Shi 2026 reports ATE for VINS-Fusion, Super-VINS and ORB-SLAM3 on ten sequences, so baselines exist |
| FLSea / VAROS / Tank | VO, colour | Metashape / synthetic exact / fiducial *(agent)* | Pick one colour set with an external reference |

## 6. Metrics

- **Stills, full reference:**
  - SSIM and PSNR. In Lin 2022's crowdsourced study, SSIM had the highest rank correlation with observers
    (SRCC 0.83) and PSNR came next (0.71).
  - CIEDE2000 where references are true.
- **Stills, no reference:**
  - UIQM and UCIQE are reported only for comparability, with the caveat stated. In Lin 2022 their rank correlation
    with observers was 0.13 and 0.25, and Emberton 2018 shows UCIQE scoring false colours as positive.
  - A learned no-reference metric is optional. Choose it only after reading its validation in full.
- **Temporal:**
  - warping error (Lai 2018) as a ratio to the raw input's;
  - tSSIM and tPSNR as differences from raw (T-PhISH-Net);
  - MSE(MABD) against ground truth where references exist (UVENet, UVEMamba);
  - CDC with its caveat: it rewards desaturation (UVENet, journal version: MLLE wins CDC that way).
  - Report CLAHE's temporal scores prominently: in UVEMamba's tables CLAHE has the best CDC of all methods on UVE-38K
    and MVK.
- **Downstream:**
  - ORB inlier count and ratio between frames k apart (k = 1, 3, 6);
  - VO: ATE RMSE and RPE after Sim(3) alignment, initialisation failures, tracking loss, loop closures;
  - VO silent failures: path-length ratio per 15 s window, off outside [0.5, 2]; maps and merges from the console.
    ATE is never reported without coverage and this check (`docs/RESULTS_LOG.md`, 2026-12-18);
  - 10 runs per sequence, following Shi 2026 (10 runs, min and max discarded).
- **Cost:** ms/frame median and p99, sustained frames per second, J/frame, peak temperature, throttle events,
  resident memory.

## 7. VO experiment (RQ3)

Two conditions, both repeated for each back end:
1. **Offline:** every frame is enhanced, with no time limit. This asks whether enhancement helps accuracy at all.
2. **Budget-coupled:** the Pi runs enhancement and VO together. VO receives frames at the rate the pair sustains;
   frames that arrive while busy are dropped, as on the vehicle. Raw input at full rate is compared with each enhancer
   at its reduced rate.

**Back ends:** one feature-based system (ORB-SLAM3, monocular or monocular-inertial) and one optical-flow system
(VINS-Fusion, KLT). The two react differently to turbidity and to enhancement.

## 8. Risks

- Pseudo-references reward resemblance to the methods they were chosen from (UIEB, UVEB). True-reference sets (3D
  TURBID, synthetic VO sets) are the counterweight.
- AQUALOC's reference trajectories are reconstructed from the raw images and may favour raw input *(agent)*. A second
  set with an external reference is needed.
- Our fusion and UDCP implementations are not optimised. Either port them or exclude them from speed claims.
- The eeye correction is our own method. Report it like any other entry, with the conflict disclosed.
- Learned models trained on UIEB must not be scored on UIEB as if it were held out.

## 9. Reuse from electric-eye (vendor with a provenance note; do not import)

| File in electric-eye | What it gives |
|---|---|
| `bench/ee_run.c` | eeye operators run offline, frame by frame, with timing |
| `bench/quality/quality.py` | UCIQE, UIQM, PSNR, SSIM, ORB, warping error, the fusion and UDCP code |
| `bench/rov/psample.py` | Per-process CPU, memory, temperature, clock and throttle flags |
| `bench/latency/g2g.py` | Glass-to-glass latency, if a pipeline figure is wanted |

## 10. Open decisions (owner: Oğuz)

1. Which boards are available: Pi 4 (RAM size?), Pi 5? Is there a logging USB-C power meter?
2. Add one Jetson (Orin Nano) as a reference point, to answer "why not a Jetson"?
3. Which colour VO set: FLSea, VAROS or the Tank set?
4. Target venue and its deadline. MTS/IEEE OCEANS fits the current scope; a robotics venue would need a strong RQ3.
5. Freeze the test sets in section 5 before any tuning.

## 11. Still to read in full, by section

- §3: MobileIE, FUnIE-GAN, Shallow-UWnet (the learned baselines' own papers).
- §5: UVEB, UVMulti, FLSea, VAROS, the Tank dataset, the AQUALOC paper.
- §6: Lai 2018 (warping error), Li & Cavallaro 2022 (metric limits); a learned no-reference metric if one is used.
- §1: Iqbal 2026, Chen 2019 (Pi timings), Summers 2025, Zheng 2023, Grimaldi 2023 (enhancement and VO).
