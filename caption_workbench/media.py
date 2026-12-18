"""FFmpeg media operations and local, optional ASR adapters."""

from __future__ import annotations

import contextlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
from typing import Callable, TextIO

from .subtitles import Cue

Cancel = Callable[[], bool]
Progress = Callable[[float], None]


class MediaError(ValueError):
    """A media operation failed, was cancelled, or needs an optional dependency."""


def _executable(name: str) -> str:
    override = os.environ.get(f"CAPTION_{name.upper().replace('-', '_')}")
    if not override and name in ("ffmpeg", "ffprobe") and os.environ.get("CAPTION_MANAGED_RUNTIME") == "1":
        raise MediaError("请在「设置 → 运行环境」安装 FFmpeg 与 FFprobe")
    binary = shutil.which(override or name)
    if not binary:
        raise MediaError(f"找不到 {name}，请安装后加入 PATH")
    return str(Path(binary).resolve())


def _path(path: str | Path) -> Path:
    p = Path(path).resolve()
    if not p.is_file():
        raise MediaError(f"文件不存在：{p.name}")
    return p


def _check_cancel(cancel: Cancel | None) -> None:
    if cancel is not None and cancel():
        raise MediaError("媒体任务已取消")


def _run(args: list[str], *, cwd: Path | None = None, cancel: Cancel | None = None,
         progress_stream: TextIO | None = None,
         on_stderr_line: Callable[[str], None] | None = None) -> str:
    _check_cancel(cancel)
    if progress_stream is not None:
        # Stream FFmpeg's machine-readable updates directly to the caller, while
        # keeping its diagnostics in our separate stderr pipe for MediaError.
        args = [args[0], "-nostats", "-progress", "pipe:1", *args[1:]]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # When a caller consumes stderr lines live, do not capture unused stdout in a
    # pipe (verbose tools could block once the pipe buffer fills).
    stdout_target = progress_stream if progress_stream is not None else (
        subprocess.DEVNULL if on_stderr_line is not None else subprocess.PIPE)
    with subprocess.Popen(
        args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=stdout_target,
        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
        creationflags=creationflags,
    ) as process:
        if on_stderr_line is not None:
            errors: list[str] = []
            def pump():
                for line in process.stderr:
                    errors.append(line)
                    try:
                        on_stderr_line(line)
                    except Exception:
                        pass
            reader = threading.Thread(target=pump, daemon=True)
            reader.start()
            try:
                while True:
                    _check_cancel(cancel)
                    try:
                        process.wait(timeout=0.25)
                        break
                    except subprocess.TimeoutExpired:
                        continue
            except BaseException:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                reader.join(timeout=1)
                raise
            reader.join()
            stdout, stderr = "", "".join(errors)
        else:
            try:
                while True:
                    _check_cancel(cancel)
                    try:
                        stdout, stderr = process.communicate(timeout=0.25)
                        break
                    except subprocess.TimeoutExpired:
                        continue
            except BaseException:
                process.terminate()
                try:
                    process.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                raise
        if process.returncode:
            command = Path(args[0]).name
            raise MediaError(f"{command} 退出码 {process.returncode}：{stderr.strip()[-1600:]}")
        return stdout or ""


def _duration_ms(value) -> int | None:
    try:
        duration = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    millis = duration * 1000
    return round(millis) if math.isfinite(millis) and millis >= 0 else None


def _seconds(value: int) -> str:
    return f"{value // 1000}.{value % 1000:03}"


def probe(path: str | Path, *, cancel: Cancel | None = None) -> dict:
    """Read local media properties without decoding the content."""
    p = _path(path)
    raw = _run([_executable("ffprobe"), "-hide_banner", "-v", "error",
                "-protocol_whitelist", "file,pipe", "-of", "json",
                "-show_format", "-show_streams", str(p)], cancel=cancel)
    try:
        d = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MediaError("ffprobe 未返回有效 JSON") from e
    streams = d.get("streams") or []
    real_streams = [s for s in streams if not s.get("disposition", {}).get("attached_pic")]
    duration_ms = _duration_ms((d.get("format") or {}).get("duration"))
    if duration_ms is None:
        duration_ms = max((_duration_ms(s.get("duration")) or 0 for s in real_streams), default=0) or None
    return {"duration_ms": duration_ms,
            "has_video": any(s.get("codec_type") == "video" for s in real_streams),
            "has_audio": any(s.get("codec_type") == "audio" for s in real_streams),
            "streams": streams}


@contextlib.contextmanager
def _output(target: str | Path, suffixes: set[str]):
    out = Path(target).absolute()
    if out.suffix.lower() not in suffixes:
        raise MediaError(f"输出扩展名必须是 {' / '.join(sorted(suffixes))}")
    if out.exists() or out.is_symlink():
        raise FileExistsError(f"输出文件已存在：{out}")
    if not out.parent.is_dir():
        raise MediaError(f"输出目录不存在：{out.parent.name}")
    # Work in the output filesystem; atomically publish without replacing another result.
    with tempfile.TemporaryDirectory(prefix=".caption-render-", dir=out.parent) as directory:
        temporary = Path(directory) / ("result" + out.suffix.lower())
        yield temporary
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise MediaError("没有生成有效的输出文件")
        # Windows rename is exclusive and also works on volumes without hard links.
        if os.name == "nt":
            temporary.rename(out)
        else:
            try:
                os.link(temporary, out)
            except FileExistsError:
                raise
            except OSError:
                with temporary.open("rb") as src:
                    dst = out.open("xb")
                    try:
                        with dst:
                            shutil.copyfileobj(src, dst, 1024 * 1024)
                    except BaseException:
                        out.unlink(missing_ok=True)
                        raise


def _ffmpeg() -> list[str]:
    return [_executable("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-n"]


def _input(path: Path) -> list[str]:
    return ["-protocol_whitelist", "file,pipe", "-i", str(path)]


def extract(source: str | Path, output: str | Path, start_ms: int | None = None,
            end_ms: int | None = None, *, audio_track: int = 0, cancel: Cancel | None = None) -> Path:
    """Write selected audio to 16 kHz, mono, signed 16-bit PCM WAV."""
    if type(audio_track) is not int or audio_track < 0:
        raise MediaError("音轨序号应为非负整数")
    if start_ms is not None and (type(start_ms) is not int or start_ms < 0):
        raise MediaError("开始时间应为非负整数毫秒")
    start = start_ms or 0
    if end_ms is not None and (type(end_ms) is not int or end_ms <= start):
        raise MediaError("结束时间应大于开始时间（整数毫秒）")
    source = _path(source)
    with _output(output, {".wav"}) as tmp:
        seek = ["-ss", _seconds(start)] if start else []
        limit = ["-t", _seconds(end_ms - start)] if end_ms is not None else []
        _run(_ffmpeg() + seek + _input(source) + limit + [
            "-map", f"0:a:{audio_track}", "-vn", "-sn", "-dn", "-ac", "1",
            "-ar", "16000", "-c:a", "pcm_s16le", str(tmp),
        ], cancel=cancel)
        # A WAV with only a header (seek beyond media, etc.) cannot be transcribed.
        import wave
        with wave.open(str(tmp), "rb") as wav:
            if wav.getnframes() == 0:
                raise MediaError("所选片段没有可处理的音频")
    return Path(output).absolute()


def _audio_map(track: int, all_audio: bool) -> list[str]:
    if type(track) is not int or track < 0:
        raise MediaError("音轨编号无效")
    if all_audio:
        return ["-map", "0:a?", "-disposition:a", "-default", f"-disposition:a:{track}", "+default"]
    # Only track zero is optional, so silent videos can still receive captions.
    return ["-map", f"0:a:{track}" + ("" if track else "?"), "-disposition:a:0", "+default"]


def burn(media: str | Path, subtitle: str | Path, output: str | Path, *,
         audio_track: int = 0, all_audio: bool = False,
         crf: int = 20, preset: str = "medium", cancel: Cancel | None = None,
         progress_stream: TextIO | None = None) -> Path:
    """Encode an MP4 with ASS/SRT/VTT hard subtitles and AAC audio."""
    source = _path(media)
    sub = _path(subtitle)
    if sub.suffix.lower() not in {".srt", ".ass", ".vtt"}:
        raise MediaError("字幕烧录支持 SRT、VTT 和 ASS")
    if type(crf) is not int or not 0 <= crf <= 51:
        raise MediaError("CRF 应为 0–51 的整数")
    if preset not in {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"}:
        raise MediaError("不支持的 x264 预设")
    with _output(output, {".mp4"}) as tmp:
        # Keep the filter input a simple ASCII relative name: no escaping ambiguity
        # for commas, apostrophes, brackets, Windows drive letters, or Unicode paths.
        staged = tmp.parent / ("captions" + sub.suffix.lower())
        shutil.copyfile(sub, staged)
        _run(_ffmpeg() + _input(source) + [
            "-map", "0:V:0", *_audio_map(audio_track, all_audio), "-vf",
            f"subtitles={staged.name},pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-movflags", "+faststart", str(tmp),
        ], cwd=tmp.parent, cancel=cancel, progress_stream=progress_stream)
        _check_cancel(cancel)
    return Path(output).absolute()


def mux_subtitles(media: str | Path, subtitle: str | Path, output: str | Path, *,
                  audio_track: int = 0, all_audio: bool = False,
                  cancel: Cancel | None = None, progress_stream: TextIO | None = None) -> Path:
    """Embed selectable subtitles and copy the selected audio or all audio tracks."""
    source = _path(media)
    sub = _path(subtitle)
    out = Path(output)
    if sub.suffix.lower() not in {".srt", ".ass", ".vtt"}:
        raise MediaError("字幕轨嵌入支持 SRT、VTT 和 ASS")
    subtitle_codec = "mov_text" if out.suffix.lower() == ".mp4" else (
        "ass" if sub.suffix.lower() == ".ass" else "srt"
    )
    with _output(output, {".mp4", ".mkv"}) as tmp:
        _run(_ffmpeg() + _input(source) + _input(sub) + [
            "-map", "0:V:0", *_audio_map(audio_track, all_audio), "-map", "1:s:0",
            "-c:v", "copy", "-c:a", "copy", "-c:s", subtitle_codec, str(tmp),
        ], cancel=cancel, progress_stream=progress_stream)
        _check_cancel(cancel)
    return Path(output).absolute()


def _asr_samples(audio: Path, cancel: Cancel | None):
    # Decode using our FFmpeg/PCM contract instead of exposing application input
    # to PyAV version-specific file opening inside faster-whisper.
    import wave
    import numpy as np

    def read_pcm(path: Path):
        with wave.open(str(path), "rb") as wav:
            if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth(),
                wav.getcomptype()) != (1, 16000, 2, "NONE"):
                raise wave.Error("requires mono 16 kHz 16-bit PCM")
            # Materialize only the float array needed by Whisper. A one-hour
            # track would otherwise keep an extra 110 MiB of PCM during conversion.
            frames = wav.getnframes()
            if frames * 2 > path.stat().st_size:
                raise wave.Error("incomplete PCM data")
            if not frames:
                raise MediaError("音频为空，无法转录")
            samples = np.empty(frames, dtype=np.float32)
            block = 256 * 1024
            for start in range(0, frames, block):
                _check_cancel(cancel)
                target = samples[start:start + block]
                pcm = wav.readframes(len(target))
                if len(pcm) != 2 * len(target):
                    raise wave.Error("incomplete PCM data")
                np.multiply(np.frombuffer(pcm, dtype="<i2"), np.float32(1 / 32768), out=target)
            return samples

    _check_cancel(cancel)
    try:
        return read_pcm(audio)
    except (EOFError, wave.Error):
        with tempfile.TemporaryDirectory(prefix="caption-asr-audio-") as directory:
            return read_pcm(extract(audio, Path(directory) / "mono.wav", cancel=cancel))


def _faster_whisper(
    audio: Path, model: str, language: str | None, device: str, compute_type: str | None,
    beam_size: int, vad: bool, offset_ms: int, cancel: Cancel | None, progress: Progress | None,
    initial_prompt: str | None, local_files_only: bool,
) -> dict:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise MediaError("未安装语音识别依赖。请运行 python -m pip install faster-whisper") from e
    if device not in {"cpu", "cuda", "auto"}:
        raise MediaError("识别设备应为 cpu、cuda 或 auto")
    chosen_type = compute_type or {"cpu":"int8", "cuda":"float16", "auto":"default"}[device]
    _check_cancel(cancel)
    try:
        samples = _asr_samples(audio, cancel)
        # Reuse a complete local snapshot without waiting for a network check.
        if not local_files_only and not Path(model).is_dir():
            from faster_whisper.utils import download_model
            try:
                cached = Path(download_model(model, local_files_only=True))
            except (OSError, ValueError):
                pass
            else:
                if all((cached / f).is_file() for f in ("config.json", "model.bin", "tokenizer.json")):
                    model = str(cached)
        recognizer = WhisperModel(model, device=device, compute_type=chosen_type,
                                  local_files_only=local_files_only)
        _check_cancel(cancel)
        segments, info = recognizer.transcribe(samples, language=language, beam_size=beam_size,
                                              word_timestamps=True, vad_filter=vad, initial_prompt=initial_prompt)
        duration = float(getattr(info, "duration", 0))
        words, cues = [], []
        for segment in segments:
            _check_cancel(cancel)
            start = _duration_ms(segment.start)
            end = _duration_ms(segment.end)
            if segment.text.strip() and start is not None and end is not None and end > start:
                cues.append(Cue(start + offset_ms, end + offset_ms, segment.text.strip()))
            # Whisper can assign a zero-length span to a real character, e.g.
            # “欢” in “欢迎”. Attach it to a timed neighbour without inventing
            # timestamps, but only if doing so reconstructs the segment text.
            timed = []
            pending = ""
            original = []
            for w in segment.words or []:
                if not w.word.strip():
                    continue
                a = _duration_ms(w.start)
                b = _duration_ms(w.end)
                if a is None or b is None or b <= a:
                    if timed and not pending and all(ch in "，。！？；：、,.!?;:" for ch in w.word.strip()):
                        timed[-1]["text"] += w.word
                    else:
                        pending += w.word
                    continue
                original.append(w.word)
                timed.append({"text": pending+w.word, "start_ms": a + offset_ms, "end_ms": b + offset_ms})
                pending = ""
            if timed:
                timed[-1]["text"] += pending
                if "".join(w["text"] for w in timed).strip() != segment.text.strip():
                    for entry, text in zip(timed, original):
                        entry["text"] = text
                words.extend(timed)
            if progress is not None and duration > 0:
                progress(max(0., min(.99, segment.end / duration)))
    except MediaError:
        raise
    except Exception as e:
        raise MediaError(f"本地语音识别失败（{type(e).__name__}）：{e}") from e
    if progress is not None:
        progress(1.)
    return {"words": sorted(words, key=lambda w: w["start_ms"]), "cues": cues,
            "language": getattr(info, "language", None)}


def transcribe(audio: str | Path, model: str | None = None, language: str | None = None,
               device: str = "cpu", *, compute_type: str | None = None, beam_size: int = 5,
               vad: bool = True, offset_ms: int = 0, cancel: Cancel | None = None,
               progress: Progress | None = None, initial_prompt: str | None = None,
               engine: str = "faster-whisper", local_files_only: bool = False) -> dict:
    """Return original ASR text, words and timeline offset (whole-media time)."""
    p = _path(audio)
    if type(offset_ms) is not int or offset_ms < 0:
        raise MediaError("偏移量应为非负整数毫秒")
    if type(beam_size) is not int or beam_size < 1:
        raise MediaError("beam_size 应为正整数")
    if engine == "whisper.cpp":
        if not model:
            raise MediaError("请指定 whisper.cpp 本地模型文件")
        return _whisper_cpp(p, model, language, device, beam_size, vad, offset_ms, cancel, progress, initial_prompt)
    if engine != "faster-whisper":
        raise MediaError("不支持此语音识别引擎")
    if model is None:
        # Source checkouts can reuse the desktop bundle. A default invocation
        # must not start a download if the bundle has not been prepared.
        bundled = Path(__file__).resolve().parents[1] / "desktop/resources/models/faster-whisper-tiny"
        model = str(bundled) if (bundled / "model.bin").is_file() else "tiny"
        local_files_only = True
    return _faster_whisper(p, model, language, device, compute_type, beam_size, vad, offset_ms,
                           cancel, progress, initial_prompt, local_files_only)


def _cpp_results(payload: dict, offset_ms: int) -> dict:
    segments = payload.get("transcription")
    if not isinstance(segments, list):
        raise MediaError("whisper.cpp JSON 缺少 transcription 列表")
    words = []
    cues = []

    def span(row):
        location = row.get("offsets")
        if not isinstance(location, dict):
            return None
        a, b = location.get("from"), location.get("to")
        return (a + offset_ms, b + offset_ms) if type(a) is int and type(b) is int and 0 <= a < b else None

    for row in segments:
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            raise MediaError("whisper.cpp JSON 字幕段格式无效")
        text = row["text"].strip()
        when = span(row)
        if text and when:
            cues.append(Cue(*when, text))
        for token in row.get("tokens") or []:
            if not isinstance(token, dict) or not isinstance(token.get("text"), str):
                continue
            word = token["text"]
            when = span(token)
            if when and word.strip() and not word.startswith("[_") and word not in {"<|nospeech|>", "<|endoftext|>"}:
                words.append({"text": word, "start_ms": when[0], "end_ms": when[1]})
    return {"words": sorted(words, key=lambda w: w["start_ms"]), "cues": cues,
            "language": (payload.get("result") or {}).get("language")}


def _whisper_cpp(audio: Path, model: str, language: str | None, device: str, beam_size: int,
                 vad: bool, offset_ms: int, cancel: Cancel | None, progress: Progress | None,
                 initial_prompt: str | None) -> dict:
    model_file = _path(model)
    if device not in {"cpu", "cuda", "auto"}:
        raise MediaError("识别设备应为 cpu、cuda 或 auto")
    with tempfile.TemporaryDirectory(prefix="caption-whisper-") as directory:
        output_base = Path(directory) / "transcript"
        args = [_executable("whisper-cli"), "-f", str(audio), "-m", str(model_file),
                "-l", language or "auto", "-bs", str(beam_size), "-ojf", "-of", str(output_base)]
        if device == "cpu":
            args += ["-ng"]
        if initial_prompt:
            args += ["--prompt", initial_prompt]
        vad_model = os.getenv("CAPTION_WHISPER_VAD_MODEL")
        if vad and vad_model:
            args += ["--vad", "--vad-model", str(_path(vad_model))]
        on_line = None
        if progress is not None:
            args.append("-pp")
            last = [-1]
            def on_line(line: str):
                found = re.search(r"progress\s*=\s*(\d+)%", line)
                if not found:
                    return
                percent = min(99, max(0, int(found.group(1))))
                if percent <= last[0]:
                    return
                last[0] = percent
                progress(percent / 100)
        _run(args, cancel=cancel, on_stderr_line=on_line)
        try:
            data = json.loads(output_base.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise MediaError("whisper.cpp 未返回有效 JSON，请检查 whisper-cli 版本") from e
    if not isinstance(data, dict):
        raise MediaError("whisper.cpp 返回内容不符合预期")
    result = _cpp_results(data, offset_ms)
    if progress is not None:
        progress(1.)
    return result
