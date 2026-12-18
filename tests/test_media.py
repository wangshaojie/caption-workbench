from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from caption_workbench.media import (
    MediaError, _cpp_results, _run, burn, extract, mux_subtitles, probe, transcribe,
)


FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


@unittest.skipUnless(FFMPEG and FFPROBE, "needs ffmpeg and ffprobe")
class FFmpegIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.directory = Path(cls.temp.name)
        cls.source = cls.directory / "片段's [x],.mp4"
        cls.subtitle = cls.directory / "字母's [x],.srt"
        cls.subtitle.write_text("1\n00:00:00,100 --> 00:00:00,900\nHello\n", encoding="utf-8")
        command = [FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                   "color=c=black:s=160x90:r=15:d=1", "-f", "lavfi", "-i", "sine=1000:d=1",
                   "-shortest", "-c:v", "mpeg4", "-c:a", "aac", str(cls.source)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise unittest.SkipTest(f"Missing encoders for test source: {result.stderr}")

    def test_probe_and_extract_segment(self):
        meta = probe(self.source)
        self.assertTrue(meta["has_audio"] and meta["has_video"])
        self.assertEqual(meta["duration_ms"], 1000)
        out = self.directory / "partial audio.wav"
        self.assertEqual(extract(self.source, out, 125, 625), out)
        with wave.open(str(out), "rb") as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()), (16000, 1, 2))
            self.assertEqual(wav.getnframes(), 8000)

    def test_extract_prevents_overwrite_and_cancel(self):
        out = self.directory / "do-not-touch.wav"
        out.write_bytes(b"prior content")
        with self.assertRaises(FileExistsError):
            extract(self.source, out)
        self.assertEqual(out.read_bytes(), b"prior content")
        cancelled = self.directory / "cancelled.wav"
        with self.assertRaisesRegex(MediaError, "取消"):
            extract(self.source, cancelled, cancel=lambda: True)
        self.assertFalse(cancelled.exists())

    def test_burn_produces_visible_captions(self):
        filters = subprocess.run([FFMPEG, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=20)
        encoders = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20)
        if " subtitles " not in filters.stdout or " libx264 " not in encoders.stdout:
            self.skipTest("requires libass and libx264")
        out = self.directory / "输出's [x],.mp4"
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as progress:
            burn(self.source, self.subtitle, out, preset="ultrafast", progress_stream=progress)
            progress.seek(0)
            updates = progress.read()
        self.assertRegex(updates, r"out_time_(?:us|ms)=[1-9]\d*")
        self.assertIn("progress=end", updates)
        result = probe(out)
        self.assertTrue(result["has_audio"] and result["has_video"])
        decode = subprocess.run([FFMPEG, "-v", "error", "-ss", "0.4", "-i", str(out), "-frames:v",
                                 "1", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"],
                                capture_output=True, timeout=30, check=True)
        self.assertGreater(max(decode.stdout), 80, "Burned output should contain light glyphs")

    def test_mux_adds_selectable_subtitle_stream(self):
        out = self.directory / "soft.mp4"
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as progress:
            mux_subtitles(self.source, self.subtitle, out, progress_stream=progress)
            progress.seek(0)
            updates = progress.read()
        self.assertRegex(updates, r"out_time_(?:us|ms)=[1-9]\d*")
        self.assertIn("progress=end", updates)
        self.assertTrue(any(s["codec_type"] == "subtitle" and s["codec_name"] == "mov_text"
                            for s in probe(out)["streams"]))


class MediaProcess(unittest.TestCase):
    def test_cancel_stops_running_process(self):
        start = time.monotonic()
        with self.assertRaisesRegex(MediaError, "取消"):
            _run([sys.executable, "-c", "import time; time.sleep(10)"],
                 cancel=lambda: time.monotonic() - start > .1)
        self.assertLess(time.monotonic() - start, 5.)

    def test_run_streams_stderr_lines_while_process_is_running(self):
        lines = []
        _run([sys.executable, "-c",
              "import sys; print('first', file=sys.stderr, flush=True); print('second', file=sys.stderr, flush=True)"],
             on_stderr_line=lines.append)
        self.assertEqual([line.strip() for line in lines], ["first", "second"])


class ASRAdapter(unittest.TestCase):
    def test_zero_duration_character_and_punctuation_share_a_real_word_time(self):
        part = SimpleNamespace(start=.1, end=.8, text="欢迎。", words=[
            SimpleNamespace(start=.1, end=.1, word="欢"),
            SimpleNamespace(start=.1, end=.8, word="迎"),
            SimpleNamespace(start=.8, end=.8, word="。"),
        ])
        model = SimpleNamespace(transcribe=lambda *a, **k: ([part], SimpleNamespace(duration=1,language="zh")))
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {
            "faster_whisper": SimpleNamespace(WhisperModel=lambda *a,**k:model),
        }), patch("caption_workbench.media._asr_samples"):
            audio = Path(tmp) / "audio.wav"
            audio.touch()
            result = transcribe(audio, offset_ms=2000)
        self.assertEqual(result["words"], [{"text":"欢迎。","start_ms":2100,"end_ms":2800}])

    def test_faster_whisper_word_timestamps_and_media_offset(self):
        args = {}
        part = SimpleNamespace(start=.15, end=1.25, text=" 水流", words=[
            SimpleNamespace(start=.15, end=.75, word=" 水"),
            SimpleNamespace(start=.75, end=1.25, word="流"),
            SimpleNamespace(start=None, end=None, word="。"),
        ])

        def fake_model(model, **kwargs):
            args["model"] = model
            args.update(kwargs)

            def recognize(audio, **options):
                args.update(options)
                return iter([part]), SimpleNamespace(duration=1.3, language="zh")

            return SimpleNamespace(transcribe=recognize)

        events = []
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {
            "faster_whisper": SimpleNamespace(WhisperModel=fake_model),
        }), patch("caption_workbench.media._asr_samples") as decode:
            audio = Path(directory) / "test.wav"
            audio.touch()
            result = transcribe(audio, language="zh", offset_ms=2000, progress=events.append)
        decode.assert_called_once()
        self.assertIn(Path(args["model"]).name, {"tiny", "faster-whisper-tiny"})
        self.assertEqual(args["compute_type"], "int8")
        self.assertTrue(args["word_timestamps"] and args["local_files_only"] and args["vad_filter"])
        self.assertEqual(result["language"], "zh")
        self.assertEqual([(w["start_ms"], w["end_ms"]) for w in result["words"]], [(2150, 2750), (2750, 3250)])
        self.assertEqual(result["cues"][0].source, "水流")
        self.assertEqual(events[-1], 1.)

    def test_whisper_cpp_streams_progress_from_stderr(self):
        events = []
        command = {}

        def fake_run(args, *, cancel=None, on_stderr_line=None, **options):
            command["args"] = args
            on_stderr_line("whisper_print_progress_callback: progress =  10%\n")
            on_stderr_line("whisper_print_progress_callback: progress =  55%\n")
            on_stderr_line("whisper_print_progress_callback: progress =  55%\n")
            on_stderr_line("whisper_print_progress_callback: progress =  90%\n")
            Path(args[args.index("-of") + 1] + ".json").write_text(
                '{"result":{"language":"zh"},"transcription":[]}', encoding="utf-8")
            return ""

        with tempfile.TemporaryDirectory() as directory, patch("caption_workbench.media._run", side_effect=fake_run), \
                patch("caption_workbench.media._executable", return_value="whisper-cli"):
            audio = Path(directory) / "audio.wav"
            audio.touch()
            model = Path(directory) / "ggml-tiny.bin"
            model.touch()
            transcribe(audio, str(model), engine="whisper.cpp", progress=events.append)
        self.assertIn("-pp", command["args"])
        self.assertEqual(events, [.1, .55, .9, 1.])

    def test_cpp_results_skip_special_and_missing_times(self):
        payload = {"result": {"language": "en"}, "transcription": [
            {"text":" Hello world", "offsets":{"from":100,"to":1200}, "tokens":[
                {"text":"[_BEG_]", "offsets":{"from":0,"to":10}},
                {"text":" Hello", "offsets":{"from":100,"to":300}}, {"text":"."},
                {"text":" world", "offsets":{"from":400,"to":1200}}]},
        ]}
        result = _cpp_results(payload, 200)
        self.assertEqual(result["language"], "en")
        self.assertEqual(result["cues"][0].end_ms, 1400)
        self.assertEqual(result["words"], [
            {"text":" Hello","start_ms":300,"end_ms":500},
            {"text":" world","start_ms":600,"end_ms":1400},
        ])

    @unittest.skipUnless(os.getenv("CAPTION_TEST_WHISPER_MODEL") and FFMPEG, "set a downloaded local model to run live ASR")
    def test_live_faster_whisper(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "sample.wav"
            command = [FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                       "flite=text=welcome to the subtitle workbench", "-af", "apad=pad_dur=1",
                       "-ac", "1", "-ar", "16000", str(audio)]
            subprocess.run(command, check=True, capture_output=True, timeout=30)
            result = transcribe(audio, os.environ["CAPTION_TEST_WHISPER_MODEL"],
                                language="en", vad=False, local_files_only=True)
        self.assertTrue(result["cues"])
        self.assertTrue(result["words"])
