"""MobileIE's re-parameterised network (Yan et al., ICCV 2025), trained on UIEB, to ONNX.

The network is re-implemented here from the published code (github.com/AVC2-UESTC/MobileIE, Apache-2.0,
commit 7030d12, model/lle.py MobileIELLENetS and model/utils.py FSTS). The published UIEB checkpoint is already
re-parameterised (pretrain/uieb_best_slim.pkl, 4,075 parameters), and its state dict loads strictly. (The published
loader uses strict=False, which would hide a mismatch.)

The network is fully convolutional with no downsampling, so any frame size works. Its only global operation is the
channel attention's average pool.

Input: RGB in [0, 1], NCHW. Output: RGB, clipped to [0, 1] as the published test code does.

    uv run --group export python -m uie_bench.export.mobileie \
        --weights ~/data/models/mobileie/uieb_best_slim.pkl --out models/
"""
from __future__ import annotations

import argparse
from pathlib import Path

import torch
from torch import nn

from . import check_onnx_matches, write_sidecar
from ..frames import sha256_file


class FSTS(nn.Module):
    """Feature self-transform, re-parameterised: w1*f(x) * w2*f(x) + bias."""

    def __init__(self, block1: nn.Module, channels: int):
        super().__init__()
        self.block1 = block1
        self.weight1 = nn.Parameter(torch.zeros(1))
        self.weight2 = nn.Parameter(torch.zeros(1))
        self.bias = nn.Parameter(torch.zeros(1, channels, 1, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        y = self.block1(x)
        return (self.weight1 * y) * (self.weight2 * y) + self.bias


class MobileIE(nn.Module):
    def __init__(self, channels: int = 12):
        super().__init__()
        self.head = FSTS(nn.Sequential(nn.Conv2d(3, channels, 5, 1, 2), nn.PReLU(channels),
                                       nn.Conv2d(channels, channels, 3, 1, 1)), channels)
        self.body = FSTS(nn.Conv2d(channels, channels, 3, 1, 1), channels)
        self.att = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Conv2d(channels, channels, 1), nn.Sigmoid())
        self.att1 = nn.Sequential(nn.Conv2d(1, channels, 1, 1), nn.Sigmoid())
        self.tail = nn.Conv2d(channels, 3, 3, 1, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x1 = self.body(self.head(x))
        x2 = self.att(x1)
        max_out, _ = torch.max(x2 * x1, dim=1, keepdim=True)
        x3 = self.att1(max_out)
        return self.tail(x3 * x2 * x1)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--opset", type=int, default=17)
    a = ap.parse_args(argv)

    model = MobileIE()
    model.load_state_dict(torch.load(a.weights, map_location="cpu", weights_only=True), strict=True)
    model.eval()

    a.out.mkdir(parents=True, exist_ok=True)
    onnx_path = a.out / "mobileie.onnx"
    torch.onnx.export(model, (torch.zeros(1, 3, 256, 256),), str(onnx_path), input_names=["input"],
                      output_names=["output"], dynamic_axes={"input": {2: "h", 3: "w"}, "output": {2: "h", 3: "w"}},
                      opset_version=a.opset, dynamo=False)
    err_256 = check_onnx_matches(model, onnx_path, (1, 3, 256, 256))
    err_720 = check_onnx_matches(model, onnx_path, (1, 3, 720, 1280))
    side = write_sidecar(onnx_path, {
        "name": "mobileie",
        "paper": "Yan, Li, Zhang, Liu, Shi, Zhu & Zhang, MobileIE: An Extremely Lightweight and Effective ConvNet for "
                 "Real-Time Image Enhancement on Mobile Devices, ICCV 2025, pp. 21949-21960, "
                 "doi:10.1109/ICCV51701.2025.02038",
        "source": "https://github.com/AVC2-UESTC/MobileIE @ 7030d125e28a0b9c30075f84f79f165acd13bdc5, "
                  "pretrain/uieb_best_slim.pkl (Apache-2.0)",
        "weights_sha256": sha256_file(a.weights),
        "trained_on": "UIEB",
        "color": "rgb",
        "input_range": [0.0, 1.0],
        "output_range": [0.0, 1.0],
        "multiple": 1,
        "native_size": None,
        "opset": a.opset,
        "torch": torch.__version__,
        "max_abs_diff_vs_torch": {"256x256": err_256, "1280x720": err_720},
    })
    print(f"wrote {onnx_path} and {side}; max |torch - onnx| = {err_256:.2e} (256), {err_720:.2e} (1280x720)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
