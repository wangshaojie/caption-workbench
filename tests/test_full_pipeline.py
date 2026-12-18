from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
from unittest import TestCase, mock, skipUnless

from caption_workbench import media, project
from caption_workbench.jobs import JobStore
from caption_workbench.subtitles import Cue
from caption_workbench.workflows import MEDIA_STEPS, apply_transcription, media_handlers, media_payload


class ChineseRecognitionTests(TestCase):
    def test_partial_word_timing_never_overwrites_the_full_sentence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = root / "audio.wav"
            audio.touch()
            ctx = SimpleNamespace(job_id="partial", results={"extract":{"audio":str(audio)}},
                                  payload=dict(model="test", language="zh", engine="faster-whisper", device="cpu"),
                                  cancelled=lambda:False, check_cancelled=lambda:None, report=lambda _:None)
            result = dict(cues=[Cue(0,800,"欢迎。")], words=[dict(text="迎",start_ms=200,end_ms=800)],language="zh")
            with mock.patch.object(media,"transcribe",return_value=result):
                artifact = media_handlers(root)["transcribe"](ctx)["transcript"]
            self.assertEqual(json.loads(Path(artifact).read_text(encoding="utf-8"))["cues"][0]["source"],"欢迎。")

    def test_simplify_after_word_segmentation_or_native_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = root / "audio.wav"
            audio.touch()
            ctx = SimpleNamespace(job_id="zh", results={"extract":{"audio":str(audio)}},
                                  cancelled=lambda:False, check_cancelled=lambda:None, report=lambda _:None)
            for engine, selected, detected, has_words, expected in [
                ("faster-whisper", None, "zh", True, "这里是台湾"),
                ("whisper.cpp", "zh", None, False, "这里是台湾"),
                ("whisper.cpp", None, "zh-Hant", False, "这里是台湾"),
                ("faster-whisper", None, "ja", True, "這裡是臺灣"),
            ]:
                with self.subTest(engine=engine, selected=selected, detected=detected):
                    ctx.payload = dict(model="test", language=selected, engine=engine, device="cpu")
                    words = [dict(start_ms=100,end_ms=600,text="這裡是"),dict(start_ms=600,end_ms=1200,text="臺灣")]
                    native = dict(cues=[Cue(100,1200,"這裡是臺灣")], words=words if has_words else [], language=detected)
                    with mock.patch.object(media, "transcribe", return_value=native):
                        result = media_handlers(root)["transcribe"](ctx)
                    data = json.loads(Path(result["transcript"]).read_text(encoding="utf-8"))
                    self.assertEqual(data["raw_cues"][0]["source"], "這裡是臺灣")
                    cue, = data["cues"]
                    self.assertEqual((cue["source"],cue["start_ms"],cue["end_ms"]), (expected,100,1200))


class RangeTests(TestCase):
    def test_range_preserves_edit_lock_target_and_unaffected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "local.db"
            unlocked = Cue(900, 1800, "old")
            protected = Cue(2000, 3000, "fixed", locked=True)
            translated = Cue(3200, 3800, "translated", translations={"en":"saved"})
            edited = Cue(4000, 4800, "before edit")
            outside = Cue(6000, 7000, "outside")
            project.create(path, [unlocked, protected, translated, edited, outside], [], "initial")
            with closing(project.connect(path)) as db, db:
                project.edit(db, edited.id, text="after edit", lang=None, start=None, end=None, lock=None)
            with closing(project.connect(path)) as db, db:
                new = [Cue(900, 1800, "new"), Cue(2100, 2900, "do not replace"),
                       Cue(3200, 3700, "do not replace"), Cue(4100, 4600, "do not replace")]
                v = apply_transcription(db, new, 800, 5000, "media:test")
            with closing(project.connect(path)) as db, db:
                self.assertEqual(apply_transcription(db, [], 800, 5000, "media:test"), v)
                _, cues, _ = project.read(db)
            self.assertEqual([c.source for c in cues], ["new","fixed","translated","after edit","outside"])
            self.assertEqual(cues[2].translations["en"],"saved")


@skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg not installed")
class MediaJobTests(TestCase):
    def test_full_workflow_with_stub_recognition_and_real_media(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            movie = root / "测试.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=160x90:r=10",
                            "-f", "lavfi", "-i", "sine=frequency=523", "-t", "2", "-c:v", "mpeg4",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", str(movie)], check=True, timeout=20)
            script = root / "script.txt"
            script.write_text("汾河。\n没有匹配。\n太原。", encoding="utf-8")
            loc = root / "caption.db"
            jobs = JobStore(root / "jobs.db")
            cfg = dict(model="small", language="zh", device="cpu", engine="faster-whisper")
            task = jobs.create("media", media_payload(loc, movie, script, None, None, **cfg), MEDIA_STEPS)
            def fake(audio, **opts):
                self.assertTrue(Path(audio).is_file())
                opts["progress"](.5)
                return {"cues":[Cue(100,400,"识别"),Cue(600,1500,"太原")], "language":"zh",
                        "words":[dict(text="汾河",start_ms=100,end_ms=400),dict(text="太原",start_ms=600,end_ms=1500)]}
            with mock.patch.object(media, "transcribe", fake):
                result = jobs.run(task, media_handlers(root / "artifacts"))
            self.assertEqual(result["status"], "succeeded", result)
            self.assertEqual(result["result"]["pending"], 1)
            with closing(project.connect(loc)) as db:
                self.assertEqual(project.media_source(db), str(movie))
                self.assertEqual(project.source_language(db), "zh")
                _, cues, pending = project.read(db)
            self.assertEqual([c.source for c in cues], ["汾河。","太原。"])
            self.assertEqual(pending[0]["line"], 2)
            self.assertTrue(Path(result["result"]["transcript"]).exists())
