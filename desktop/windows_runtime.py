"""Audit the Windows runtime inputs. Only the builder's afterPack hook supplies a destination."""

import argparse
from hashlib import sha256
from importlib import metadata
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

DESKTOP = Path(__file__).resolve().parent
ROOT = DESKTOP.parent
VERSION = json.loads((DESKTOP / "package.json").read_text("utf-8"))["version"]
PY = Path("python")
VC = json.loads((DESKTOP / "vc-redist.json").read_text("utf-8"))
VC_DIR = DESKTOP / "resources/vc-redist" / VC["version"] / "x64"


def check_vc_file(name, data, expected):
    # PE32+ for AMD64. In particular, reject the ARM64 and x86 versions of the same DLL.
    offset = struct.unpack_from("<I", data, 60)[0] if len(data) >= 64 else 0
    if (data[:2] != b"MZ" or data[offset:offset+6] != b"PE\0\0\x64\x86"
            or data[offset+24:offset+26] != b"\x0b\x02"):
        raise ValueError(f"{name} 不是 Windows x64 运行库")
    if expected and sha256(data).hexdigest() != expected:
        raise ValueError(f"{name} SHA-256 校验失败，请运行 npm run prepare:vc 重新准备")


def verify_custom_vc(libs):
    # An explicitly supplied VS installation may contain a different servicing release.
    script = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$versions = foreach ($file in (ConvertFrom-Json -InputObject $env:CAPTION_VC_FILES)) {
    $sig = Get-AuthenticodeSignature -LiteralPath $file
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation,') {
        throw "Invalid Microsoft signature: $file"
    }
    (Get-Item -LiteralPath $file).VersionInfo.FileVersion
}
$versions = @($versions | Sort-Object -Unique)
if ($versions.Count -ne 1 -or $versions[0] -notmatch '^14[.]') { throw 'Inconsistent VC runtime versions' }
Write-Output $versions[0]
"""
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return output(powershell, "-NoProfile", "-NonInteractive", "-Command", script,
                  env={**os.environ, "PSModulePath": str(powershell.parent / "Modules"),
                       "CAPTION_VC_FILES": json.dumps([str(p) for p in libs.values()])}).strip()


def redistributables():
    custom = os.environ.get("CAPTION_VC_REDIST")
    root = Path(custom or VC_DIR).resolve()
    windows = Path(os.environ["SystemRoot"]).resolve()
    if root.is_relative_to(windows):
        raise ValueError("请使用开发工具的 x64 可再分发目录")
    libs = {}
    for name, expected in VC["files"].items():
        files = list(root.rglob(name)) if custom else [root / name]
        if len(files) != 1:
            raise ValueError(f"请在 CAPTION_VC_REDIST 下提供一套 x64 运行库，检查 {name}")
        path = files[0].resolve()
        if not path.is_relative_to(root) or path.is_relative_to(windows) or not path.is_file():
            raise ValueError(f"缺少有效的 {name}，请检查 {root} 或运行 npm run prepare:vc")
        check_vc_file(name, path.read_bytes(), None if custom else expected)
        libs[name] = path
    version = verify_custom_vc(libs) if custom else VC["version"]
    print(f"内置 Visual C++ x64 {version} · {len(libs)} 个 DLL · Python 和 whisper.cpp 各一份")
    return libs


def extract_vc(data, target):
    if sha256(data).hexdigest() != VC["sha256"]:
        raise ValueError("微软运行库组件包 SHA-256 校验失败")
    target.mkdir(parents=True, exist_ok=True)
    with ZipFile(BytesIO(data)) as archive, TemporaryDirectory(dir=target) as scratch:
        for name, expected in VC["files"].items():
            library = "OpenMP" if name == "vcomp140.dll" else "CRT"
            content = archive.read(VC["prefix"] + library + "/" + name)
            check_vc_file(name, content, expected)
            (Path(scratch) / name).write_bytes(content)
        # Do not change the installed files until all eight have passed verification.
        for name in VC["files"]:
            (Path(scratch) / name).replace(target / name)


def prepare_vc():
    if sys.platform != "win32":
        raise ValueError("请在 Windows x64 上准备运行库")
    if os.environ.get("CAPTION_VC_REDIST"):
        redistributables()
        return
    if not VC_DIR.resolve().is_relative_to(DESKTOP):
        raise ValueError("默认运行库目录应位于项目资源目录内")
    if all((VC_DIR / name).is_file() and sha256((VC_DIR / name).read_bytes()).hexdigest() == digest
           for name, digest in VC["files"].items()):
        redistributables()
        return
    print("从微软下载 Visual C++ x64 可再分发文件…", flush=True)
    with urlopen(VC["url"], timeout=90) as response:
        if not response.url.startswith("https://download.visualstudio.microsoft.com/"):
            raise ValueError("无效的微软运行库下载地址")
        extract_vc(response.read(8 * 1024**2), VC_DIR)
    redistributables()


def dependencies():
    site = Path(sysconfig.get_path("purelib")).resolve()
    for line in (DESKTOP / "windows-requirements.txt").read_text("utf-8").splitlines():
        name, expected = line.split("==")
        dist = metadata.distribution(name)
        if dist.version != expected or not dist.files:
            raise ValueError(f"请安装 {line}，当前为 {dist.version}")
        for path in dist.files:
            if path.is_absolute() or ".." in path.parts or "__pycache__" in path.parts:
                continue
            if path.suffix in (".pyc", ".pth") or path.name == "direct_url.json":
                continue
            source = dist.locate_file(path).resolve()
            if not source.is_relative_to(site):
                raise ValueError(f"{name} 依赖位于虚拟环境之外，无法使用 {path}")
            yield PY / "Lib/site-packages" / path, source


def inputs(vc):
    base = Path(sys.base_prefix)
    for name in ("python.exe", "pythonw.exe", "python3.dll", "python312.dll", "LICENSE.txt"):
        yield PY / name, base / name
    for name, path in vc.items():
        yield PY / name, path
    for path in (base / "DLLs").iterdir():
        if path.suffix.lower() in (".dll", ".pyd") and not path.name.startswith("_test"):
            yield PY / "DLLs" / path.name, path
    for path in (base / "Lib").rglob("*"):
        relative = path.relative_to(base)
        if {"site-packages", "__pycache__", "test", "ensurepip", "idlelib"} & set(relative.parts):
            continue
        if path.is_file() and path.suffix.lower() != ".pyc":
            yield PY / relative, path
    yield from dependencies()

    # Always take this checkout, even if an older wheel is installed in the venv.
    for source in (ROOT / "caption_workbench").rglob("*.py"):
        yield PY / source.relative_to(ROOT), source
    for name in ("translation-models.json", "components.json"):
        catalog = Path("caption_workbench") / name
        yield PY / catalog, ROOT / catalog
    yield Path("windows-requirements.txt"), DESKTOP / "windows-requirements.txt"
    for package in ("vue", "lucide-vue-next"):
        yield Path("licenses") / (package + ".txt"), DESKTOP / "node_modules" / package / "LICENSE"


def output(*cmd, env=None):
    return subprocess.check_output(cmd, stderr=subprocess.STDOUT, timeout=60, env=env,
                                   text=True, encoding="utf-8", errors="replace",
                                   creationflags=subprocess.CREATE_NO_WINDOW)


def audit(vc):
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or platform.machine().lower() not in ("amd64", "x86_64") or sys.maxsize < 2**32:
        raise ValueError("请使用 Windows x64 和 CPython 3.12 x64")
    if sys.prefix == sys.base_prefix:
        raise ValueError("请使用项目的独立 Python 虚拟环境")
    import tomllib
    if tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"] != VERSION:
        raise ValueError("pyproject.toml 与桌面版本不一致")
    plan = dict(inputs(vc))
    for dest, source in plan.items():
        if dest.is_absolute() or ".." in dest.parts or not source.is_file():
            raise ValueError(f"无效资源 {dest}，请检查 {source}")
    catalog = json.loads((ROOT / "caption_workbench/components.json").read_text("utf-8"))
    for group, entries in catalog.items():
        print(f"按需安装 {group} · {sum(item['size'] for item in entries)/1e6:.1f} MB")
    cli = DESKTOP / "resources/whisper.cpp/win32-x64/whisper-cli.exe"
    output(cli, "--help", env={**os.environ, "PATH": os.pathsep.join(
        [*dict.fromkeys(str(p.parent) for p in vc.values()), os.environ.get("PATH", "")])})
    print(f"Windows x64 · Python {platform.python_version()} · {len(plan)} 个运行文件 · {sum(p.stat().st_size for p in plan.values())/1024**2:.1f} MiB")
    return plan


# Exercise both the development inputs and, on future builds, the isolated copy.
PROBE = """
import sqlite3, ssl, pathlib, sys
import opencc, py3langid, numpy
import caption_workbench as engine
from caption_workbench import optimization, translation, cli
if engine.__version__ != sys.argv[1] or pathlib.Path(engine.__file__).resolve().parent != pathlib.Path(sys.argv[2]).resolve():
    raise ValueError('字幕引擎路径或版本不匹配')
if opencc.OpenCC('t2s').convert('簡體') != '简体':
    raise ValueError('缺少 OpenCC 简体转换字典')
cli.parser().parse_args(['show', 'check.db', '--with-plain-text'])
cli.parser().parse_args(['burn', 'check.db', 'in.mp4', 'out.mp4', '--progress', '--audio-track', '1'])
print('字幕引擎', engine.__version__, '· 基础组件正常，FFmpeg、推理引擎与模型按需安装')
"""


VC_PROBE = """
import ctypes, pathlib, sys
for name in sys.argv[3:]:
    dll = ctypes.WinDLL(name, winmode=0)
    path = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetModuleFileNameW(ctypes.c_void_p(dll._handle), path, len(path)):
        raise ctypes.WinError()
    if not pathlib.Path(path.value).samefile(pathlib.Path(sys.executable).with_name(name)):
        raise ValueError('未加载内置运行库 ' + path.value)
print('已验证 Python 程序目录中的 Visual C++ 运行库')
"""


def complete_vc_layout(vc, python, whisper):
    # The Python copy is part of inputs(). Each process needs its own executable-local DLLs.
    for name, source in vc.items():
        shutil.copyfile(source, whisper / name)
        expected = sha256(source.read_bytes()).hexdigest()
        for directory in (python, whisper):
            check_vc_file(name, (directory / name).read_bytes(), expected)


def prepare(destination):
    vc = redistributables()
    plan = audit(vc)
    output_args = ["-I", "-B", "-X", "utf8", "-c"]
    print(output(sys.executable, *output_args, f"import sys; sys.path.insert(0, {str(ROOT)!r})\n" + PROBE,
                 VERSION, ROOT / "caption_workbench").strip())
    if destination is None:
        return
    if destination.name != "runtime" or destination.parent.name != "resources" or not destination.parent.is_dir():
        raise ValueError("运行环境必须位于构建目录的 resources/runtime 下")
    destination.mkdir(exist_ok=False)
    for relative, source in plan.items():
        path = destination / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, path)
    python = destination / PY
    whisper = destination.parent / "whisper.cpp/win32-x64"
    complete_vc_layout(vc, python, whisper)
    (python / "python312._pth").write_text(".\nLib\nDLLs\nLib/site-packages\n", encoding="ascii")
    # No PATH access to development Python or FFmpeg during the built-engine check.
    env = {**os.environ, "PATH": str(Path(os.environ["SystemRoot"]) / "System32")}
    output(whisper / "whisper-cli.exe", "--help", env=env)
    print(output(python / "python.exe", *output_args, PROBE + VC_PROBE, VERSION,
                 python / "caption_workbench", *vc, env=env).strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--output", type=Path)
    action.add_argument("--prepare-vc", action="store_true")
    args = parser.parse_args()
    try:
        if args.prepare_vc:
            prepare_vc()
        else:
            prepare(args.output)
    except subprocess.CalledProcessError as error:
        sys.exit(f"{error.output}\n运行组件检查失败，退出码 {error.returncode}")
    except (OSError, ValueError, BadZipFile, metadata.PackageNotFoundError) as error:
        sys.exit(str(error))
