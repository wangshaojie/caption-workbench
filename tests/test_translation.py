from contextlib import closing, redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from caption_workbench import cli, project
from caption_workbench.language_work import LanguageError, TranslationMemory, run_language
from caption_workbench.subtitles import Cue
from caption_workbench.translation import MyMemory, Offline, PACKS, _segments, translator


def answer(text, status=200):
    return BytesIO(json.dumps({"responseStatus": status, "responseData": {"translatedText": text}}).encode())


class TranslationTests(TestCase):
    def test_saved_asr_language_and_local_detection_for_older_projects(self):
        with TemporaryDirectory() as folder:
            for lang in ("en", "zh", None):
                path = Path(folder) / f"sample-{lang}.db"
                project.create(path, [Cue(0, 1000, "A short subtitle for testing.")], [], "test", source_language=lang)
                with redirect_stdout(StringIO()) as out:
                    self.assertEqual(cli.main(["show", str(path)]), 0)
                self.assertEqual(json.loads(out.getvalue())["source_language"], lang)
                with mock.patch("caption_workbench.translation.detect_language", return_value="en") as detect, \
                        redirect_stdout(StringIO()) as out:
                    self.assertEqual(cli.main(["detect-language", str(path)]), 0)
                self.assertEqual(json.loads(out.getvalue())["language"], lang or "en")
                self.assertEqual(detect.call_count, int(lang is None))

    def test_connection_check_uses_fixed_sample_without_project_or_translation_memory(self):
        with mock.patch.object(MyMemory, "translate", return_value="你好世界") as translate, \
                mock.patch.object(project, "connect", side_effect=AssertionError("project access")), \
                mock.patch.object(TranslationMemory, "__init__", side_effect=AssertionError("memory access")), \
                redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main(["test-translation", "--provider", "online", "--lang", "zh"]), 0)
        translate.assert_called_once_with("Hello world")
        reply = json.loads(output.getvalue())
        self.assertEqual((reply["original"], reply["translated"]), ("Hello world", "你好世界"))
        self.assertGreaterEqual(reply["elapsedMs"], 0)

    def test_connection_check_returns_safe_actionable_failures(self):
        for failure, message in [(URLError(TimeoutError("hidden")), "超时"),
                                 (HTTPError("hidden", 429, "", {}, BytesIO()), "额度")]:
            with mock.patch("urllib.request.OpenerDirector.open", side_effect=failure), \
                    redirect_stdout(StringIO()) as output:
                self.assertEqual(cli.main(["test-translation", "--provider", "online", "--lang", "en"]), 1)
            reply = json.loads(output.getvalue())
            self.assertIn(message, reply["error"])
            self.assertNotIn("hidden", reply["error"])
            self.assertGreaterEqual(reply["elapsedMs"], 0)

    def test_anonymous_request_contains_only_selected_source_and_language_pair(self):
        cues = [Cue(0, 1000, "Hello & welcome!", id="a"), Cue(1000, 2000, "private", id="b")]
        client = MyMemory("en", "zh")
        client._open = mock.Mock(return_value=answer("歡迎 &amp; 你好"))
        with mock.patch.dict(os.environ, CAPTION_LLM_API_KEY="secret"):
            result = run_language(cues, provider=client, mode="translate", language="zh", cue_ids=["a"])
        req = client._open.call_args.args[0]
        url = urlsplit(req.full_url)
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "api.mymemory.translated.net", "/get"))
        self.assertEqual(parse_qs(url.query), {"q": ["Hello & welcome!"], "langpair": ["en|zh-CN"]})
        self.assertFalse(req.has_header("Authorization"))
        self.assertEqual(result[0].translations["zh"], "欢迎 & 你好")
        self.assertEqual(result[1], cues[1])

    def test_utf8_limits_keep_words_and_multibyte_text_intact(self):
        text = "🚀中文。Hello world " * 155 + "你好" * 400
        chunks = list(_segments(text))
        self.assertEqual("".join(chunks), text)
        self.assertTrue(all(0 < len(part.encode()) <= 500 for part in chunks))

    def test_online_failure_is_redacted_and_never_persisted_as_a_translation(self):
        client = MyMemory("zh", "en")
        for response in [answer("sensitive", "429"), answer("MYMEMORY WARNING: sensitive"),
                         BytesIO(b'{"quotaFinished":true}'), HTTPError("private", 429, "", {}, BytesIO()),
                         URLError("sensitive"), BytesIO(b"invalid"), answer("", 200)]:
            client._open = mock.Mock(side_effect=[response])
            with self.assertRaises(LanguageError) as caught:
                client.translate("secret")
            self.assertNotIn("sensitive", str(caught.exception))

    def test_translation_memory_is_separate_by_provider_and_source(self):
        cues = [Cue(0, 1000, "hello")]
        with TemporaryDirectory() as d:
            memory = TranslationMemory(Path(d) / "mem.db")
            memory.put("hello", "zh", "旧的大模型结果")
            for source in ["en", "de"]:
                provider = MyMemory(source, "zh")
                provider._open = mock.Mock(return_value=answer("你好"))
                for _ in range(2):
                    result = run_language(cues, provider=provider, mode="translate", language="zh", memory=memory)
                    self.assertEqual(result[0].translations["zh"], "你好")
                provider._open.assert_called_once()

    def test_online_retry_only_requests_missing_cues_after_quota(self):
        with TemporaryDirectory() as d, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
            path = Path(d) / "subtitle.db"
            cues = [Cue(0, 1000, "hello"), Cue(1000, 2000, "second"), Cue(2000, 3000, "lock", locked=True)]
            project.create(path, cues, [], "test")
            args = ["language", str(path), "translate", "--provider", "online", "--lang", "zh",
                    "--source", "en", "--resume"]
            with mock.patch.object(MyMemory, "translate", side_effect=["你好", LanguageError("额度不足")]):
                self.assertEqual(cli.main(args), 1)
                self.assertIn("额度不足", err.getvalue())
            with mock.patch.object(MyMemory, "translate", return_value="第二") as retry:
                self.assertEqual(cli.main(args), 0)
                retry.assert_called_once_with("second")
            with closing(project.connect(path)) as db:
                _, saved, _ = project.read(db)
            self.assertEqual([c.translations for c in saved], [{"zh": "你好"}, {"zh": "第二"}, {}])
            self.assertEqual([c.source for c in saved], [c.source for c in cues])

    def test_offline_missing_and_wrong_directions_do_not_contact_a_service(self):
        with TemporaryDirectory() as d, mock.patch("urllib.request.OpenerDirector.open") as fetch:
            with self.assertRaisesRegex(LanguageError, "中英"):
                Offline("fr", "zh", d)
            with self.assertRaisesRegex(LanguageError, "相同"):
                translator("online", "zh", "zh", [], d)
            offline = Offline("zh", "en", d)
            with self.assertRaisesRegex(LanguageError, "离线翻译"):
                offline.translate("你好")
            fetch.assert_not_called()

    @skipUnless(os.getenv("CAPTION_TEST_TRANSLATION_DIR"), "provide two Argos 1.9 translation packages")
    def test_real_models_in_both_directions_without_network(self):
        root = Path(os.environ["CAPTION_TEST_TRANSLATION_DIR"])
        for original, lang, fragment in [("This is a video about machine learning.", "zh", "机器学习"),
                                         ("这是一段关于机器学习的视频。", "en", "machine learning")]:
            cues = [Cue(100, 950, original)]
            with mock.patch("socket.create_connection", side_effect=AssertionError("network")):
                provider = translator("offline", None, lang, cues, root)
                output = run_language(cues, provider=provider, mode="translate", language=lang)
            self.assertIn(fragment, output[0].translations[lang])
            self.assertNotIn("▁", output[0].translations[lang])
            self.assertEqual(output[0].source, original)
        with TemporaryDirectory() as d:
            (Path(d) / PACKS["en_zh"]["entry"]).write_bytes(b"corrupt")
            with self.assertRaisesRegex(LanguageError, "校验失败"):
                Offline("en", "zh", d).translate("Hello")
