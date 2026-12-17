import numpy as np
import pytest


@pytest.fixture
def frames():
    """Six small synthetic BGR frames: a blue-green cast, a gradient, a moving bright patch, noise."""
    rng = np.random.default_rng(0)
    h, w = 64, 96
    out = []
    for k in range(6):
        x = np.linspace(0, 1, w)[None, :, None]
        base = np.array([150, 110, 30], np.float32) * (0.5 + 0.5 * x)  # B, G, R
        img = np.broadcast_to(base, (h, w, 3)).copy()
        img[5:20, (4 * k) % w:(4 * k) % w + 12] = 230
        img += rng.normal(0, 3, img.shape)
        out.append(np.clip(img, 0, 255).astype(np.uint8))
    return out
