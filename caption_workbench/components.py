"""On-demand Windows x64 components. Only checksum-pinned wheels are accepted."""
from __future__ import annotations

import argparse
import hashlib
from http.client import HTTPException
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4
from zipfile import ZipFile, BadZipFile

GROUPS = json.loads(Path(__file__).with_name("components.json").read_text("utf-8"))
SOURCES = {
    "tsinghua": "https://pypi.tuna.tsinghua.edu.cn/packages/",
    "aliyun": "https://mirrors.aliyun.com/pypi/packages/",
    "official": "https://files.pythonhosted.org/packages/",
}
IMPORTS = {
    "inference": ("ctranslate2", "sentencepiece", "yaml", "packaging"),
    "asr": ("faster_whisper", "av", "tokenizers", "onnxruntime"),
}
MEDIA_FILES = {
    "ffmpeg/binaries/bin/ffmpeg.exe": "ffmpeg.exe",
    "ffmpeg/binaries/bin/ffprobe.exe": "ffprobe.exe",
    "ffmpeg/binaries/README.txt": "README.txt",
    "ffmpeg/binaries/LICENSE": "LICENSE",
}


def supported():
    return (sys.platform == "win32" and sys.version_info[:2] == (3, 12)
            and sys.maxsize > 2**32 and platform.machine().lower() in ("amd64", "x86_64"))


def folder(home, group):
    key = "".join(row["sha256"] for row in GROUPS[group])
    return home / (group + "-" + hashlib.sha256(key.encode()).hexdigest()[:12])


def verified_files(dest):
    marker = dest / ".ready.json"
    if dest.is_symlink() or marker.is_symlink() or not marker.is_file():
        return None
    try:
        files = json.loads(marker.read_text("utf-8"))
        if not isinstance(files, dict) or not files:
            return None
        for name, size in files.items():
            path = Path(name)
            if path.anchor or ".." in path.parts or ":" in name or "\\" in name:
                return None
            entry = (dest / path).lstat()
            if not stat.S_ISREG(entry.st_mode) or entry.st_size != size:
                return None
        return files
    except (OSError, ValueError):
        return None


def installed(home, group, verify=False):
    dest = folder(home, group)
    if verify:
        return verified_files(dest) is not None
    marker = dest / ".ready.json"
    return not dest.is_symlink() and not marker.is_symlink() and marker.is_file()


def reuse_components(home, previous):
    """Copy only complete current versions. Never replace the destination or remove the original."""
    if not supported() or not previous.is_dir() or previous == home:
        return ""
    warning = ""
    for group in GROUPS:
        source, target = folder(previous, group), folder(home, group)
        if target.exists() or not source.exists():
            continue
        try:
            files = verified_files(source)
            if not files or source.resolve().parent != previous:
                raise ValueError("旧组件目录无效")
            with TemporaryDirectory(dir=home, prefix=".install-") as tmp:
                dest = folder(Path(tmp), group)
                dest.mkdir()
                for name in files:
                    src = source / name
                    if not src.resolve().is_relative_to(source):
                        raise ValueError("旧组件文件路径无效")
                    output = dest / name
                    output.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, output)
                (dest / ".ready.json").write_text(json.dumps(files), encoding="utf-8")
                if not verified_files(dest):
                    raise ValueError("复制校验失败")
                if not target.exists():
                    dest.rename(target)
        except (OSError, ValueError, RuntimeError):
            if not installed(home, group, verify=True):
                warning = "部分旧组件未能复制，原文件已保留。请检查磁盘空间和权限，或安装缺少的组件。"
    return warning


def activate(home):
    """Isolated Python ignores PYTHONPATH. Add only complete, versioned component folders."""
    if not supported():
        return
    if installed(home, "media"):
        for tool in ("ffmpeg", "ffprobe"):
            os.environ["CAPTION_" + tool.upper()] = str(folder(home, "media") / (tool + ".exe"))
    for group in IMPORTS:
        if installed(home, group):
            sys.path.insert(0, str(folder(home, group)))


def system_tool(name):
    return shutil.which(os.environ.get("CAPTION_" + name.upper()) or name)


def source_for(home, group):
    if supported() and folder(home, group).exists():
        return "installed" if installed(home, group, verify=True) else "missing"
    if os.environ.get("CAPTION_MANAGED_RUNTIME") != "1":
        if group == "media":
            if system_tool("ffmpeg") and system_tool("ffprobe"):
                return "local"
        elif all(importlib.util.find_spec(name) for name in IMPORTS[group]):
            return "local"
    return "missing"


def needed(home, group):
    groups = ("inference", "asr") if group == "asr" else (group,)
    return [key for key in groups if source_for(home, key) == "missing"]


def urls(row, mirror):
    keys = SOURCES if mirror == "auto" else [mirror]
    return [SOURCES[key] + row["path"] + "/" + row["file"] for key in keys]


def status(home):
    sources = {group: source_for(home, group) for group in GROUPS}
    result = {}
    for group, source in sources.items():
        keys = ("inference", "asr") if group == "asr" else (group,)
        missing = [k for k in keys if sources[k] == "missing"]
        files = [row for k in missing for row in GROUPS[k]]
        result[group] = dict(source=source if not missing else "missing",
                             size=sum(row["size"] for row in files))
    media = sources["media"]
    return dict(groups=result, supported=supported(), home=str(home),
                python=platform.python_version(), managed=os.environ.get("CAPTION_MANAGED_RUNTIME") == "1",
                ffmpeg=str(folder(home, "media") / "ffmpeg.exe") if media == "installed" else
                system_tool("ffmpeg") if media == "local" else None)


def check_cancel():
    marker = os.environ.get("CAPTION_COMPONENT_CANCEL")
    if marker and Path(marker).exists():
        raise InterruptedError("安装已取消")


def copy_verified(stream, target, row, report):
    count = 0
    digest = hashlib.sha256()
    with target.open("xb") as out:
        while True:
            check_cancel()
            chunk = stream.read(256 * 1024)
            if not chunk:
                break
            count += len(chunk)
            if count > row["size"]:
                raise ValueError("文件大小异常")
            digest.update(chunk)
            out.write(chunk)
            report(count)
    if count != row["size"] or digest.hexdigest() != row["sha256"]:
        raise ValueError("文件大小或 SHA-256 校验失败")


def obtain(home, row, mirror, offline, staging, report):
    name = row["file"]
    local = home / "offline" / name
    cache = home / "downloads" / name
    part = staging / name
    if offline:
        if not local.is_file():
            raise ValueError("手动安装缺少 " + name)
        with local.open("rb") as src:
            try:
                copy_verified(src, part, row, report)
            except ValueError as exc:
                raise ValueError(f"{name} {exc}") from exc
        return part
    if cache.is_file():
        try:
            with cache.open("rb") as src:
                copy_verified(src, part, row, report)
            return part
        except ValueError:
            part.unlink(missing_ok=True)
    error = ""
    for url in urls(row, mirror):
        check_cancel()
        try:
            with urlopen(url, timeout=18) as response:
                if urlsplit(response.url).scheme != "https":
                    raise ValueError("下载源需要 HTTPS")
                copy_verified(response, part, row, report)
            # Retain individual verified wheels if a later download is interrupted.
            cache.parent.mkdir(exist_ok=True)
            part.replace(cache)
            return cache
        except InterruptedError:
            raise
        except (OSError, ValueError, HTTPException) as exc:
            if isinstance(exc, OSError) and exc.errno in (13, 28):
                raise
            part.unlink(missing_ok=True)
            error = str(exc)
    raise ValueError(f"下载 {name} 失败，请更换下载源或手动安装。{error}")


def extract(wheel, dest, group):
    with ZipFile(wheel) as archive:
        for item in archive.infolist():
            check_cancel()
            if item.is_dir():
                continue
            name = item.filename
            if group == "media":
                if name not in MEDIA_FILES:
                    continue
                name = MEDIA_FILES[name]
            rel = PurePosixPath(name)
            if rel.is_absolute() or ".." in rel.parts or "\\" in name or ":" in name:
                raise ValueError("组件内含非法路径")
            if rel.suffix in (".pth", ".pyc") or "__pycache__" in rel.parts:
                continue
            path = dest.joinpath(*rel.parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as src, path.open("xb") as out:
                shutil.copyfileobj(src, out, 512 * 1024)


def run(*cmd):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding="utf-8", errors="replace", timeout=60,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise ValueError("组件启动失败，请检查 Visual C++ x64 运行库。" + result.stdout.strip()[-300:])
    return result.stdout


def probe(home, group, dest):
    if group == "media":
        run(dest / "ffprobe.exe", "-version")
        filters = run(dest / "ffmpeg.exe", "-hide_banner", "-filters")
        encoders = run(dest / "ffmpeg.exe", "-hide_banner", "-encoders")
        if " subtitles " not in filters or " silenceremove " not in filters or " libx264 " not in encoders:
            raise ValueError("FFmpeg 不支持字幕压制或音频检查")
        return
    paths = [str(dest)]
    if group == "asr" and installed(home, "inference"):
        paths.append(str(folder(home, "inference")))
    run(sys.executable, "-I", "-B", "-X", "utf8", "-c",
        "import sys; sys.path[:0] = sys.argv[1:]; import " + ", ".join(IMPORTS[group]), *paths)


def publish(dest, target):
    """Replace an incomplete installation only after the new one passed its probe."""
    backup = None
    if target.exists():
        if target.is_symlink() or not target.is_dir():
            raise ValueError(f"请先移出 {target} 后重试")
        backup = target.with_name(f"{target.name}-backup-{uuid4().hex}")
        target.rename(backup)
    try:
        # Windows may hold ffmpeg.exe briefly after the capability probe exits.
        for delay in (0, .2, .5, 1, 2):
            time.sleep(delay)
            check_cancel()
            try:
                dest.rename(target)
                return
            except PermissionError:
                if delay == 2:
                    raise
    finally:
        if backup and not target.exists():
            backup.rename(target)


def install(home, group, mirror, offline, progress):
    if not supported():
        raise ValueError("组件安装仅支持 Windows x64 和 Python 3.12，源码环境请按说明安装依赖")
    groups = needed(home, group)
    total = sum(row["size"] for key in groups for row in GROUPS[key])
    done = 0
    home.mkdir(parents=True, exist_ok=True)
    if total and shutil.disk_usage(home).free < total * 4:
        raise ValueError("组件目录磁盘空间不足，请清理后重试")
    progress(0, total)
    for key in groups:
        target = folder(home, key)
        with TemporaryDirectory(dir=home, prefix=".install-") as tmp:
            staging = Path(tmp)
            dest = staging / "files"
            dest.mkdir()
            for row in GROUPS[key]:
                check_cancel()
                wheel = obtain(home, row, mirror, offline, staging, lambda n: progress(done + n, total))
                extract(wheel, dest, key)
                done += row["size"]
            check_cancel()
            probe(home, key, dest)
            check_cancel()
            files = {p.relative_to(dest).as_posix(): p.stat().st_size for p in dest.rglob("*") if p.is_file()}
            (dest / ".ready.json").write_text(json.dumps(files), encoding="utf-8")
            if not installed(home, key, verify=True):
                publish(dest, target)
            if not offline:
                for row in GROUPS[key]:
                    (home / "downloads" / row["file"]).unlink(missing_ok=True)
    progress(total, total)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["status", "install", "manual", "links"])
    parser.add_argument("group", nargs="?", choices=tuple(GROUPS))
    parser.add_argument("--mirror", choices=["auto", *SOURCES], default="auto")
    parser.add_argument("--reuse-from", type=Path)
    args = parser.parse_args()
    home = Path(os.environ["CAPTION_COMPONENT_HOME"]).resolve()
    if args.action != "status" and not args.group:
        parser.error("缺少组件名称")
    last = 0.0

    def report(done, total):
        nonlocal last
        if done == total or time.monotonic() - last >= .1:
            print(f"{done}/{total}", file=sys.stderr, flush=True)
            last = time.monotonic()

    if args.action == "links":
        print(json.dumps([urls(row, args.mirror)[0] for key in needed(home, args.group) for row in GROUPS[key]]))
        return
    if args.action in ("install", "manual"):
        install(home, args.group, args.mirror, args.action == "manual", report)
    warning = reuse_components(home, args.reuse_from.resolve()) if args.action == "status" and args.reuse_from else ""
    print(json.dumps(dict(status(home), warning=warning)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
