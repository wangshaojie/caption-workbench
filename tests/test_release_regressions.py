from contextlib import closing, redirect_stdout, redirect_stderr
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from caption_workbench import cache, cli, media, project
from caption_workbench.jobs import JobStore
from caption_workbench.subtitles import Cue
from caption_workbench.translation import MyMemory
from caption_workbench.workflows import apply_transcription


class ReleaseRegression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "project.db"

    def run_cli(self, *args, status=0):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(cli.main(list(map(str, args))), status, err.getvalue())
            return err.getvalue() if status else json.loads(out.getvalue())

    def test_same_name_different_video_and_explicit_relink(self):
        a = self.root / "A" / "lecture.mp4"
        b = self.root / "B" / "lecture.mp4"
        for video in (a, b):
            video.parent.mkdir()
            video.write_bytes(b"test")
        project.create(self.db, [Cue(0, 800, "test")], [], "start", media=str(a), audio_track=1)
        self.assertTrue(self.run_cli("show", self.db, "--media", a)["media_matches"])
        self.assertFalse(self.run_cli("show", self.db, "--media", b)["media_matches"])
        self.assertIn("不一致", self.run_cli("burn", self.db, b, self.root / "out.mp4", status=1))
        self.assertTrue(self.run_cli("media-link", self.db, b, "--bind", "--audio-track", 1)["matches"])
        b.write_bytes(b"replaced")
        self.assertFalse(self.run_cli("show", self.db, "--media", b)["media_matches"])
        self.assertEqual(self.run_cli("show", self.db)["audio_track"], 1)

    def test_partial_recognition_cannot_commit_after_relink(self):
        a, b = self.root / "old.mp4", self.root / "new.mp4"
        a.write_bytes(b"a")
        b.write_bytes(b"b")
        project.create(self.db, [Cue(0, 500, "old")], [], "start", media=str(a))
        self.run_cli("media-link", self.db, b, "--bind")
        with closing(project.connect(self.db)) as db:
            with self.assertRaisesRegex(ValueError, "已更换"), db:
                apply_transcription(db, [Cue(0, 500, "changed")], 0, 500, "partial", media_path=a)
            self.assertEqual(project.read(db)[1][0].source, "old")

    @unittest.skipUnless(find_spec("numpy"), "requires local recognition dependencies")
    def test_long_pcm_conversion_and_cancellation_between_blocks(self):
        import wave
        path = self.root / "long.wav"
        with wave.open(str(path), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(b"\x00\x80\x00\x40" * 150001)
        samples = media._asr_samples(path, None)
        self.assertEqual(len(samples), 300002)
        self.assertEqual(samples[-2:].tolist(), [-1.0, 0.5])
        self.assertEqual(str(samples.dtype), "float32")
        check = iter([False, False, True])
        with self.assertRaisesRegex(media.MediaError, "取消"):
            media._asr_samples(path, lambda: next(check))

    def test_checkpoint_storage_and_history(self):
        project.create(self.db, [Cue(i*500, (i+1)*500, str(i)) for i in range(40)], [], "start")
        args = ["language", self.db, "translate", "--source", "en", "--provider", "online", "--lang", "zh", "--resume"]
        with patch.object(MyMemory, "translate", side_effect=lambda s: "译文"+s) as translate:
            self.assertEqual(self.run_cli(*args)["updated"], 40)
            self.assertEqual(len(self.run_cli("history", self.db)), 2)
            self.run_cli("restore", self.db, 1)
            self.assertEqual(self.run_cli(*args)["updated"], 40)
            self.assertEqual(translate.call_count, 40)

    def test_cache_deletes_only_completed_known_files_including_previous_directory(self):
        store = JobStore(self.root / "jobs.db")
        self.assertEqual(cache.settings(store)[1], 0)
        cache.configure(store, self.root, days=7)
        folder = cache.settings(store)[0]
        saved = []
        for status in ("succeeded","failed","cancelled","running","queued","succeeded"):
            job = store.create("media", {"cache_root":str(folder)}, ["probe"])
            dest = folder/job
            dest.mkdir()
            (dest/"audio.wav").write_bytes(b"audio")
            (dest/"transcript.json").write_bytes(b"{}")
            (dest/"keep.db").write_bytes(b"project")
            with store._transaction() as db:
                db.execute("UPDATE caption_jobs SET status=?, updated_at=? WHERE id=?",
                           (status, time.time() if len(saved)==5 else 0, job))
            saved.append(dest)
        cache.configure(store, reset=True)
        self.assertEqual(cache.inspect_cache(store)["removable"], 14)
        self.assertEqual(cache.inspect_cache(store, expired=True)["freed"], 7)
        self.assertFalse((saved[0]/"audio.wav").exists())
        self.assertTrue((saved[-1]/"audio.wav").exists())
        self.assertEqual(cache.inspect_cache(store, clean=True)["freed"], 7)
        self.assertTrue(all((d/"keep.db").is_file() for d in saved))
        self.assertTrue(all((d/"audio.wav").is_file() for d in saved[1:-1]))
        self.assertEqual(cache.inspect_cache(store)["used"], 28)
        self.assertEqual(len(store.list(limit=3,offset=4)), 2)
        self.assertEqual(store.list(limit=2,offset=2), store.list()[2:4])

    def test_hardlink_fallback_is_exclusive(self):
        out = self.root / "art.wav"
        with patch.object(os,"link",side_effect=OSError("not supported")):
            with media._output(out,{".wav"}) as tmp:
                tmp.write_bytes(b"exact")
            self.assertEqual(out.read_bytes(), b"exact")
            second = self.root / "concurrent.wav"
            with self.assertRaises(FileExistsError):
                with media._output(second,{".wav"}) as tmp:
                    tmp.write_bytes(b"new")
                    second.write_bytes(b"first")
            self.assertEqual(second.read_bytes(), b"first")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"requires FFmpeg")
    def test_audio_track_and_cancellation(self):
        src = self.root / "audio.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=s=160x120:d=1",
                        "-f","lavfi","-i","anullsrc=d=1","-f","lavfi","-i","sine=duration=1",
                        "-map","0:v","-map","1:a","-map","2:a","-c:v","mpeg4","-c:a","aac",
                        "-disposition:a:0","default",str(src)], check=True, timeout=30)
        project.create(self.db, [Cue(0,500,"test")], [], "start", media=str(src), audio_track=1)
        marker = self.root/"stop"
        marker.touch()
        out = self.root/"cancelled.mp4"
        with patch.dict(os.environ, CAPTION_EXPORT_CANCEL=str(marker)):
            self.assertIn("取消",self.run_cli("burn",self.db,src,out,"--soft",status=1))
            self.assertFalse(out.exists())
        self.assertIn("找不到所选音轨", self.run_cli("burn", self.db, src, out, "--soft",
                     "--all-audio", "--audio-track", "2", status=1))
        for kind, mode in (("mp4", ["--soft"]), ("mkv", ["--soft"]), ("mp4", [])):
            for keep in (False,True):
                out = self.root / f"result{int(keep)}-{len(mode)}.{kind}"
                self.run_cli("burn", self.db, src, out, *mode, *(["--all-audio"] if keep else []))
                tracks = [s for s in media.probe(out)["streams"] if s["codec_type"]=="audio"]
                self.assertEqual([s["disposition"]["default"] for s in tracks], [0,1] if keep else [1])
                pcm = subprocess.check_output(["ffmpeg","-v","error","-i",str(out),"-map",f"0:a:{int(keep)}",
                                               "-f","s16le","pipe:1"], timeout=15)
                self.assertTrue(any(pcm))
