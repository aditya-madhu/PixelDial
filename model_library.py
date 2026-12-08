"""Curated 4× NCNN models for PixelDial's bundled Vulkan engine."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import os
import tempfile
from urllib.request import urlopen


@dataclass(frozen=True)
class Model:
    name: str
    stem: str
    description: str
    sizes: tuple[int, int]  # .param and .bin
    weights_hash: str = ""


CATALOG = {
    "photo": Model("Photo", "realesrgan-x4plus", "General photographs and landscapes.", (116029, 33424520)),
    "illustration": Model("Illustration", "realesrgan-x4plus-anime", "Drawings, illustrations and line art.", (30290, 8943500)),
    "animation": Model("Animation", "realesr-animevideov3-x4", "Frames from animated video.", (3077, 1247368)),
    "general": Model("General v3", "RealESRGAN_General_x4_v3", "Compact general-purpose photo model.", (5019, 2435272),
                     "85ee266b632a765a725425ba6a5620c088c8aa2939a03063b2d83b3462724cc1"),
    "gentle": Model("General v3 · weak denoise", "RealESRGAN_General_WDN_x4_v3", "Lighter noise removal for textured photos.", (5019, 2435272),
                    "74eae91a6230cbe5b931be6c49141faaff0034976933d4da9accb77c329c8a78"),
}
SOURCE = "https://raw.githubusercontent.com/upscayl/custom-models/4b6d2cfa59c7442af115dfc6e50fd8d7d40b96ef/models/"
PARAM_HASH = "22174924330297357434ad21ed0af7f4b820008d2a502b492754d130d4142714"
EXTENSIONS = (".param", ".bin")


def installed(directory, model):
    try:
        return all((directory / (model.stem + ext)).stat().st_size == size
                   for ext, size in zip(EXTENSIONS, model.sizes))
    except OSError:
        return False


def download(directory, model):
    if not model.weights_hash:
        raise ValueError("Run Setup AI.cmd to restore this bundled model.")
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        for ext, size, digest in zip(EXTENSIONS, model.sizes, (PARAM_HASH, model.weights_hash)):
            filename = model.stem + ext
            with urlopen(SOURCE + filename, timeout=30) as response:
                data = response.read(size + 1)
            if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("The model download failed its integrity check. Please retry.")
            (Path(temp) / filename).write_bytes(data)
        for ext in EXTENSIONS:
            filename = model.stem + ext
            os.replace(Path(temp) / filename, directory / filename)
