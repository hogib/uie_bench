import json

from uie_bench import cli, vo_table


def _run(matrix, name, *, done=True, score=None):
    d = matrix / name
    d.mkdir(parents=True)
    if done:
        (d / "DONE").write_text("x\n")
    if score is not None:
        base = {"coverage": 0.9, "ate_rmse_m": 0.1, "lost_episodes": 0, "maps": 1, "merges": 0,
                "loops_detected": 0, "path_windows": 10, "path_windows_off": 0}
        (d / "score.json").write_text(json.dumps(base | score))


def _matrix(tmp_path):
    m = tmp_path / "M"
    _run(m, "h02-raw-r1", score={"coverage": 0.8, "ate_rmse_m": 0.2})
    _run(m, "h02-raw-r2", score={"coverage": 1.0, "ate_rmse_m": 0.4, "lost_episodes": 2})
    _run(m, "h02-raw-r3", score={"coverage": 0.6, "ate_rmse_m": 5.0, "path_windows_off": 3, "loops_detected": 1})
    _run(m, "h02-he-r1", score={"coverage": 0.5, "ate_rmse_m": 0.05})
    _run(m, "h02-he-r2", done=False)  # crashed: folder without DONE
    _run(m, "h02-he-r3", score={"coverage": 0.7, "ate_rmse_m": 0.07, "merges": 1})
    return m


def test_summary_follows_the_frozen_protocol(tmp_path):
    rows = vo_table.collect(_matrix(tmp_path), "harbour", ["02"], ["raw", "he"], 3)
    assert vo_table.problems(rows) == []
    raw, he = vo_table.summarise(rows, ["02"], ["raw", "he"])
    assert (raw["finished"], raw["crashes"], raw["silent"], raw["lost"], raw["loops"]) == (3, 0, 1, 1, 1)
    assert raw["coverage"] == (0.8, 0.6, 1.0)  # over every finished run, silent failures included
    assert raw["ate_n"] == 2 and raw["ate"] == (0.30000000000000004, 0.2, 0.4)  # silent failure left out
    assert (he["finished"], he["crashes"], he["merges"], he["ate_n"]) == (2, 1, 1, 2)
    md = vo_table.markdown([raw, he], "harbour")
    assert "| 02 | Raw | 3 / 0 | 1 | 1 | 0.80 [0.60–1.00] | 0.30 [0.20–0.40] (2) |" in md
    assert "| 02 | HE | 2 / 1 |" in md


def test_missing_or_unscored_runs_block_the_table(tmp_path):
    m = _matrix(tmp_path)
    _run(m, "h02-clahe-r1")  # finished, never scored
    args = ["vo-table", "--matrix", str(m), "--site", "harbour", "--seqs", "02", "--methods", "raw he clahe",
            "--reps", "3", "--out", str(tmp_path / "T")]
    assert cli.main(args) == 1  # clahe r1 unscored, r2 and r3 missing
    assert not (tmp_path / "T").exists()


def test_cli_writes_tables_and_provenance(tmp_path):
    m = _matrix(tmp_path)
    out = tmp_path / "T"
    assert cli.main(["vo-table", "--matrix", str(m), "--site", "harbour", "--seqs", "02", "--methods", "raw he",
                     "--reps", "3", "--out", str(out)]) == 0
    for f in ("runs.csv", "summary.csv", "table.md", "table_rows.tex", "vo_table.json"):
        assert (out / f).exists()
    rec = json.loads((out / "vo_table.json").read_text())
    assert len(rec["score_sha256"]) == 5 and rec["runs"].startswith("5 scored, 1 crash")
    assert "02 & HE & 2/1 & 0 &" in (out / "table_rows.tex").read_text()


def test_archaeo_paths_drop_the_leading_zero():
    gt, img = vo_table.site_paths("archaeo", vo_table.Path("/d"), "06")
    assert str(gt) == "/d/archaeo_groundtruth_files/new_archaeo_colmap_traj_sequence_06.txt"
    assert str(img) == "/d/archaeo_sequence_06/raw_data/img_sequence_6.csv"
