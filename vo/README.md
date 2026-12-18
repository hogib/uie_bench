# Visual odometry (RQ3): ORB-SLAM3 on AQUALOC harbour

- **ORB-SLAM3** is built outside this repository: `4452a3c` (v1.0 release plus documentation commits) with
  Pangolin v0.8, on udap2 in `~/Projeler/oguz/orbslam3/`. That folder's `build.sh` rebuilds it; `PROVENANCE.txt` has
  the versions; `orbslam3-build.patch` is the one change to ORB-SLAM3 (`-std=c++11` to `-std=c++14`, which Pangolin
  0.8 needs). Run `source env.sh` there before any ORB-SLAM3 binary.
- **Runner:** `orbslam3/mono_folder.cc`, monocular, headless (no viewer). It reads frames named and timed by an
  AQUALOC image CSV from any folder (raw or enhanced) and feeds them at the CSV's rate. Build:

  ```sh
  cmake -S vo/orbslam3 -B vo/orbslam3/build -DORB_SLAM3_DIR=$R/ORB_SLAM3 -DPangolin_DIR=$R/local/lib/cmake/Pangolin
  cmake --build vo/orbslam3/build -j8
  ```

- **Settings:** `settings/aqualoc_harbour_mono.yaml`, written by
  `uv run uie-bench vo-settings --calib harbor_camera_calib.yaml --fps 20 --out ...`. AQUALOC's camera is Kalibr
  `pinhole`/`equidistant`, which is ORB-SLAM3's `KannalaBrandt8`. ORB extractor values are ORB-SLAM3's EuRoC
  monocular ones (`uie_bench.vo.ORB_DEFAULTS`); changing them is a development choice, made on dev sequences only.
- **Scoring:** `uv run uie-bench vo-score --run OUT --gt new_harbor_colmap_traj_sequence_NN.txt --csv IMG.csv`.
  ATE is the RMSE after a Sim(3) (Umeyama) alignment, over the ground-truth poses that ORB-SLAM3's largest map
  covers. **Coverage is always reported with it**: a run that tracked only a short stretch can have a small ATE.
- **Split:** only dev sequences 01 and 04 are copied to udap2 (`splits/aqualoc_harbour.json`).
