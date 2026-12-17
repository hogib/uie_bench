# Vendored from electric-eye

These are copies of electric-eye's visibility correction, the "eeye correction" in the benchmark, so this repository
stands alone. They are not modified. Change them only by re-vendoring, and update this note when you do.

- Source: https://github.com/hogib/electric-eye (same author; MIT licence, `LICENSE` here)
- Commit: `ef0632a063a7e9757a4a0799586aec036943df71` (2026-12-05), clean working tree
- Copied 2026-12-17 from `src/`:

| File | sha256 |
|---|---|
| `auto_vis.c` | 59bed9c9670f0c0e9a92812998a619bb1685932d2fcb0672df8dd1472718f723 |
| `auto_vis.h` | 723d81e88d0d3b1387d791a114b99e6a91e4214209ea5b4152bc2b5cc84a91f7 |
| `img_stats.c` | 42654be8bf3c703e66d4fa75f483329316069cd3f64a928ee7d83e33522339f8 |
| `img_stats.h` | 7afdd3015aed2188bd3989c05976abea85f4ee73efe05afcc5fe5981dd4df776 |

`../../ee_vis.c` is new code, adapted from electric-eye's `bench/ee_run.c` at the same commit. It times
`img_stats_compute` plus `auto_vis_apply` only, which is what eeye runs for this correction, without the rest of the
effect chain.
