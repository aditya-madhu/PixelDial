from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import app


class LaunchImageTest(unittest.TestCase):
    def test_launch_import_and_export(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "Studio result.png"
            Image.new("RGB", (50, 70), "teal").save(source)
            original = source.read_bytes()
            client = app.app.test_client()
            headers = {"X-PixelDial": app.token}
            self.assertEqual(client.get("/launch-image", headers=headers).status_code, 404)
            with patch.object(app, "launch_image", source):
                self.assertIn(b"Studio result.png", client.get("/").data)
                self.assertEqual(client.get("/launch-image").status_code, 403)
                with client.get("/launch-image", headers=headers) as imported:
                    self.assertEqual(imported.data, original)
                    self.assertTrue(imported.cache_control.no_store)
                    result = client.post("/process?mode=bicubic&scale=2&format=png",
                                         headers=headers, data=imported.data)
                self.assertEqual(Image.open(BytesIO(result.data)).size, (100, 140))
                self.assertEqual(source.read_bytes(), original)
