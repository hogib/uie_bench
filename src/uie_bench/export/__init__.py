"""Converting published enhancement models to ONNX, on the laptop. Needs the `export` dependency group:

    uv run --group export python -m uie_bench.export.funiegan --weights ... --out models/

Weights are always loaded with torch.load(weights_only=True): a checkpoint is data, never code.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..frames import sha256_file


def write_sidecar(onnx_path: Path, meta: dict) -> Path:
    """The metadata the runtime needs (input range, size multiple), next to the model, with the model's hash."""
    meta = dict(meta, onnx_sha256=sha256_file(onnx_path), onnx_file=onnx_path.name)
    side = onnx_path.with_suffix(".json")
    side.write_text(json.dumps(meta, indent=1) + "\n")
    return side


def check_onnx_matches(model, onnx_path: Path, shape: tuple[int, int, int, int], seed: int = 0) -> float:
    """Largest absolute difference between PyTorch and ONNX Runtime outputs on one random input."""
    import onnxruntime as ort
    import torch

    x = np.random.default_rng(seed).uniform(-1, 1, shape).astype(np.float32)
    with torch.no_grad():
        ref = model(torch.from_numpy(x)).numpy()
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    got = sess.run(None, {sess.get_inputs()[0].name: x})[0]
    return float(np.abs(ref - got).max())
