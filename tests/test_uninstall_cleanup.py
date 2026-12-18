import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from caption_workbench.uninstall_cleanup import cleanup


def touch(path, data="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


class UninstallCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.user_data = self.root / "user data"
        self.user_data.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def test_removes_only_app_managed_subfolders_from_custom_model_dir(self):
        models = self.root / "我的模型"
        for engine in ("faster-whisper", "whisper.cpp", "translation"):
            touch(models / engine / "model.bin")
        touch(models / "my-notes.txt")
        touch(self.user_data / "model-storage.json",
              json.dumps({"directory": str(models)}, ensure_ascii=False))
        cleanup(str(self.user_data))
        for engine in ("faster-whisper", "whisper.cpp", "translation"):
            self.assertFalse((models / engine).exists())
        self.assertTrue((models / "my-notes.txt").is_file())
        self.assertTrue(models.is_dir())

    def test_removes_custom_cache_folder_only(self):
        cache = self.root / "缓存" / "caption-workbench-cache"
        touch(cache / "abc" / "audio.wav")
        touch(cache.parent / "keep.txt")
        db = sqlite3.connect(self.user_data / "caption-jobs.db")
        try:
            db.execute("CREATE TABLE cache_settings (id INTEGER PRIMARY KEY, directory TEXT, days INTEGER)")
            db.execute("INSERT INTO cache_settings VALUES (1, ?, 0)", (str(cache),))
            db.commit()
        finally:
            db.close()
        cleanup(str(self.user_data))
        self.assertFalse(cache.exists())
        self.assertTrue((cache.parent / "keep.txt").is_file())

    def test_default_cache_and_bad_config_are_left_alone(self):
        default_cache = self.user_data / "caption-jobs.db.artifacts"
        touch(default_cache / "abc" / "audio.wav")
        db = sqlite3.connect(self.user_data / "caption-jobs.db")
        try:
            db.execute("CREATE TABLE cache_settings (id INTEGER PRIMARY KEY, directory TEXT, days INTEGER)")
            db.execute("INSERT INTO cache_settings VALUES (1, ?, 0)", (str(default_cache),))
            db.commit()
        finally:
            db.close()
        touch(self.user_data / "model-storage.json", "{not json")
        cleanup(str(self.user_data))
        self.assertTrue((default_cache / "abc" / "audio.wav").is_file())

    def test_rejects_relative_and_root_paths(self):
        models = self.root / "faster-whisper"
        touch(models / "model.bin")
        touch(self.user_data / "model-storage.json", json.dumps({"directory": "relative/models"}))
        cleanup(str(self.user_data))
        self.assertTrue((models / "model.bin").is_file())
        touch(self.user_data / "model-storage.json", json.dumps({"directory": str(self.root.parent)}))
        cleanup(str(self.user_data))
        self.assertTrue(models.is_dir())

    def test_missing_or_invalid_user_data_does_not_raise(self):
        cleanup(str(self.root / "missing"))
        cleanup("")
        cleanup("relative/path")


if __name__ == "__main__":
    unittest.main()
