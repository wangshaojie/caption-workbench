"""Exercise the Windows component installer with tiny local archives on any platform."""
import hashlib
from http.client import IncompleteRead
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from caption_workbench import components as c


def wheel(entries):
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return data.getvalue()


def response(data, scheme="https"):
    stream = BytesIO(data)
    stream.url = scheme + "://example.org/wheel"
    return stream


class Components(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.offline = self.home / "offline"
        self.offline.mkdir()
        self.groups = {}
        self.data = {}
        for group in c.GROUPS:
            files = {group + "/core.py": b"sample", "skip.pth": b"skip"}
            if group == "media":
                files = {name: b"sample" for name in c.MEDIA_FILES}
                files["ffmpeg/binaries/bin/ffplay.exe"] = b"not selected"
            data = self.data[group] = wheel(files)
            name = group + ".whl"
            self.groups[group] = [dict(path="test", file=name, size=len(data),
                                       sha256=hashlib.sha256(data).hexdigest())]
            (self.offline / name).write_bytes(data)
        self.start(patch.dict(os.environ, CAPTION_MANAGED_RUNTIME="1", CAPTION_COMPONENT_CANCEL=""))
        self.start(patch.object(c, "supported", return_value=True))
        self.start(patch.object(c, "GROUPS", self.groups))
        self.probe = self.start(patch.object(c, "probe"))
        self.network = self.start(patch.object(c, "urlopen", side_effect=AssertionError("unexpected download")))
        self.report = Mock()

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def install(self, group="media", offline=True):
        c.install(self.home, group, "auto", offline, self.report)

    def test_managed_startup_and_status_do_not_download_or_trust_system_tools(self):
        with patch.object(c.shutil, "which", return_value="system-ffmpeg"):
            first = c.status(self.home)
            self.assertIsNone(first["ffmpeg"])
            self.assertTrue(all(item["source"] == "missing" for item in first["groups"].values()))
            self.assertEqual(first["groups"]["asr"]["size"], len(self.data["asr"]) + len(self.data["inference"]))
            self.assertEqual(list(self.home.iterdir()), [self.offline])
            os.environ["CAPTION_MANAGED_RUNTIME"] = "0"
            self.assertEqual(c.source_for(self.home, "media"), "local")

    def test_manual_media_only_installs_selected_files_and_activates_both_tools(self):
        self.install()
        dest = c.folder(self.home, "media")
        self.assertEqual({p.name for p in dest.iterdir()}, set(c.MEDIA_FILES.values()) | {".ready.json"})
        self.assertTrue((self.offline / "media.whl").exists())
        c.activate(self.home)
        for name in ("ffprobe", "ffmpeg"):
            self.assertEqual(os.environ["CAPTION_" + name.upper()], str(dest / (name + ".exe")))
        self.assertEqual(c.status(self.home)["groups"]["media"], dict(source="installed", size=0))

    def test_inference_can_be_installed_independently_and_reused_by_asr(self):
        self.install("inference")
        self.assertEqual(c.needed(self.home, "asr"), ["asr"])
        (self.offline / "inference.whl").unlink()
        self.install("asr")
        self.install("asr", offline=False)
        self.assertEqual([x.args[1] for x in self.probe.call_args_list], ["inference", "asr"])
        self.assertEqual(c.needed(self.home, "asr"), [])
        self.assertFalse((c.folder(self.home, "asr") / "skip.pth").exists())

    def test_upgrade_reuses_only_current_complete_components_and_keeps_originals(self):
        self.install()
        self.install("asr")
        previous = self.home.resolve()
        home = previous / "新安装目录" / "components"
        home.mkdir(parents=True)
        (c.folder(previous, "media") / "extra.exe").write_bytes(b"extra")
        self.assertEqual(c.reuse_components(home, previous), "")
        for group in self.groups:
            self.assertTrue(c.installed(previous, group, verify=True))
            self.assertTrue(c.installed(home, group, verify=True))
        self.assertEqual(c.needed(home, "asr"), [])
        self.assertEqual(c.status(home)["ffmpeg"], str(c.folder(home, "media") / "ffmpeg.exe"))
        self.assertFalse((c.folder(home, "media") / "extra.exe").exists())
        self.assertFalse((home / "offline").exists())
        with patch.object(c.shutil, "copyfile", side_effect=AssertionError("unexpected overwrite")):
            self.assertEqual(c.reuse_components(home, previous), "")
        self.network.assert_not_called()

    def test_upgrade_does_not_publish_damaged_or_partially_copied_components(self):
        self.install()
        previous = self.home.resolve()
        home = previous / "components"
        home.mkdir()
        with patch.object(c.shutil, "copyfile", side_effect=PermissionError):
            self.assertIn("原文件已保留", c.reuse_components(home, previous))
        self.assertTrue(c.installed(previous, "media", verify=True))
        self.assertEqual(list(home.iterdir()), [])
        (c.folder(previous, "media") / "ffmpeg.exe").write_bytes(b"bad")
        self.assertIn("原文件已保留", c.reuse_components(home, previous))
        self.assertEqual(list(home.iterdir()), [])
        self.assertEqual(c.needed(home, "media"), ["media"])

    def test_missing_or_bad_manual_files_never_fall_back_to_network(self):
        local = self.offline / "media.whl"
        local.unlink()
        with self.assertRaisesRegex(ValueError, "缺少 media.whl"):
            self.install()
        for data in (b"invalid", bytes(len(self.data["media"])), self.data["media"] + b"x"):
            local.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "media.whl"):
                self.install()
        self.assertFalse(c.installed(self.home, "media"))
        self.probe.assert_not_called()

    def test_auto_mirrors_handle_truncated_and_wrong_hash_before_verified_success(self):
        data = self.data["media"]
        self.network.side_effect = [IncompleteRead(b"bad"), response(bytes(len(data))), response(data)]
        self.install(offline=False)
        urls = [call.args[0] for call in self.network.call_args_list]
        self.assertEqual(urls, [host + "test/media.whl" for host in c.SOURCES.values()])
        self.report.assert_called_with(len(data), len(data))
        self.assertFalse((self.home / "downloads/media.whl").exists())
        self.assertTrue(c.installed(self.home, "media", verify=True))

    def test_explicit_source_rejects_insecure_redirect(self):
        self.network.side_effect = [response(self.data["media"], "http")]
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            c.install(self.home, "media", "official", False, self.report)
        self.assertEqual(self.network.call_count, 1)
        self.assertFalse(c.installed(self.home, "media"))

    def test_cancellation_and_retry_use_verified_download_cache(self):
        self.network.side_effect = [response(self.data["media"])]
        marker = self.home / "stop"
        os.environ["CAPTION_COMPONENT_CANCEL"] = str(marker)
        self.probe.side_effect = lambda *args: marker.touch()
        with self.assertRaises(InterruptedError):
            self.install(offline=False)
        self.assertFalse(c.installed(self.home, "media"))
        self.assertFalse(list(self.home.glob(".install-*")))
        self.assertTrue((self.home / "downloads/media.whl").exists())
        marker.unlink()
        self.probe.side_effect = None
        self.install(offline=False)
        self.assertEqual(self.network.call_count, 1)
        self.assertTrue(c.installed(self.home, "media"))

    def test_invalid_archive_paths_rejected(self):
        for name in ("../outside", "lib/../../outside", "C:/outside", "/outside", "lib\\..\\outside"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "非法路径"):
                c.extract(BytesIO(wheel({name: b"bad"})), self.home / "safe", "asr")
        self.assertFalse((self.home / "outside").exists())

    def test_damage_is_detected_and_repaired_after_probe_with_original_preserved(self):
        self.install()
        dest = c.folder(self.home, "media")
        broken = dest / "ffmpeg.exe"
        broken.write_bytes(b"truncated")
        self.assertEqual(c.needed(self.home, "media"), ["media"])
        self.probe.side_effect = ValueError("probe failed")
        with self.assertRaisesRegex(ValueError, "probe failed"):
            self.install()
        self.assertEqual(broken.read_bytes(), b"truncated")
        self.probe.side_effect = None
        self.install()
        self.assertEqual(broken.read_bytes(), b"sample")
        backup, = self.home.glob("media-*-backup-*")
        self.assertEqual((backup / "ffmpeg.exe").read_bytes(), b"truncated")

    def test_cancellation_of_replacement_restores_previous_directory(self):
        target = self.home / "old"
        target.mkdir()
        (target / "file").touch()
        with patch.object(c, "check_cancel", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                c.publish(self.home / "new", target)
        self.assertTrue((target / "file").is_file())

    def test_invalid_markers_are_not_accepted(self):
        self.install()
        dest = c.folder(self.home, "media")
        for content in ("bad json", "[]", "{}", json.dumps({"../offline/media.whl": len(self.data["media"])})):
            (dest / ".ready.json").write_text(content, encoding="utf-8")
            self.assertFalse(c.installed(self.home, "media", verify=True))
