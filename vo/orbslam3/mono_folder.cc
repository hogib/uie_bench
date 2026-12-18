// Monocular ORB-SLAM3 over a folder of frames, headless, for uie_bench's VO experiment.
//
// Frames are named and timed by an AQUALOC-style CSV ("#timestamp [ns], frame_id" lines). The same CSV drives raw
// and enhanced runs: --images points at the folder holding that method's frames under the same names.
//
// Outputs in --out (which must not exist):
//   frames.csv      one row per frame: index, timestamp_ns, tracking state after the frame, tracking time (ms),
//                   n_keys (ORB keypoints extracted), n_tracked (keypoints matched to a map point; while tracking is
//                   OK, Tracking::Track has cleared the outliers, so these are the inliers of the pose estimate) and
//                   grid_cells (how many of an 8x8 grid over the image hold at least one tracked keypoint: their spread)
//   trajectory.txt  ORB-SLAM3's SaveTrajectoryEuRoC: every tracked frame of the largest map, "t_ns x y z qx qy qz qw",
//                   camera-to-world, relative to that map's first keyframe
//   keyframes.txt   the same for keyframes only
//   summary.json    counts per tracking state, timing, and the arguments
//   DONE            written last
//
// Frames are fed at the CSV's own rate (the stock examples' pacing) unless --no-realtime is given: ORB-SLAM3's local
// mapping and loop closing run in their own threads, so the feeding rate changes the result.

#include <System.h>

#include <opencv2/imgcodecs.hpp>

#include <algorithm>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

static void usage() {
  std::cerr << "usage: mono_folder --vocab ORBvoc.txt --settings S.yaml --csv frames.csv --images DIR --out NEWDIR\n"
               "                   [--no-realtime] [--max-frames N]\n";
}

int main(int argc, char **argv) {
  std::map<std::string, std::string> a;
  bool realtime = true;
  long max_frames = -1;
  for (int i = 1; i < argc; ++i) {
    std::string k = argv[i];
    if (k == "--no-realtime") {
      realtime = false;
    } else if (k.rfind("--", 0) == 0 && i + 1 < argc) {
      a[k] = argv[++i];
    } else {
      usage();
      return 2;
    }
  }
  for (const char *k : {"--vocab", "--settings", "--csv", "--images", "--out"})
    if (!a.count(k)) {
      usage();
      return 2;
    }
  if (a.count("--max-frames")) max_frames = std::stol(a["--max-frames"]);
  const fs::path out = a["--out"];
  if (fs::exists(out)) {
    std::cerr << "mono_folder: " << out << " exists; choose a new --out\n";
    return 2;
  }

  // Frame list from the CSV.
  std::vector<long long> t_ns;
  std::vector<std::string> names;
  {
    std::ifstream f(a["--csv"]);
    if (!f) {
      std::cerr << "mono_folder: cannot read " << a["--csv"] << "\n";
      return 2;
    }
    std::string line;
    while (std::getline(f, line)) {
      if (line.empty() || line[0] == '#') continue;
      auto c = line.find(',');
      if (c == std::string::npos) continue;
      std::string name = line.substr(c + 1);
      while (!name.empty() && (name.back() == '\r' || name.back() == ' ')) name.pop_back();
      while (!name.empty() && name.front() == ' ') name.erase(0, 1);
      t_ns.push_back(std::stoll(line.substr(0, c)));
      names.push_back(name);
    }
  }
  if (max_frames > 0 && (long)names.size() > max_frames) {
    names.resize(max_frames);
    t_ns.resize(max_frames);
  }
  if (names.size() < 2) {
    std::cerr << "mono_folder: fewer than 2 frames in " << a["--csv"] << "\n";
    return 2;
  }

  fs::create_directories(out);
  std::ofstream frames(out / "frames.csv");
  frames << "index,timestamp_ns,state,track_ms,n_keys,n_tracked,grid_cells\n";

  ORB_SLAM3::System slam(a["--vocab"], a["--settings"], ORB_SLAM3::System::MONOCULAR, /*bUseViewer=*/false);

  long counts[7] = {0};  // index = state + 1 (SYSTEM_NOT_READY=-1 .. OK_KLT=5)
  double track_ms_sum = 0;
  const auto run_start = Clock::now();
  for (size_t i = 0; i < names.size(); ++i) {
    const fs::path p = fs::path(a["--images"]) / names[i];
    cv::Mat im = cv::imread(p.string(), cv::IMREAD_GRAYSCALE);
    if (im.empty()) {
      std::cerr << "mono_folder: cannot read " << p << "\n";
      slam.Shutdown();
      return 1;
    }
    const double t = t_ns[i] * 1e-9;
    const auto t0 = Clock::now();
    slam.TrackMonocular(im, t);
    const double ms = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
    const int state = slam.GetTrackingState();
    const std::vector<ORB_SLAM3::MapPoint *> mps = slam.GetTrackedMapPoints();
    const std::vector<cv::KeyPoint> kps = slam.GetTrackedKeyPointsUn();
    int n_tracked = 0;
    bool cell[64] = {false};
    for (size_t k = 0; k < mps.size() && k < kps.size(); ++k) {
      if (!mps[k]) continue;
      ++n_tracked;
      const int gx = std::clamp(int(kps[k].pt.x * 8 / im.cols), 0, 7);
      const int gy = std::clamp(int(kps[k].pt.y * 8 / im.rows), 0, 7);
      cell[gy * 8 + gx] = true;
    }
    int grid_cells = 0;
    for (bool c : cell) grid_cells += c;
    frames << i << "," << t_ns[i] << "," << state << "," << ms << "," << kps.size() << "," << n_tracked << ","
           << grid_cells << "\n";
    if (state >= -1 && state <= 5) counts[state + 1]++;
    track_ms_sum += ms;
    if (i % 500 == 0 || i + 1 == names.size())
      std::cerr << "mono_folder: frame " << i + 1 << "/" << names.size() << " state " << state << " track "
                << ms << " ms\n";
    if (realtime && i + 1 < names.size()) {
      const double gap_ms = (t_ns[i + 1] - t_ns[i]) * 1e-6;
      if (ms < gap_ms) std::this_thread::sleep_for(std::chrono::duration<double, std::milli>(gap_ms - ms));
    }
  }
  frames.close();
  const double wall_s = std::chrono::duration<double>(Clock::now() - run_start).count();

  slam.Shutdown();
  slam.SaveTrajectoryEuRoC((out / "trajectory.txt").string());
  slam.SaveKeyFrameTrajectoryEuRoC((out / "keyframes.txt").string());

  const char *state_names[7] = {"system_not_ready", "no_images_yet", "not_initialized", "ok",
                                "recently_lost",    "lost",          "ok_klt"};
  std::ofstream s(out / "summary.json");
  s << "{\n  \"frames\": " << names.size() << ",\n  \"states\": {";
  for (int k = 0; k < 7; ++k) s << (k ? ", " : "") << "\"" << state_names[k] << "\": " << counts[k];
  s << "},\n  \"track_ms_mean\": " << track_ms_sum / names.size() << ",\n  \"wall_s\": " << wall_s
    << ",\n  \"realtime\": " << (realtime ? "true" : "false") << ",\n  \"args\": {";
  bool first = true;
  for (auto &kv : a) {
    s << (first ? "" : ", ") << "\"" << kv.first.substr(2) << "\": \"" << kv.second << "\"";
    first = false;
  }
  s << "}\n}\n";
  s.close();
  std::ofstream(out / "DONE") << "ok\n";
  return 0;
}
