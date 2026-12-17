"""Learned enhancers through ONNX Runtime on the CPU.

A model is `models/<name>.onnx` with its sidecar `models/<name>.json` (written by uie_bench.export): input colour
order and value range, output range, and the multiple its sides must be.

Method names:
  <name>        the frame at its own resolution (1280x720), padded by reflection, split between opposite sides, to the model's multiple
                (1280x736), with the padding cropped off the output;
  <name>@<N>    resized to NxN, run, and resized back. This is how most authors run their models (FUnIE-GAN at 256).

Pre- and post-processing are part of the method and of its time. The scaling and the HWC->NCHW layout are done by
OpenCV's compiled blobFromImage. Intra-op spinning is turned off, so idle threads do not count as CPU cost.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
MODELS = REPO / "models"
_NAME = re.compile(r"^(?P<model>[a-z0-9_\-]+?)(?:@(?P<size>\d+))?$")


def available(models_dir: Path = MODELS) -> list[str]:
    return sorted(p.stem for p in models_dir.glob("*.onnx") if p.with_suffix(".json").exists())


def parse(name: str) -> tuple[str, int | None]:
    m = _NAME.match(name)
    if not m:
        raise ValueError(f"bad learned-method name {name!r}")
    return m["model"], int(m["size"]) if m["size"] else None


class OnnxMethod:
    def __init__(self, onnx_path: Path, threads: int, size: int | None = None):
        import onnxruntime as ort

        self.meta = json.loads(onnx_path.with_suffix(".json").read_text())
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.sess = ort.InferenceSession(str(onnx_path), so, providers=["CPUExecutionProvider"])
        self.input = self.sess.get_inputs()[0].name
        self.size = size
        self.multiple = int(self.meta.get("multiple", 1))
        lo, hi = self.meta["input_range"]
        self.scale = (hi - lo) / 255.0
        self.mean = -lo / self.scale  # blobFromImage computes (pixel - mean) * scale
        olo, ohi = self.meta["output_range"]
        self.out_alpha = 255.0 / (ohi - olo)
        self.out_beta = -olo * self.out_alpha
        self.rgb = self.meta.get("color", "rgb") == "rgb"

    def __call__(self, bgr: np.ndarray) -> np.ndarray:
        h0, w0 = bgr.shape[:2]
        img = cv2.resize(bgr, (self.size, self.size), interpolation=cv2.INTER_AREA) if self.size else bgr
        h, w = img.shape[:2]
        ph, pw = -h % self.multiple, -w % self.multiple
        # Padding split between both sides: all of it on one side (720 -> 736 at the bottom) gives FUnIE-GAN a
        # band of checkerboard artefacts along that edge; split, it leaves none (checked on Brackish at 720p).
        top, left = ph // 2, pw // 2
        if ph or pw:
            img = cv2.copyMakeBorder(img, top, ph - top, left, pw - left, cv2.BORDER_REFLECT_101)
        blob = cv2.dnn.blobFromImage(img, self.scale, None, (self.mean,) * 3, swapRB=self.rgb, crop=False)
        y = self.sess.run(None, {self.input: blob})[0][0, :, top:top + h, left:left + w]
        y = np.clip(y.transpose(1, 2, 0) * self.out_alpha + self.out_beta + 0.5, 0, 255).astype(np.uint8)
        out = cv2.cvtColor(y, cv2.COLOR_RGB2BGR) if self.rgb else np.ascontiguousarray(y)
        if self.size:
            out = cv2.resize(out, (w0, h0), interpolation=cv2.INTER_LINEAR)
        return out


def make(name: str, threads: int, models_dir: Path = MODELS) -> OnnxMethod:
    model, size = parse(name)
    path = models_dir / f"{model}.onnx"
    if not path.exists() or not path.with_suffix(".json").exists():
        raise ValueError(f"no model {path} with its .json sidecar; export it first (uie_bench.export)")
    return OnnxMethod(path, threads, size)
