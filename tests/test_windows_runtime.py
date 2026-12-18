"""Windows runtime checks using synthetic inputs only. No network or installed SDK required."""
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from desktop import windows_runtime as runtime


def header(machine=b"\x64\x86"):
    # Only the fields read by the architecture check.
    return b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0" + machine + bytes(18) + b"\x0b\x02"


class WindowsRedistTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Match runtime.DESKTOP even when Windows returns a short or redirected TEMP path.
        base = Path(tmp.name).resolve()
        self.target = base / "resources" / "x64"
        data = BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("release/CRT/msvcp140.dll", header())
            archive.writestr("release/OpenMP/vcomp140.dll", header())
            archive.writestr("debug/msvcp140d.dll", b"unused")
            archive.writestr("release/CRT/extra.dll", b"unused")
        self.archive = data.getvalue()
        self.manifest = dict(runtime.VC, prefix="release/", sha256=sha256(self.archive).hexdigest(),
                             files={name: sha256(header()).hexdigest() for name in ("msvcp140.dll", "vcomp140.dll")})
        for change in (patch.object(runtime, "VC", self.manifest),
                       patch.object(runtime, "VC_DIR", self.target),
                       patch.object(runtime, "DESKTOP", base),
                       patch.dict(os.environ, CAPTION_VC_REDIST="", SystemRoot=str(base / "Windows"))):
            change.start()
            self.addCleanup(change.stop)

    def test_two_local_copies_and_repeated_preparation_without_download(self):
        runtime.extract_vc(self.archive, self.target)
        self.assertEqual({p.name for p in self.target.iterdir()}, set(self.manifest["files"]))
        with patch.object(runtime.sys, "platform", "win32"), patch.object(runtime, "urlopen") as fetch:
            runtime.prepare_vc()
            fetch.assert_not_called()
        libs = runtime.redistributables()
        cli = self.target.parent / "whisper"
        cli.mkdir()
        runtime.complete_vc_layout(libs, self.target, cli)
        for name in libs:
            self.assertEqual((cli / name).read_bytes(), header())

    def test_reject_corrupt_archives_and_files_before_replacing_any_dll(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            runtime.extract_vc(self.archive + b"changed", self.target)
        self.target.mkdir(parents=True)
        previous = self.target / "msvcp140.dll"
        previous.write_bytes(b"previous")
        self.manifest["files"]["vcomp140.dll"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "vcomp140.dll"):
            runtime.extract_vc(self.archive, self.target)
        self.assertEqual(previous.read_bytes(), b"previous")

    def test_missing_tampered_and_wrong_architecture_do_not_fall_back_to_system(self):
        runtime.extract_vc(self.archive, self.target)
        file = self.target / "msvcp140.dll"
        file.unlink()
        with self.assertRaisesRegex(ValueError, "prepare:vc"):
            runtime.redistributables()
        file.write_bytes(header() + b"modified")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            runtime.redistributables()
        for machine in (b"\x4c\x01", b"\x64\xaa"):
            with self.subTest(machine=machine), self.assertRaisesRegex(ValueError, "x64"):
                runtime.check_vc_file(file.name, header(machine), None)

    def test_system_directory_cannot_supply_redistributables(self):
        os.environ["CAPTION_VC_REDIST"] = str(Path(os.environ["SystemRoot"]) / "System32")
        with self.assertRaisesRegex(ValueError, "可再分发目录"):
            runtime.redistributables()
