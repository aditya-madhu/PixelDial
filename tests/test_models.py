from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import app
import model_library as models


class ModelLibraryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / "engine" / "realesrgan-ncnn-vulkan.exe"
        self.exe.parent.mkdir()
        self.exe.touch()
        self.directory = self.exe.parent / "models"
        for key, value in (("ROOT", self.root), ("default_file", self.root / "prefs" / "default")):
            mock = patch.object(app, key, value)
            mock.start()
            self.addCleanup(mock.stop)
        self.c = app.app.test_client()
        self.auth = {"X-PixelDial": app.token}

    def post(self, url):
        return self.c.post(url, headers=self.auth)

    def test_partial_model_and_missing_engine(self):
        spec = models.CATALOG["general"]
        self.directory.mkdir()
        (self.directory / (spec.stem + ".param")).touch()
        self.assertFalse(models.installed(self.directory, spec))
        self.assertEqual(self.post("/models/general/default").status_code, 409)
        self.exe.unlink()
        self.assertEqual(self.post("/models/general/download").status_code, 409)

    def test_integrity_failure_allows_retry(self):
        for failure in (BytesIO(b"short"), BytesIO(b"x"*5019), OSError("offline")):
            with patch.object(models, "urlopen", side_effect=[failure]):
                self.assertIn(self.post("/models/general/download").status_code, (400, 503))
            self.assertEqual(list(self.directory.iterdir()), [])
        self.assertFalse(app.slot.locked())

    def test_auth_catalog_and_contention(self):
        self.assertEqual(self.c.post("/models/general/download").status_code, 403)
        self.assertEqual(self.post("/models/unlisted/download").status_code, 404)
        with app.slot:
            self.assertEqual(self.post("/models/general/download").status_code, 409)

    def test_persisted_default_falls_back_after_model_removed(self):
        self.directory.mkdir()
        model = models.CATALOG["general"]
        for ext, size in zip(models.EXTENSIONS, model.sizes):
            with (self.directory / (model.stem + ext)).open("wb") as f:
                f.truncate(size)
        self.assertEqual(self.post("/models/general/default").json["default"], "general")
        self.assertEqual(app.default_file.read_text(), "general")
        (self.directory / (model.stem + ".bin")).unlink()
        self.assertIsNone(app.model_state()["default"])
        self.assertEqual(self.c.get("/").status_code, 200)
