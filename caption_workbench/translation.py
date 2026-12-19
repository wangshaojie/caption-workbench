"""Plain subtitle translation. Neither implementation uses the chat credentials."""
from __future__ import annotations

from hashlib import sha256
from html import unescape
from http.client import HTTPException
from io import BytesIO
import json
from pathlib import Path
import re
import socket
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from zipfile import ZipFile

from .language_work import LanguageError, _NoRedirect, _check_cancel
from .subtitles import _simplifier


PACKS = json.loads(Path(__file__).with_name("translation-models.json").read_text(encoding="utf8"))
_QUOTA = "MyMemory 在线翻译额度已用完或请求受限。匿名额度每天 5,000 字符，填写联系邮箱后为 50,000 字符。请稍后重试，或切换到离线翻译或自定义大模型。"
_UNAVAILABLE = "无法连接 MyMemory，请检查网络，或改用离线翻译。"
_ONLINE_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def detect_language(cues):
    try:
        from py3langid import classify
    except ImportError:
        raise LanguageError("缺少 py3langid，请手动选择原文语言或安装语言检测组件") from None
    sample = "\n".join(c.source for c in cues[:100])[:3000]
    if not any(ch.isalpha() for ch in sample):
        raise LanguageError("未检测到原文语言，请手动选择原文语言")
    return str(classify(sample)[0])


def translator(kind, source, target, cues, model_dir, email=""):
    source = (source or detect_language(cues)).lower()
    target = target.lower()
    if source in {"zh-cn", "zh-hans"}:
        source = "zh"
    if target in {"zh-cn", "zh-hans"}:
        target = "zh"
    if source == target:
        raise LanguageError("原文和目标语言相同，请检查原文语言和翻译目标语言")
    if kind == "online":
        return MyMemory(source, target, email)
    if kind == "offline":
        return Offline(source, target, model_dir)
    raise LanguageError("请选择可用的翻译方式")


def _segments(text, byte_limit=500):
    """Split at a nearby word or sentence boundary without breaking a UTF-8 character."""
    start = end = size = boundary = 0
    while end < len(text):
        ch = text[end]
        width = len(ch.encode("utf8"))
        if size + width > byte_limit:
            cut = boundary if boundary > (start + end) // 2 else end
            yield text[start:cut]
            start = cut
            size = len(text[cut:end].encode("utf8"))
        size += width
        end += 1
        if ch.isspace() or ch in "。！？；，.!?;,":
            boundary = end
    if start < end:
        yield text[start:]


class TextTranslator:
    def __init__(self, source, target, name):
        self.source, self.target = source, target
        self.memory_namespace = f"{name}:{source}:{target}"

    def complete(self, instructions, payload, *, should_cancel=None):
        if payload["mode"] != "translate":
            raise LanguageError("该服务只支持字幕翻译")
        items = []
        for item in payload["items"]:
            parts = []
            for part in _segments(item["source"]):
                _check_cancel(should_cancel)
                if part.strip():
                    parts.append(self.translate(part.strip()))
            text = ("" if self.target in {"zh", "ja"} else " ").join(parts)
            if self.target == "zh":
                text = _simplifier().convert(text)
            items.append({"id": item["id"], "text": text})
        return json.dumps({"items": items}, ensure_ascii=False)


class MyMemory(TextTranslator):
    def __init__(self, source, target, email=""):
        super().__init__(source, target, "mymemory")
        if email is None:
            email = ""
        if not isinstance(email, str):
            raise LanguageError("MyMemory 联系邮箱格式不正确，请在设置中修改或留空")
        email = email.strip()
        if email and (len(email) > 254 or not _ONLINE_EMAIL.fullmatch(email)):
            raise LanguageError("MyMemory 联系邮箱格式不正确，请在设置中修改或留空")
        self.email = email
        codes = {"zh": "zh-CN"}
        self.pair = codes.get(source, source) + "|" + codes.get(target, target)
        self._open = build_opener(_NoRedirect()).open

    def translate(self, text):
        params = {"q": text, "langpair": self.pair}
        if self.email:
            params["de"] = self.email
        query = urlencode(params)
        request = Request("https://api.mymemory.translated.net/get?" + query,
                          headers={"Accept": "application/json", "User-Agent": "CaptionWorkbench/0.2"})
        try:
            with self._open(request, timeout=20) as response:
                raw = response.read(1024 * 1024 + 1)
            result = json.loads(raw)
            if not isinstance(result, dict) or len(raw) > 1024 * 1024:
                raise ValueError()
        except HTTPError as exc:
            exc.close()
            if exc.code == 429:
                raise LanguageError(_QUOTA) from None
            raise LanguageError(f"MyMemory 请求失败（HTTP {exc.code}），请检查语言设置或稍后重试") from None
        except (URLError, OSError, HTTPException) as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, TimeoutError):
                raise LanguageError("MyMemory 响应超时，请检查网络或稍后重试") from None
            if isinstance(reason, socket.gaierror):
                raise LanguageError("无法解析 MyMemory 域名，请检查网络和 DNS 设置") from None
            if isinstance(reason, ssl.SSLError):
                raise LanguageError("无法与 MyMemory 建立安全连接，请检查系统时间和网络设置") from None
            raise LanguageError(_UNAVAILABLE) from None
        except (ValueError, RecursionError):
            raise LanguageError("MyMemory 返回的数据无效，请稍后重试") from None
        status = str(result.get("responseStatus"))
        data = result.get("responseData")
        answer = data.get("translatedText") if isinstance(data, dict) else None
        if (status == "429" or str(result.get("quotaFinished")).lower() in {"true", "1"}
                or str(answer).upper().startswith("MYMEMORY WARNING:")):
            raise LanguageError(_QUOTA)
        if status != "200" or not isinstance(answer, str) or not answer.strip():
            raise LanguageError("MyMemory 未能翻译，请检查原文和目标语言，或更换翻译方式")
        return unescape(answer).strip()


class Offline(TextTranslator):
    def __init__(self, source, target, directory):
        pair = source + "_" + target
        if pair not in PACKS:
            raise LanguageError(f"离线翻译仅支持中英互译，当前为 {source} → {target}。请检查原文语言。")
        spec = PACKS[pair]
        super().__init__(source, target, spec["entry"])
        if not directory:
            raise LanguageError("请用 --model-dir 指定离线翻译包目录")
        self.path = Path(directory) / spec["entry"]
        self.spec = spec
        self.engine = None

    def _load(self):
        try:
            import ctranslate2
            import sentencepiece
        except (OSError, ImportError):
            raise LanguageError("缺少离线翻译组件，请安装 CTranslate2 和 SentencePiece") from None
        try:
            with self.path.open("rb") as stream:
                data = stream.read(self.spec["size"] + 1)
        except OSError:
            raise LanguageError("找不到离线翻译包，请在「翻译服务 → 离线翻译」下载对应方向的模型") from None
        if len(data) != self.spec["size"] or sha256(data).hexdigest() != self.spec["sha256"]:
            raise LanguageError("离线翻译包校验失败，请移出损坏文件后重新下载")
        # Load only the pinned tokenizer and CT2 data. Do not extract the archive
        # or deserialize any other bundled components (e.g. sentence splitters).
        prefix = self.path.stem + "/"
        with ZipFile(BytesIO(data)) as archive:
            self.tokenizer = sentencepiece.SentencePieceProcessor(
                model_proto=archive.read(prefix + "sentencepiece.model"))
            files = {name: archive.read(prefix + "model/" + name)
                     for name in ("model.bin", "config.json", "shared_vocabulary.json")}
        self.engine = ctranslate2.Translator("model", files=files, device="cpu", compute_type="int8")

    def translate(self, text):
        try:
            if self.engine is None:
                self._load()
            tokens = self.tokenizer.encode(text, out_type=str)
            result = self.engine.translate_batch([tokens], beam_size=4, max_input_length=0,
                                                 max_decoding_length=1024)[0]
            # OPUS target tokens can be absent from the source tokenizer.
            decoded = "".join(result.hypotheses[0]).replace("▁", " ").strip()
        except (RuntimeError, IndexError):
            raise LanguageError("离线翻译失败，请检查翻译包和可用内存") from None
        if not decoded or re.search(r"<unk>", decoded):
            raise LanguageError("离线模型未能完整翻译该句，请校对原文后重试")
        return decoded
