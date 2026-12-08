from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageOps

import app
from quality import metrics


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.c = app.app.test_client()
        self.headers = {"X-PixelDial": app.token}
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        preset = patch.object(app, "preset_file", Path(self.tmp.name) / "presets.sqlite3")
        preset.start()
        self.addCleanup(preset.stop)

    def post(self, path, **kw):
        return self.c.post(path, headers=self.headers, **kw)

    @staticmethod
    def pack(im, fmt="PNG", **kw):
        buf = BytesIO()
        im.save(buf, fmt, **kw)
        return buf.getvalue()

    def test_format_scale_matrix(self):
        im = Image.new("RGB", (37, 53), "teal")
        for src in ("JPEG", "PNG", "WEBP"):
            for scale in (2, 4):
                for fmt in ("png", "jpeg"):
                    with self.subTest(src=src, scale=scale, fmt=fmt):
                        r = self.post(f"/process?mode=bicubic&scale={scale}&format={fmt}", data=self.pack(im, src))
                        self.assertEqual(r.status_code, 200)
                        out = Image.open(BytesIO(r.data))
                        out.load()
                        self.assertEqual((out.size, out.format), ((37*scale, 53*scale), fmt.upper()))

    def test_rotated_crop(self):
        im = Image.effect_noise((260, 210), 45).convert("RGB")
        exif = Image.Exif()
        exif[274] = 6
        raw = self.pack(im, "JPEG", exif=exif)
        oriented = ImageOps.exif_transpose(Image.open(BytesIO(raw)))
        r = self.post("/process?mode=bicubic&x=1&y=1&scale=2", data=raw)
        wanted = oriented.crop((18, 68, 210, 260)).resize((384, 384), Image.Resampling.BICUBIC)
        np.testing.assert_array_equal(Image.open(BytesIO(r.data)), wanted)

    def test_indexed_transparency(self):
        im = Image.new("P", (9, 4))
        im.putpalette([200, 10, 25, 15, 201, 68, 75, 80, 160]+[0]*759)
        im.putdata([i%3 for i in range(36)])
        raw = self.pack(im, transparency=bytes([0, 110, 255]))
        ref = Image.open(BytesIO(raw)).convert("RGBA").resize((18, 8), Image.Resampling.BICUBIC)
        r = self.post("/process?mode=bicubic&scale=2", data=raw)
        np.testing.assert_array_equal(Image.open(BytesIO(r.data)), ref)

    def test_rejected_input_and_recovery(self):
        good = self.pack(Image.new("RGB",(32,32)))
        for query in ("mode=x","mode=ai&model=bad","mode=bicubic&scale=3",
                      "mode=bicubic&y=0.5","mode=bicubic&x=nan&y=1","mode=bicubic&strength=101"):
            self.assertEqual(self.post("/process?"+query,data=good).status_code,400)
        for bad in (b"",good[:25],b"invalid",self.pack(Image.new("RGB",(4,4)),"BMP")):
            self.assertEqual(self.post("/process?mode=bicubic",data=bad).status_code,400)
        self.assertEqual(self.post("/process?mode=bicubic", data=b"x"*(24*1024*1024+1)).status_code,413)
        self.assertEqual(self.post("/process?mode=bicubic", data=good).status_code,200)

    def test_extreme_width_jpeg(self):
        raw = self.pack(Image.new("RGB",(32768,1)))
        self.assertEqual(self.post("/process?mode=bicubic&scale=2&format=jpeg", data=raw).status_code,400)
        self.assertEqual(Image.open(BytesIO(self.post("/process?mode=bicubic&scale=2",data=raw).data)).size,(65536,2))

    def test_cancel_and_job_isolation(self):
        a,b = [self.post("/batch/open").json["id"] for _ in range(2)]
        try:
            self.post("/batch/cancel?id="+a)
            self.assertEqual(self.post("/process?mode=ai&batch="+a).status_code,409)
            self.assertEqual(self.post("/batch/progress?id="+b).json["done"],0)
        finally:
            for job in (a,b): self.post("/batch/close?id="+job)
        self.assertEqual(self.post("/batch/progress?id="+a).status_code,404)

    def test_concurrent_preset_writes(self):
        def save(i):
            with app.app.test_client() as c:
                return c.post("/presets",headers=self.headers,json=dict(name=f"preset-{i}",mode="ai",model="photo",scale="2",format="png",strength=i)).status_code
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(save,range(12))),[200]*12)
        self.assertEqual(len(self.c.get("/presets",headers=self.headers).json["presets"]),12)
        self.assertEqual(self.post("/presets",json={"name":"  "}).status_code,400)

    def test_cancel_during_encoding_releases_cached_images(self):
        key = "f" * 32
        image = Image.new("RGB", (8, 8))
        path = "/process?mode=ai&scale=2&draft=" + key
        with patch.object(app, "export_ai", return_value=image.resize((16, 16))):
            with patch.object(app, "encoded_image", side_effect=app.Cancelled()):
                self.assertEqual(self.post(path, data=self.pack(image)).status_code, 409)
            self.assertFalse(app.draft_folder(key).exists())
            self.assertEqual(self.post(path, data=self.pack(image)).status_code, 200)
            self.c.delete("/blend/" + key, headers=self.headers)

    def test_corrupt_engine_output(self):
        # A driver can return success but leave an incomplete PNG in the work directory.
        from unittest.mock import MagicMock
        exe=Path(self.tmp.name)/"engine.exe"
        def incomplete(cmd, **kwargs):
            Path(cmd[cmd.index("-o")+1]).write_bytes(b"\x89PNG")
            proc=MagicMock()
            proc.__enter__.return_value=proc
            proc.communicate.return_value=(None,b"")
            proc.returncode=0
            return proc
        with patch.object(app,"engine_path",return_value=exe),patch("subprocess.Popen",side_effect=incomplete):
            for path in ("/benchmark","/quality/run/line"):
                with self.subTest(path=path):
                    self.assertEqual(self.post(path).status_code,503)

    def test_missing_engine_and_metrics(self):
        with patch.object(app,"engine_path",return_value=None):
            self.assertEqual(self.post("/benchmark").status_code,503)
            self.assertFalse(self.post("/performance?model=photo&scale=2&size=64").json["completed"])
        im=Image.new("RGB",(16,16),"white")
        self.assertEqual(metrics(im,im),{"psnr":"∞","ssim":1.0})
