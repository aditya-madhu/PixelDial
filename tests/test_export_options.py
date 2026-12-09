from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import app


class ExportOptionTests(unittest.TestCase):
    def test_target_sizes(self):
        buf = BytesIO()
        Image.new("RGBA", (31, 17), (6, 7, 8, 90)).save(buf, "PNG")
        client = app.app.test_client()
        for axis, length, expected in [("width", 45, (45, 25)), ("height", 11, (20, 11)),
                                       ("longest", 7, (7, 4)), ("width", 125, None)]:
            r = client.post(f"/process?mode=bicubic&axis={axis}&target={length}",
                            headers={"X-PixelDial": app.token}, data=buf.getvalue())
            if expected is None:
                self.assertEqual(r.status_code, 400)
            else:
                im = Image.open(BytesIO(r.data))
                self.assertEqual(im.size, expected)
                self.assertEqual(im.getchannel("A").getextrema(), (90, 90))

    def test_large_intermediate_uses_tiles_for_valid_target(self):
        source = Image.new("RGB", (2000, 1600))
        raw = BytesIO()
        source.save(raw, "PNG")
        with patch.object(app, "export_ai", return_value=Image.new("RGB", (4500, 3600))) as infer:
            result = app.app.test_client().post("/process?mode=ai&axis=width&target=4500",
                                                data=raw.getvalue(), headers={"X-PixelDial": app.token})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(infer.call_args.kwargs["tiled_size"], (4500, 3600))
        self.assertEqual(Image.open(BytesIO(result.data)).size, (4500, 3600))

    def test_fractional_tile_boundaries(self):
        import numpy as np
        source = Image.fromarray(np.random.default_rng(12).integers(0, 256, (79, 103, 3), dtype=np.uint8))
        def enlarge(im, *args):
            return im.resize((im.width*4, im.height*4), Image.Resampling.NEAREST), {}
        expected = enlarge(source)[0].resize((280, 215), Image.Resampling.LANCZOS)
        with patch.object(app, "upscale", side_effect=enlarge):
            actual = app.export_ai(source, "", 4, app.ExportJob(), block=31, overlap=8, tiled_size=expected.size)
        error = np.abs(np.asarray(expected, dtype=int)-np.asarray(actual, dtype=int))
        self.assertLessEqual(error.max(), 2)
        self.assertLess(error.mean(), 0.01)

    def test_memory_retry_and_cancel(self):
        event = app.ExportJob()
        image = Image.new("RGB", (32, 32))
        with app.app.test_request_context("/process?low_memory=1"):
            with patch.object(app, "upscale_once", side_effect=[app.GpuMemoryError(), (image, {})]) as infer:
                app.upscale(image, "", event)
                self.assertEqual([c.args[-1] for c in infer.call_args_list], [64, 32])
                self.assertEqual(event.progress["retry_tile"], 32)
            def cancel(*args):
                event.set()
                raise app.GpuMemoryError()
            event = app.ExportJob()
            with patch.object(app, "upscale_once", side_effect=cancel) as infer:
                with self.assertRaises(app.Cancelled):
                    app.upscale(image, "", event)
                self.assertEqual(infer.call_count, 1)
            with patch.object(app, "upscale_once", side_effect=app.EngineError("driver")) as infer:
                with self.assertRaises(app.EngineError):
                    app.upscale(image, "", app.ExportJob())
                self.assertEqual(infer.call_count, 1)

    def test_benchmark_history_survives_reopening(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app, "preset_file", Path(temp)/"prefs.sqlite"):
            app.benchmark_history({"adapter":"GPU A", "seconds":2})
            app.benchmark_history({"adapter":"GPU B", "seconds":1})
            self.assertEqual([r["adapter"] for r in app.benchmark_history()], ["GPU B","GPU A"])
