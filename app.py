from io import BytesIO
from pathlib import Path
import os
import http.client
import json
import platform
import re
import shutil
import sqlite3
from contextlib import closing
import secrets
import time
import subprocess
import tempfile
import threading
import webbrowser

import model_library
from quality import SAMPLES, measure

from flask import has_request_context, Flask, abort, render_template, request, send_file
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent
MODEL = "realesrgan-x4plus"
MODELS = {key: item.stem for key, item in model_library.CATALOG.items()}
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 24 * 1024 * 1024
launch_image = None
token = secrets.token_urlsafe(32)
slot = threading.Lock()
batches = {}
batch_lock = threading.Lock()


def valid_token():
    return (request.headers.get("X-PixelDial") or request.headers.get("X-DetailLab")) == token


class ExportJob(threading.Event):
    def __init__(self):
        super().__init__()
        self.progress = {"stage": "Preparing image", "done": 0, "total": 0}
        self.devices = {}

    def report(self, stage, done=0, total=0):
        self.progress = dict(stage=stage, done=done, total=total, retry_tile=getattr(self, "tile", None))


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
            batches[key] = (ExportJob(), now)
            return dict(id=key)
        key = request.args.get("id")
        if key not in batches:
            return fail("Batch has expired.", 404)
        if action == "progress":
            return batches[key][0].progress
        if action == "cancel":
            batches[key][0].set()
        elif action == "close":
            batches.pop(key)[0].set()
        else:
            abort(404)
    return "", 204


def engines():
    return sorted((ROOT / "engine").rglob("realesrgan-ncnn-vulkan.exe"))


def engine_path(model=MODEL):
    spec = next(item for item in model_library.CATALOG.values() if item.stem == model)
    return next((exe for exe in engines() if model_library.installed(exe.parent / "models", spec)), None)


def model_state():
    rows = [dict(id=key, name=m.name, description=m.description, installed=bool(engine_path(m.stem)),
                 downloadable=bool(m.weights_hash), size=sum(m.sizes))
            for key, m in model_library.CATALOG.items()]
    available = [row["id"] for row in rows if row["installed"]]
    default = available[0] if available else None
    try:
        saved = default_file.read_text(encoding="utf-8").strip()
        if saved in available:
            default = saved
    except (OSError, UnicodeError):
        pass
    return dict(models=rows, default=default, engine=bool(engines()))


default_file = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "PixelDial" / "default-model.txt"


@app.get("/models")
def list_models():
    if not valid_token():
        abort(403)
    return model_state()


@app.post("/models/<key>/<action>")
def manage_model(key, action):
    if not valid_token():
        abort(403)
    if key not in MODELS or action not in ("download", "default"):
        abort(404)
    if not slot.acquire(blocking=False):
        return engine_busy()
    try:
        if action == "download":
            if not engine_path(MODELS[key]):
                binaries = engines()
                if not binaries:
                    return fail("Run Setup AI.cmd to install the Vulkan engine first.", 409)
                model_library.download(binaries[0].parent / "models", model_library.CATALOG[key])
        else:
            if not engine_path(MODELS[key]):
                return fail("Install this model before choosing it as the default.", 409)
            default_file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=default_file.parent) as tmp:
                staged = Path(tmp) / "default"
                staged.write_text(key, encoding="utf-8")
                os.replace(staged, default_file)
        return model_state()
    except ValueError as exc:
        return fail(str(exc), 400)
    except (OSError, EOFError, http.client.HTTPException):
        return fail("Could not download or save the model settings. Check the connection and folder permissions, then retry.", 503)
    finally:
        slot.release()


@app.before_request
def local_only():
    if request.host.split(":")[0] not in ("localhost", "127.0.0.1"):
        abort(403)


@app.get("/")
def home():
    state = model_state()
    return render_template("index.html", token=token, ready=bool(state["default"]), library=state,
                           launch_name=launch_image.name if launch_image else "")


@app.get("/launch-image")
def open_launch_image():
    if not valid_token():
        abort(403)
    if launch_image is None or not launch_image.is_file():
        abort(404)
    response = send_file(launch_image, mimetype="image/png", conditional=False)
    response.cache_control.no_store = True
    return response


def fail(message, status=400):
    return message, status, {"Content-Type": "text/plain; charset=utf-8"}


def engine_busy():
    message, status, headers = fail("Another image is processing. Try again shortly.", 409)
    headers["X-PixelDial-Busy"] = "1"
    return message, status, headers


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


class GpuMemoryError(EngineError):
    pass


def upscale(image, device, event=None, model=MODEL):
    low_memory = has_request_context() and request.args.get("low_memory") == "1"
    tile = getattr(event, "tile", None) or (64 if low_memory else 128)
    while True:
        try:
            return upscale_once(image, device, event, model, tile)
        except GpuMemoryError:
            if tile <= 32:
                raise
            tile //= 2
            if event is not None:
                event.tile = tile
                event.report(f"GPU memory retry · {tile} px tiles")
            check_cancel(event)


def upscale_once(image, device, event, model, tile):
    check_cancel(event)
    exe = engine_path(model)
    if not exe:
        raise EngineError(f"Engine or model {model} is missing. Run Setup AI.cmd and reload.")
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "input.png", Path(tmp) / "output.png"
        image.save(src)
        command = [str(exe), "-i", str(src), "-o", str(dst), "-m", "models",
                   "-n", model, "-s", "4", "-t", str(tile)]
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
        log = stderr.decode(errors="replace")
        if re.search(r"VK_ERROR_OUT_OF_(DEVICE|HOST)_MEMORY|out of (device |gpu )?memory|vkAllocateMemory failed", log, re.I):
            raise GpuMemoryError("GPU memory exhausted. Try a smaller image.")
        if proc.returncode or not dst.is_file():
            raise EngineError("The GPU engine failed. Check the selected device and Vulkan driver.")
        try:
            with Image.open(dst) as result_image:
                if result_image.size != (image.width * 4, image.height * 4):
                    raise EngineError("The engine returned unexpected output dimensions.")
                output = result_image.convert("RGB")
        except (OSError, ValueError) as exc:
            raise EngineError("The GPU engine returned an unreadable image. Retry the export or check the driver.") from exc
        devices = dict(re.findall(r"^\[(\d+) ([^\]\r\n]+)\]\s+queueC=", log, re.MULTILINE))
        if event is not None:
            event.devices = devices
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
        return engine_busy()
    try:
        with Image.open(ROOT / "sample.png") as sample:
            start = time.perf_counter()
            key = request.args.get("model", "photo")
            if key not in MODELS:
                return fail("Unknown model.")
            output, devices = upscale(sample, device, model=MODELS[key])
            seconds = round(time.perf_counter() - start, 2)
        name = devices.get(device)
        if not device and len(devices) == 1:
            name = next(iter(devices.values()))
        return dict(model=key, device=name or ("GPU " + device if device else "Engine default (adapter unconfirmed)"),
                    devices=devices, seconds=seconds, width=output.width, height=output.height)
    finally:
        slot.release()


def export_ai(image, device, scale, event, block=768, overlap=32, model=MODEL, tiled_size=None):
    if scale == 4 and tiled_size is None:
        if event is not None:
            event.report("Upscaling image")
        return upscale(image, device, event, model)[0]
    # Project each tile onto the same output grid. Overlap supplies Lanczos context.
    output = Image.new("RGB", tiled_size or (image.width * 2, image.height * 2))
    sx, sy = output.width / image.width, output.height / image.height
    total = ((image.width + block - 1) // block) * ((image.height + block - 1) // block)
    done = 0
    for y in range(0, image.height, block):
        for x in range(0, image.width, block):
            right, bottom = min(x + block, image.width), min(y + block, image.height)
            left, top = max(0, x - overlap), max(0, y - overlap)
            tile = image.crop((left, top, min(image.width, right + overlap), min(image.height, bottom + overlap)))
            if event is not None:
                event.report(f"Processing tile {done + 1} of {total}", done, total)
            full, _ = upscale(tile, device, event, model)
            x0, y0 = round(x*sx), round(y*sy)
            x1, y1 = round(right*sx), round(bottom*sy)
            box = (max(0, (x0/sx-left)*4), max(0, (y0/sy-top)*4),
                   min(full.width, (x1/sx-left)*4), min(full.height, (y1/sy-top)*4))
            try:
                core = full.resize((x1-x0, y1-y0), Image.Resampling.LANCZOS, box=box)
            finally:
                full.close()
            output.paste(core, (x0, y0))
            done += 1
    return output


@app.post("/performance")
def performance():
    if not valid_token():
        abort(403)
    model = request.args.get("model") or model_state()["default"] or "photo"
    side = request.args.get("size", type=int)
    scale = request.args.get("scale", type=int)
    if model not in MODELS or side not in (64, 256, 512) or scale not in (2, 4):
        return fail("Invalid benchmark settings.")
    try:
        device = requested_device()
    except ValueError:
        return fail("Invalid GPU index.")
    if not slot.acquire(blocking=False):
        return engine_busy()
    try:
        with Image.open(ROOT / "static" / "mountain-cabin.jpg") as sample:
            image = ImageOps.fit(sample.convert("RGB"), (side, side))
        job = ExportJob()
        if "batch" in request.args:
            with batch_lock:
                entry = batches.get(request.args["batch"])
            if not entry:
                return fail("Job expired.", 409)
            job = entry[0]
            check_cancel(job)
        start = time.perf_counter()
        report = dict(system=platform.platform(), model=model, scale=scale,
                      input=[side, side], requested_device=device or "auto")
        try:
            restored = export_ai(image, device, scale, job, model=MODELS[model])
            data = BytesIO()
            restored.save(data, "PNG")
            data.seek(0)
            with Image.open(data) as check:
                check.load()
                if check.size != (side * scale, side * scale):
                    raise EngineError("Export dimension check failed.")
            report.update(completed=True, output=list(restored.size), png_bytes=data.getbuffer().nbytes)
        except (EngineError, OSError) as exc:
            report.update(completed=False, error=str(exc))
        report["seconds"] = round(time.perf_counter() - start, 3)
        report["adapter"] = job.devices.get(device) or (
            next(iter(job.devices.values())) if len(job.devices) == 1 else "Unconfirmed")
        report["low_memory"] = request.args.get("low_memory") == "1"
        report["retry_tile"] = getattr(job, "tile", None)
        if report["completed"]:
            try:
                benchmark_history(report)
            except (OSError, sqlite3.Error):
                report["history_error"] = "Timing succeeded, but history could not be saved."
        return report
    finally:
        slot.release()


preset_file = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "PixelDial" / "presets.sqlite3"


def benchmark_history(report=None):
    preset_file.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(preset_file, timeout=5)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS benchmark_runs (id INTEGER PRIMARY KEY, result TEXT NOT NULL)")
        if report is not None:
            report["timestamp"] = int(time.time())
            db.execute("INSERT INTO benchmark_runs(result) VALUES (?)", (json.dumps(report),))
            db.execute("DELETE FROM benchmark_runs WHERE id NOT IN (SELECT id FROM benchmark_runs ORDER BY id DESC LIMIT 100)")
        return [json.loads(row[0]) for row in db.execute("SELECT result FROM benchmark_runs ORDER BY id DESC")]


@app.get("/performance/history")
def performance_history():
    if not valid_token():
        abort(403)
    try:
        return {"runs": benchmark_history()}
    except (OSError, sqlite3.Error):
        return fail("Could not read benchmark history.", 503)


@app.route("/presets", methods=["GET", "POST", "DELETE"])
def presets():
    if not valid_token():
        abort(403)
    try:
        preset_file.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(preset_file, timeout=5)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS presets (name TEXT PRIMARY KEY, settings TEXT NOT NULL)")
            if request.method != "GET":
                body = request.get_json(silent=True)
                if not isinstance(body, dict):
                    return fail("Invalid preset.")
                name = body.get("name")
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
                    return fail("Choose a preset name of 1–60 characters.")
                name = name.strip()
                if request.method == "DELETE":
                    db.execute("DELETE FROM presets WHERE name=?", (name,))
                else:
                    settings = {k: body.get(k) for k in ("mode", "model", "scale", "format", "strength")}
                    if (settings["mode"] not in ("ai", "bicubic") or settings["model"] not in MODELS
                            or settings["scale"] not in ("2", "4") or settings["format"] not in ("jpeg", "png")
                            or type(settings["strength"]) is not int or not 0 <= settings["strength"] <= 100):
                        return fail("Invalid export settings.")
                    axis = body.get("axis", "")
                    target = body.get("target", 2560)
                    low_memory = body.get("low_memory", False)
                    if axis not in ("", "width", "height", "longest") or type(target) is not int or target < 1 or type(low_memory) is not bool:
                        return fail("Invalid target or memory setting.")
                    settings.update(axis=axis, target=target, low_memory=low_memory)
                    db.execute("INSERT OR REPLACE INTO presets VALUES (?, ?)", (name, json.dumps(settings)))
            return {"presets": {name: json.loads(value) for name, value in db.execute("SELECT * FROM presets")}}
    except (OSError, sqlite3.Error, ValueError):
        return fail("Could not read or save the local presets file.", 500)


@app.get("/quality")
def quality_page():
    return render_template("quality.html", token=token, samples=SAMPLES, ready=bool(engine_path() and engine_path(MODELS["illustration"])))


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
        return engine_busy()
    try:
        mode = request.args.get("model", "photo")
        if mode not in MODELS:
            return fail("Unknown model.")
        return measure(key, device, lambda image, gpu: upscale(image, gpu, model=MODELS[mode]))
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
        return engine_busy()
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
    model = request.args.get("model") or model_state()["default"] or "photo"
    if model not in MODELS:
        return fail("Unknown model.")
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
        return engine_busy()
    pending_draft = None
    try:
        device = requested_device() if mode == "ai" else ""
        with Image.open(BytesIO(request.get_data())) as source:
            if source.format not in ("JPEG", "PNG", "WEBP") or source.width * source.height > 16_000_000:
                return fail("Choose a JPG, PNG or WebP up to 16 megapixels.")
            im = ImageOps.exif_transpose(source).convert("RGBA")
        axis = request.args.get("axis")
        numerator, denominator = scale, 1
        if axis is not None:
            length = request.args.get("target", type=int)
            sides = {"width": im.width, "height": im.height, "longest": max(im.size)}
            if axis not in sides or not length or length < 1 or length > 4 * sides[axis]:
                return fail("Choose a positive target up to 4× the original dimension.")
            numerator, denominator = length, sides[axis]
            scale = 2 if numerator <= 2 * denominator else 4
        if "x" in request.args or "y" in request.args:
            x, y = (float(request.args[k]) for k in ("x", "y"))
            if not (0 <= x <= 1 and 0 <= y <= 1):
                return fail("Invalid preview position.")
            w, h = min(192, im.width), min(192, im.height)
            left = min(max(0, int(x * im.width) - w // 2), im.width - w)
            top = min(max(0, int(y * im.height) - h // 2), im.height - h)
            im = im.crop((left, top, left + w, top + h))
        size = tuple(max(1, (2 * side * numerator + denominator) // (2 * denominator)) for side in im.size)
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
            tiled_size = size if scale == 4 and im.width * im.height * 16 > 48_000_000 else None
            out = export_ai(rgb, device, scale, event, model=MODELS[model], tiled_size=tiled_size)
            if out.size != size:
                out = out.resize(size, Image.Resampling.LANCZOS)
            if transparent:
                out.putalpha(alpha.resize(size, Image.Resampling.BICUBIC))
            check_cancel(event)
            if key:
                save_draft(key, reference, out)
                pending_draft = folder
            if strength < 100:
                out = Image.blend(reference, out, strength / 100)
        check_cancel(event)
        if event is not None:
            event.report("Encoding export")
        response = encoded_image(out, fmt)
        check_cancel(event)
        if getattr(event, "tile", None):
            response.headers["X-PixelDial-Retry-Tile"] = str(event.tile)
        pending_draft = None
        return response
    except (UnidentifiedImageError, Image.DecompressionBombError, ValueError, KeyError):
        return fail("This image or preview position could not be read.")
    except OSError:
        return fail("The image or local engine files could not be read.")
    finally:
        if pending_draft is not None:
            shutil.rmtree(pending_draft, ignore_errors=True)
        slot.release()


if __name__ == "__main__":
    import argparse
    from werkzeug.serving import make_server
    parser = argparse.ArgumentParser()
    parser.add_argument("--open-image", type=Path, help="Open a local PNG in the editor")
    args = parser.parse_args()
    if args.open_image:
        launch_image = args.open_image.resolve()
        if (not launch_image.is_file() or launch_image.suffix.lower() != ".png"
                or launch_image.stat().st_size > 24 * 1024 * 1024):
            parser.error("Choose a PNG file up to 24 MiB.")
    server = make_server("127.0.0.1", 0, app, threaded=True)
    url = f"http://127.0.0.1:{server.server_port}"
    print("Open", url, " | Close this window to stop.", flush=True)
    webbrowser.open(url)
    server.serve_forever()
