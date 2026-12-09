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
