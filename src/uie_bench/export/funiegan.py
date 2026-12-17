"""FUnIE-GAN's generator (Islam, Xia & Sattar, IEEE RA-L 2020) to ONNX.

The network is re-implemented here from the published PyTorch code (github.com/xahidbuffon/FUnIE-GAN, MIT licence,
commit 8f934c8, PyTorch/nets/funiegan.py). Module names match the published checkpoint, so its state dict loads
strictly. It is a five-level U-Net with stride-2 4x4 convolutions, so the input sides must be multiples of 32.

Input: RGB in [-1, 1], NCHW. Output: tanh, RGB in [-1, 1]. The authors run it at 256x256.

    uv run --group export python -m uie_bench.export.funiegan \
        --weights ~/data/models/funiegan/funie_generator.pth --out models/
"""
from __future__ import annotations

import argparse
from pathlib import Path

import torch
from torch import nn

from . import check_onnx_matches, write_sidecar
from ..frames import sha256_file


class Down(nn.Module):
    def __init__(self, cin: int, cout: int, bn: bool = True):
        super().__init__()
        layers: list[nn.Module] = [nn.Conv2d(cin, cout, 4, 2, 1, bias=False)]
        if bn:
            layers.append(nn.BatchNorm2d(cout, momentum=0.8))
        layers.append(nn.LeakyReLU(0.2))
        self.model = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.model(x)


class Up(nn.Module):
    def __init__(self, cin: int, cout: int):
        super().__init__()
        self.model = nn.Sequential(
            nn.ConvTranspose2d(cin, cout, 4, 2, 1, bias=False),
            nn.BatchNorm2d(cout, momentum=0.8),
            nn.ReLU(),
        )

    def forward(self, x: torch.Tensor, skip: torch.Tensor) -> torch.Tensor:
        return torch.cat((self.model(x), skip), 1)


class FunieGenerator(nn.Module):
    def __init__(self):
        super().__init__()
        self.down1 = Down(3, 32, bn=False)
        self.down2 = Down(32, 128)
        self.down3 = Down(128, 256)
        self.down4 = Down(256, 256)
        self.down5 = Down(256, 256, bn=False)
        self.up1 = Up(256, 256)
        self.up2 = Up(512, 256)
        self.up3 = Up(512, 128)
        self.up4 = Up(256, 32)
        self.final = nn.Sequential(
            nn.Upsample(scale_factor=2),
            nn.ZeroPad2d((1, 0, 1, 0)),
            nn.Conv2d(64, 3, 4, padding=1),
            nn.Tanh(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        d1 = self.down1(x)
        d2 = self.down2(d1)
        d3 = self.down3(d2)
        d4 = self.down4(d3)
        d5 = self.down5(d4)
        u = self.up1(d5, d4)
        u = self.up2(u, d3)
        u = self.up3(u, d2)
        u = self.up4(u, d1)
        return self.final(u)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--opset", type=int, default=17)
    a = ap.parse_args(argv)

    model = FunieGenerator()
    state = torch.load(a.weights, map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)
    model.eval()

    a.out.mkdir(parents=True, exist_ok=True)
    onnx_path = a.out / "funiegan.onnx"
    dummy = torch.zeros(1, 3, 256, 256)
    torch.onnx.export(model, (dummy,), str(onnx_path), input_names=["input"], output_names=["output"],
                      dynamic_axes={"input": {2: "h", 3: "w"}, "output": {2: "h", 3: "w"}},
                      opset_version=a.opset, dynamo=False)
    err_256 = check_onnx_matches(model, onnx_path, (1, 3, 256, 256))
    err_720 = check_onnx_matches(model, onnx_path, (1, 3, 736, 1280))
    side = write_sidecar(onnx_path, {
        "name": "funiegan",
        "paper": "Islam, Xia & Sattar, Fast Underwater Image Enhancement for Improved Visual Perception, "
                 "IEEE RA-L 5(2):3227-3234, 2020, doi:10.1109/LRA.2020.2974710",
        "source": "https://github.com/xahidbuffon/FUnIE-GAN @ 8f934c834c94e007b00866186b9ee624dc2b7b69, "
                  "PyTorch/models/funie_generator.pth (MIT)",
        "weights_sha256": sha256_file(a.weights),
        "color": "rgb",
        "input_range": [-1.0, 1.0],
        "output_range": [-1.0, 1.0],
        "multiple": 32,
        "native_size": [256, 256],
        "opset": a.opset,
        "torch": torch.__version__,
        "max_abs_diff_vs_torch": {"256x256": err_256, "1280x736": err_720},
    })
    print(f"wrote {onnx_path} and {side}; max |torch - onnx| = {err_256:.2e} (256), {err_720:.2e} (1280x736)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
