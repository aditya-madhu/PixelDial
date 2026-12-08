from io import BytesIO
from pathlib import Path
import os
import re
import shutil
import secrets
import time
import subprocess
import tempfile
import threading
import webbrowser

from quality import SAMPLES, measure

from flask import Flask, abort, render_template, request, send_file
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent
MODEL = "realesrgan-x4plus"
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 24 * 1024 * 1024
token = secrets.token_urlsafe(32)
slot = threading.Lock()
batches = {}
batch_lock = threading.Lock()


def valid_token():
    return (request.headers.get("X-PixelDial") or request.headers.get("X-DetailLab")) == token


class Cancelled(Exception):
    pass


def check_cancel(event):
    if event is not None and event.is_set():
        raise Cancelled()


@app.errorhandler(Cancelled)
def cancelled(_error):
    return fail("Cancelled.", 409)


@app.post("/batch/<action>")
def batch_control(action):
    if not valid_token():
        abort(403)
    with batch_lock:
        if action == "open":
            now = time.monotonic()
            for key, (_, started) in list(batches.items()):
                if now - started > 86400:
                    del batches[key]
            key = secrets.token_urlsafe(20)
            batches[key] = (threading.Event(), now)
            return dict(id=key)
        key = request.args.get("id")
        if key not in batches:
            return fail("Batch has expired.", 404)
        if action == "cancel":
            batches[key][0].set()
        elif action == "close":
            batches.pop(key)[0].set()
        else:
            abort(404)
    return "", 204


def engine_path():
    for exe in (ROOT / "engine").rglob("realesrgan-ncnn-vulkan.exe"):
        if all((exe.parent / "models" / (MODEL + ext)).is_file() for ext in (".param", ".bin")):
            return exe


@app.before_request
def local_only():
    if request.host.split(":")[0] not in ("localhost", "127.0.0.1"):
        abort(403)


@app.get("/")
def home():
    return render_template("index.html", token=token, ready=bool(engine_path()))


def fail(message, status=400):
    return message, status, {"Content-Type": "text/plain; charset=utf-8"}


class EngineError(Exception):
    pass


@app.errorhandler(EngineError)
def engine_error(error):
    return fail(str(error), 503)


def requested_device():
    device = request.args.get("gpu") or os.environ.get("PIXELDIAL_GPU") or os.environ.get("DETAIL_LAB_GPU", "")
    if device and not re.fullmatch(r"[0-9]{1,2}", device):
        raise ValueError("Invalid device index.")
    return device


def upscale(image, device, event=None):
    check_cancel(event)
    exe = engine_path()
    if not exe:
        raise EngineError("Install the Windows engine using Setup AI.cmd and reload.")
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "input.png", Path(tmp) / "output.png"
        image.save(src)
        command = [str(exe), "-i", str(src), "-o", str(dst), "-m", "models",
                   "-n", MODEL, "-s", "4", "-t", "128"]
        if device:
            command.extend(["-g", device])
        try:
            with subprocess.Popen(command, cwd=exe.parent, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as proc:
                deadline = time.monotonic() + 1200
                try:
                    while True:
                        check_cancel(event)
                        if time.monotonic() > deadline:
                            raise subprocess.TimeoutExpired(command, 1200)
                        try:
                            _, stderr = proc.communicate(timeout=0.25)
                            break
                        except subprocess.TimeoutExpired:
                            continue
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
        except subprocess.TimeoutExpired as exc:
            raise EngineError("The GPU job timed out. Try a smaller image.") from exc
        except OSError as exc:
            raise EngineError("The GPU engine could not start. Check the installation.") from exc
        if proc.returncode or not dst.is_file():
            raise EngineError("The GPU engine failed. Check the selected device and Vulkan driver.")
        with Image.open(dst) as result_image:
            if result_image.size != (image.width * 4, image.height * 4):
                raise EngineError("The engine returned unexpected output dimensions.")
            output = result_image.convert("RGB")
        log = stderr.decode(errors="replace")
        devices = dict(re.findall(r"^\[(\d+) ([^\]\r\n]+)\]\s+queueC=", log, re.MULTILINE))
        return output, devices


@app.post("/benchmark")
def benchmark():
    if not valid_token():
        abort(403)
    try:
        device = requested_device()
    except ValueError:
        return fail("Invalid GPU index.")
    if not slot.acquire(blocking=False):
        return fail("Another image is processing. Try again shortly.", 409)
    try:
        with Image.open(ROOT / "sample.png") as sample:
            start = time.perf_counter()
            output, devices = upscale(sample, device)
            seconds = round(time.perf_counter() - start, 2)
        name = devices.get(device)
        if not device and len(devices) == 1:
            name = next(iter(devices.values()))
        return dict(device=name or ("GPU " + device if device else "Engine default (adapter unconfirmed)"),
                    devices=devices, seconds=seconds, width=output.width, height=output.height)
    finally:
        slot.release()


def export_ai(image, device, scale, event, block=768, overlap=32):
    if scale == 4:
        return upscale(image, device, event)[0]
    # Downsample each padded 4x result before assembling the 2x canvas.
    output = Image.new("RGB", (image.width * 2, image.height * 2))
    for y in range(0, image.height, block):
        for x in range(0, image.width, block):
            right, bottom = min(x + block, image.width), min(y + block, image.height)
            left, top = max(0, x - overlap), max(0, y - overlap)
            tile = image.crop((left, top, min(image.width, right + overlap), min(image.height, bottom + overlap)))
            full, _ = upscale(tile, device, event)
            small = full.resize((tile.width * 2, tile.height * 2), Image.Resampling.LANCZOS)
            full.close()
            core = small.crop(((x-left)*2, (y-top)*2, (right-left)*2, (bottom-top)*2))
            output.paste(core, (x*2, y*2))
    return output


@app.get("/quality")
def quality_page():
    return render_template("quality.html", token=token, samples=SAMPLES, ready=bool(engine_path()))


@app.post("/quality/run/<key>")
def run_quality(key):
    if not valid_token():
        abort(403)
    if key not in SAMPLES:
        abort(404)
    try:
        device = requested_device()
    except ValueError:
        return fail("Invalid GPU index.")
    if not slot.acquire(blocking=False):
        return fail("Another image is processing. Try again shortly.", 409)
    try:
        return measure(key, device, upscale)
    finally:
        slot.release()


# Each editor result owns two lossless endpoints for repeatable blends.
draft_root = tempfile.TemporaryDirectory(prefix="pixeldial-blends-")


def draft_folder(key):
    if not re.fullmatch(r"[a-f0-9]{32}", key):
        abort(400)
    return Path(draft_root.name) / key


def save_draft(key, reference, enhanced):
    now = time.time()
    for entry in Path(draft_root.name).iterdir():
        if now - entry.stat().st_mtime > 3600:
            shutil.rmtree(entry, ignore_errors=True)
    folder = draft_folder(key)
    folder.mkdir()
    try:
        for name, image in (("reference", reference), ("enhanced", enhanced)):
            image.save(folder / (name + ".png"), compress_level=1)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def encoded_image(image, fmt):
    if fmt == "jpeg" and image.mode == "RGBA":
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        image = background
    data = BytesIO()
    image.save(data, format=fmt.upper(), quality=94)
    data.seek(0)
    return send_file(data, mimetype="image/" + fmt, max_age=0)


@app.route("/blend/<key>", methods=["POST", "DELETE"])
def blend_result(key):
    if not valid_token():
        abort(403)
    folder = draft_folder(key)
    if not slot.acquire(blocking=False):
        return fail("Another image is processing. Try again shortly.", 409)
    try:
        if request.method == "DELETE":
            shutil.rmtree(folder, ignore_errors=True)
            return "", 204
        fmt = request.args.get("format", "png")
        strength = request.args.get("strength", type=int)
        if fmt not in ("png", "jpeg") or strength is None or not 0 <= strength <= 100:
            return fail("Invalid export settings.")
        if not folder.is_dir():
            return fail("The cached result expired. Process the image again.", 410)
        os.utime(folder)
        with Image.open(folder / "reference.png") as ref, Image.open(folder / "enhanced.png") as ai:
            if fmt == "jpeg" and max(ref.size) > 65500:
                return fail("JPEG supports up to 65,500 pixels per side. Choose PNG.")
            if strength == 0:
                return encoded_image(ref, fmt)
            if strength == 100:
                return encoded_image(ai, fmt)
            return encoded_image(Image.blend(ref, ai, strength / 100), fmt)
    finally:
        slot.release()


@app.post("/process")
def process():
    if not valid_token():
        abort(403)
    mode = request.args.get("mode")
    fmt = request.args.get("format", "png")
    if mode not in ("ai", "bicubic") or fmt not in ("png", "jpeg"):
        return fail("Unknown processing option.")
    scale = request.args.get("scale", "4")
    if scale not in ("2", "4"):
        return fail("Choose 2× or 4×.")
    scale = int(scale)
    event = None
    if "batch" in request.args:
        with batch_lock:
            entry = batches.get(request.args["batch"])
        if entry is None:
            return fail("Batch has expired.", 409)
        event = entry[0]
        check_cancel(event)
    if not slot.acquire(blocking=False):
        return fail("Another image is processing. Try again shortly.", 409)
    try:
        device = requested_device() if mode == "ai" else ""
        with Image.open(BytesIO(request.get_data())) as source:
            if source.format not in ("JPEG", "PNG", "WEBP") or source.width * source.height > 16_000_000:
                return fail("Choose a JPG, PNG or WebP up to 16 megapixels.")
            im = ImageOps.exif_transpose(source).convert("RGBA")
        if "x" in request.args or "y" in request.args:
            x, y = (float(request.args[k]) for k in ("x", "y"))
            if not (0 <= x <= 1 and 0 <= y <= 1):
                return fail("Invalid preview position.")
            w, h = min(192, im.width), min(192, im.height)
            left = min(max(0, int(x * im.width) - w // 2), im.width - w)
            top = min(max(0, int(y * im.height) - h // 2), im.height - h)
            im = im.crop((left, top, left + w, top + h))
        size = (im.width * scale, im.height * scale)
        if scale == 4 and size[0] * size[1] > 48_000_000:
            return fail("Full output exceeds 48 megapixels. Choose 2× or preview a detail.")
        if fmt == "jpeg" and max(size) > 65500:
            return fail("JPEG supports up to 65,500 pixels per side. Choose PNG or a smaller export.")
        strength = request.args.get("strength", "100")
        if not strength.isdigit() or not 0 <= int(strength) <= 100:
            return fail("AI strength must be between 0 and 100.")
        strength = int(strength)
        key = request.args.get("draft")
        if key:
            folder = draft_folder(key)
            if folder.exists():
                return fail("This result already exists.", 409)
        alpha = im.getchannel("A")
        transparent = alpha.getextrema()[0] < 255
        reference = None
        if mode == "bicubic" or strength < 100 or key:
            source = im if transparent else im.convert("RGB")
            reference = source.resize(size, Image.Resampling.BICUBIC)
        check_cancel(event)
        if mode == "bicubic" or (strength == 0 and not key):
            out = reference
        else:
            rgb = im.convert("RGB")
            if transparent:
                # Extend visible edge colours into clear pixels before RGB-only inference.
                padded = im.convert("RGBa").filter(ImageFilter.BoxBlur(3)).convert("RGBA")
                rgb.paste(padded.convert("RGB"), mask=alpha.point(lambda a: 255 if a == 0 else 0))
            out = export_ai(rgb, device, scale, event)
            if transparent:
                out.putalpha(alpha.resize(size, Image.Resampling.BICUBIC))
            check_cancel(event)
            if key:
                save_draft(key, reference, out)
            if strength < 100:
                out = Image.blend(reference, out, strength / 100)
        check_cancel(event)
        response = encoded_image(out, fmt)
        check_cancel(event)
        return response
    except (UnidentifiedImageError, Image.DecompressionBombError, ValueError, KeyError):
        return fail("This image or preview position could not be read.")
    except OSError:
        return fail("The image or local engine files could not be read.")
    finally:
        slot.release()


if __name__ == "__main__":
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", 0, app, threaded=True)
    url = f"http://127.0.0.1:{server.server_port}"
    print("Open", url, " | Close this window to stop.", flush=True)
    webbrowser.open(url)
    server.serve_forever()
