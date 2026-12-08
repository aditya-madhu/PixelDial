"""Fixed 4x reference benchmark with RGB PSNR and local SSIM."""
import base64
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

SAMPLES = {"portrait": "Portrait", "launch": "Rocket launch", "type": "Fine lettering", "line": "Line art"}
FIXTURES = Path(__file__).with_name("fixtures")


def window_mean(array):
    # Summed-area table gives uniform 7x7 windows without edge padding.
    sums = np.pad(array, ((1, 0), (1, 0), (0, 0))).cumsum(0).cumsum(1)
    return (sums[7:, 7:] - sums[:-7, 7:] - sums[7:, :-7] + sums[:-7, :-7]) / 49


def metrics(reference, result):
    a, b = (np.asarray(im, dtype=np.float64) for im in (reference, result))
    mse = np.mean((a - b) ** 2)
    ma, mb = window_mean(a), window_mean(b)
    va, vb = window_mean(a * a) - ma**2, window_mean(b * b) - mb**2
    cov = window_mean(a * b) - ma * mb
    c1, c2 = (255 * .01)**2, (255 * .03)**2
    ssim = ((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma**2 + mb**2 + c1) * (va + vb + c2))
    return {"psnr": round(float(10 * np.log10(255**2 / mse)), 3) if mse else "∞",
            "ssim": round(float(ssim.mean()), 5)}


def thumbnail(image):
    buf = BytesIO()
    image.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def measure(key, device, engine):
    with Image.open(FIXTURES / (key + ".png")) as source:
        original = source.convert("RGB")
    low = original.resize((original.width // 4, original.height // 4), Image.Resampling.BICUBIC)
    row = {"name": SAMPLES[key], "reference": thumbnail(original)}
    for method in ("bicubic", "ai"):
        start = perf_counter()
        if method == "ai":
            restored, _ = engine(low, device)
        else:
            restored = low.resize(original.size, Image.Resampling.BICUBIC)
        seconds = perf_counter() - start
        row[method] = dict(metrics(original, restored), seconds=round(seconds, 5), image=thumbnail(restored))
    return row
