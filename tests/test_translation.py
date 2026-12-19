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
    def test_llm_resume_480_cues_skips_prior_work_and_retries_only_unvalidated_items(self):
        requests = []

        def service(req, timeout):
            self.assertEqual(timeout, 240)
            payload = json.loads(json.loads(req.data)["messages"][1]["content"])
            ids = [item["id"] for item in payload["items"]]
            requests.append(ids)
            items = [{"id": cid, "text": f"译文{cid}"} for cid in reversed(ids)]
            content = json.dumps({"items": items}, ensure_ascii=False)
            if len(requests) == 2:
                content = content[:-4]
            elif len(requests) == 3:
                content = "<think>checking {a}...</think>\n以下为译文\n~~~json\n" + content + "\n~~~"
            return BytesIO(json.dumps({"choices":[{"message":{"content":content}}]}).encode())

        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err, \
                mock.patch.dict(os.environ, CAPTION_LLM_BASE_URL="http://localhost/v1", CAPTION_LLM_MODEL="demo"), \
                mock.patch("urllib.request.OpenerDirector.open", side_effect=service):
            path = Path(folder) / "sample.db"
            cues = [Cue(i*1000, i*1000+900, f"line {i}", id=str(i),
                        translations={"zh": f"原有译文{i}"} if i < 12 else {}) for i in range(480)]
            project.create(path, cues, [], "test")
            args = ["language", str(path), "translate", "--provider", "llm", "--lang", "zh", "--resume",
                    "--speed", "stable"]
            self.assertEqual(cli.main(args), 0, err.getvalue())
            self.assertEqual([len(r) for r in requests[:3]], [6, 6, 3])
            self.assertEqual(requests[1][:3], requests[2])
            completed = [cid for i, batch in enumerate(requests) if i != 1 for cid in batch]
            self.assertEqual(completed, [str(i) for i in range(12, 480)])
            self.assertIn("6/468 batch=3", err.getvalue())
            self.assertEqual(err.getvalue().splitlines()[-1], "468/468")
            with closing(project.connect(path)) as db:
                _, saved, _ = project.read(db)
            self.assertEqual([c.source for c in saved], [c.source for c in cues])
            self.assertEqual(saved[:12], cues[:12])
            self.assertTrue(all(c.translations["zh"] == "译文" + c.id for c in saved[12:]))

    def test_invalid_single_reply_stops_with_prior_translations_saved_and_resumable(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err, \
                mock.patch.dict(os.environ, CAPTION_LLM_BASE_URL="http://localhost/v1", CAPTION_LLM_MODEL="demo"):
            path = Path(folder) / "sample.db"
            cues = [Cue(i*1000, i*1000+900, f"line {i}", id=str(i)) for i in range(7)]
            project.create(path, cues, [], "test")
            args = ["language", str(path), "translate", "--provider", "llm", "--lang", "zh", "--resume",
                    "--speed", "stable"]
            valid = json.dumps({"items":[{"id":c.id, "text":"已完成"} for c in cues[:6]]})
            with mock.patch("caption_workbench.language_work.Provider.complete",
                            side_effect=[valid, "bad reply", "secret text"]) as calls:
                self.assertEqual(cli.main(args), 1)
                self.assertEqual(calls.call_count, 3)
                self.assertIn("合法 JSON", err.getvalue())
                self.assertNotIn("secret text", err.getvalue())
            with closing(project.connect(path)) as db:
                _, saved, _ = project.read(db)
            self.assertTrue(all(c.translations == {"zh":"已完成"} for c in saved[:6]))
            self.assertEqual(saved[6].translations, {})
            with mock.patch("caption_workbench.language_work.Provider.complete",
                            return_value='{"items":[{"id":"6","text":"最后一句"}]}') as retry:
                self.assertEqual(cli.main(args), 0)
                retry.assert_called_once()
                self.assertEqual([item["id"] for item in retry.call_args.args[1]["items"]], ["6"])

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

    def test_optional_email_raises_quota_and_sends_only_email_as_extra_parameter(self):
        client = MyMemory("en", "zh", "  user@example.com ")
        self.assertEqual(client.email, "user@example.com")
        client._open = mock.Mock(return_value=answer("你好"))
        run_language([Cue(0, 1000, "Hello & welcome!", id="a")], provider=client,
                     mode="translate", language="zh")
        req = client._open.call_args.args[0]
        self.assertEqual(parse_qs(urlsplit(req.full_url).query), {
            "q": ["Hello & welcome!"], "langpair": ["en|zh-CN"], "de": ["user@example.com"]})
        self.assertFalse(req.has_header("Authorization"))
        for invalid in ["plain", "a@b", "a b@example.com", "a@@example.com", "x" * 250 + "@e.cn", 123]:
            with self.assertRaisesRegex(LanguageError, "邮箱格式"):
                MyMemory("en", "zh", invalid)
        with self.assertRaisesRegex(LanguageError, "邮箱格式"):
            translator("online", "en", "zh", [Cue(0, 1000, "Hello")], None, email="bad")

    def test_connection_check_and_language_cli_forward_mymemory_email(self):
        with TemporaryDirectory() as d, redirect_stdout(StringIO()) as output, \
                mock.patch("urllib.request.OpenerDirector.open", side_effect=lambda *a, **k: answer("你好")) as fetch:
            self.assertEqual(cli.main(["test-translation", "--provider", "online", "--lang", "zh",
                                       "--email", "user@example.com"]), 0)
            self.assertEqual(parse_qs(urlsplit(fetch.call_args.args[0].full_url).query)["de"],
                             ["user@example.com"])
            self.assertEqual(json.loads(output.getvalue())["translated"], "你好")
            path = Path(d) / "sample.db"
            project.create(path, [Cue(0, 1000, "Hello world", id="a")], [], "test")
            with redirect_stderr(StringIO()):
                self.assertEqual(cli.main(["language", str(path), "translate", "--provider", "online",
                                           "--lang", "zh", "--source", "en", "--email", "user@example.com"]), 0)
            self.assertEqual(parse_qs(urlsplit(fetch.call_args.args[0].full_url).query)["de"],
                             ["user@example.com"])
        with mock.patch("urllib.request.OpenerDirector.open") as fetch, redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main(["test-translation", "--provider", "online", "--lang", "zh",
                                       "--email", "not-an-email"]), 1)
            fetch.assert_not_called()
            self.assertIn("邮箱格式", json.loads(output.getvalue())["error"])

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
