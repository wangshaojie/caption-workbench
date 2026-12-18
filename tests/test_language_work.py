from __future__ import annotations

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from caption_workbench.language_work import (
    BatchRejected, LanguageCancelled, LanguageError, Provider, TranslationMemory,
    load_glossary, run_language, segment_words,
)
from caption_workbench.subtitles import Cue


class Fake:
    def __init__(self, transform=None):
        self.calls = []
        self.transform = transform or (lambda c: "Translated " + c["source"])

    def complete(self, instructions, payload, **kwargs):
        self.calls.append((instructions, payload))
        return json.dumps({"items": [{"id": c["id"], "text": self.transform(c)} for c in payload["items"]]})


class LanguageTests(unittest.TestCase):
    def test_model_json_accepts_one_complete_object_but_never_merges_or_guesses(self):
        good = '{"items":[{"id":"a","text":"a {quote}"}]}'
        for bad in [good + good, '[' + good + ']', good + '{', '<think>' + good,
                    '{"items":[],"items":[{"id":"a","text":"duplicate"}]}',
                    '{"items":[{"id":"a","text":"one"},{"id":"a","text":"two"}]}',
                    '{"items":[{"id":"a","text":"\\ud800"}]}']:
            with self.subTest(reply=bad):
                provider = Fake()
                with patch.object(provider, "complete", return_value=bad) as call, \
                        self.assertRaises(LanguageError):
                    run_language(self.cues, provider=provider, mode="translate", language="en", cue_ids=["a"])
                self.assertEqual(call.call_count, 2)
        with patch.object(Fake, "complete", side_effect=["unfinished", "\ufeff\n\x60\x60\x60json\n"+good+"\n\x60\x60\x60"]) as call:
            result = run_language(self.cues, provider=Fake(), mode="translate", language="en", cue_ids=["a"])
            self.assertEqual(result[0].translations["en"], "a {quote}")
            self.assertEqual(call.call_count, 2)

    def test_split_on_truncation_but_never_on_unauthorized_or_quota(self):
        provider = Provider("http://localhost/v1", "test")
        for status in (401, 402):
            error = HTTPError(provider.endpoint, status, "private", {}, io.BytesIO())
            with patch.object(provider, "_open", side_effect=error) as call, self.assertRaises(LanguageError):
                run_language(self.cues, provider=provider, mode="translate", language="en")
            call.assert_called_once()
        def reply(cid):
            item = {"id":cid, "text":"complete"}
            return io.BytesIO(json.dumps({"choices":[{"message":{"content":json.dumps({"items":[item]})}}]}).encode())
        cutoff = io.BytesIO(b'{"choices":[{"finish_reason":"length","message":{"content":""}}]}')
        with patch.object(provider, "_open", side_effect=[cutoff, reply("a"), reply("c")]):
            result = run_language(self.cues, provider=provider, mode="translate", language="en")
        self.assertEqual([c.translations.get("en") for c in result], ["complete", None, "complete"])

    def setUp(self):
        self.cues = [
            Cue(100, 850, "甲，过汾河", id="a"),
            Cue(850, 1100, "乙", id="b", locked=True),
            Cue(1200, 1500, "丙", id="c", translations={"en": "First translation"}),
        ]

    def test_changes_only_selected_and_unlocked_with_context(self):
        fake = Fake()
        batches = []
        progress = []
        output = run_language(
            self.cues, provider=fake, mode="translate", language="en", cue_ids=["a", "b"],
            on_batch=batches.append, on_progress=lambda i, n: progress.append((i, n)),
        )
        self.assertEqual(output[0].translations["en"], "Translated 甲，过汾河")
        self.assertEqual(self.cues[0].translations, {})
        self.assertEqual(output[1:], self.cues[1:])
        self.assertEqual([(x.id, x.start_ms, x.end_ms) for x in output],
                         [(x.id, x.start_ms, x.end_ms) for x in self.cues])
        item = fake.calls[0][1]["items"][0]
        self.assertNotIn("before", item)
        self.assertNotIn("after", item)
        self.assertEqual(fake.calls[0][1]["context"]["after"], [{"source": "乙"}, {"source": "丙"}])
        self.assertEqual([[c.id for c in batch] for batch in batches], [["a"]])
        self.assertEqual(progress, [(0, 1), (1, 1)])

    def test_separate_correct_translate_and_dub(self):
        english = run_language(self.cues, provider=Fake(), mode="dub", language="en", cue_ids=["c"])
        self.assertEqual(english[2].translations["en"], "First translation")
        self.assertEqual(english[2].dubbing["en"], "Translated 丙")
        self.assertEqual(self.cues[2].dubbing, {})
        revised = run_language(english, provider=Fake(lambda c: "定稿"), mode="correct", cue_ids=["c"])
        self.assertEqual(revised[2].source, "定稿")
        self.assertEqual(revised[2].translations["en"], "First translation")
        self.assertEqual(revised[2].dubbing["en"], "Translated 丙")
        self.assertIn("复核", revised[2].review)

    def test_translation_memory_reuse_and_glossary_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = TranslationMemory(Path(tmp)/"translation.sqlite")
            fake = Fake(lambda i: "Across the Fen River")
            args = dict(mode="translate", language="en", memory=memory, cue_ids=["a"])
            run_language(self.cues, provider=fake, glossary={"汾河": "Fen River"}, **args)
            def on_call(*_):
                self.fail("Expected translation memory hit, not network")
            hit = run_language(self.cues, provider=Fake(on_call), glossary={"汾河": "Fen River"}, **args)
            self.assertEqual(hit[0].translations["en"], "Across the Fen River")
            changed = Fake(lambda i: "Across the Fen He")
            run_language(self.cues, provider=changed, glossary={"汾河": "Fen He"}, **args)
            self.assertEqual(len(changed.calls), 1)

    def test_missing_glossary_term_and_bad_id_not_saved(self):
        batches = []
        kwargs = dict(mode="translate", language="en", cue_ids=["a"], on_batch=batches.append)
        with self.assertRaisesRegex(LanguageError, "术语"):
            run_language(self.cues, provider=Fake(), glossary={"汾河": "Fen River"}, **kwargs)
        fake = Fake()
        fake.complete = lambda *args, **kwargs: '{"items":[{"id":"other","text":"wrong"}]}'
        with self.assertRaisesRegex(LanguageError, "ID"):
            run_language(self.cues, provider=fake, **kwargs)
        self.assertEqual(batches, [])

    def test_cancel_preserves_only_completed_batch(self):
        batches = []
        with self.assertRaises(LanguageCancelled):
            run_language(self.cues, provider=Fake(), mode="translate", language="en",
                         batch_size=1, on_batch=batches.append, should_cancel=lambda: bool(batches))
        self.assertEqual([[c.id for c in batch] for batch in batches], [["a"]])

    def test_resume_completed_batch_via_translation_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = TranslationMemory(Path(tmp)/"tm.sqlite")
            fake = Fake()
            progress = []
            args = dict(provider=fake, mode="translate", language="en", batch_size=1, memory=memory,
                        speed="stable")
            with self.assertRaises(LanguageCancelled):
                run_language(self.cues, **args, on_progress=lambda i,n: progress.append(i),
                             should_cancel=lambda: 1 in progress)
            self.assertEqual(len(fake.calls), 1)
            output = run_language(self.cues, **args)
            self.assertEqual([call[1]["items"][0]["id"] for call in fake.calls], ["a", "c"])
            self.assertIn("en", output[0].translations)

    def test_segment_words_obeys_pause_punctuation_and_boundaries(self):
        words = [{"text":t,"start_ms":a,"end_ms":b} for t,a,b in
                 [("汾河",100,350), ("穿城",350,700), ("。",700,750),
                  ("Hello",750,1000), ("world",1000,1250), ("again",2500,2700)]]
        got = segment_words(words)
        self.assertEqual([(c.source,c.start_ms,c.end_ms) for c in got],
                         [("汾河穿城。",100,750),("Hello world",750,1250),("again",2500,2700)])
        self.assertEqual(len(segment_words(words[:2], max_chars=2)),2)

    def test_segment_keeps_numeric_decimal_and_warns_about_short_duration(self):
        words = [{"text":t,"start_ms":a,"end_ms":b} for t,a,b in
                 [("3",100,160), (".",160,170), ("14",170,210), ("。",210,250)]]
        cue, = segment_words(words, max_chars=1, min_duration_ms=350)
        self.assertEqual((cue.source,cue.start_ms,cue.end_ms), ("3.14。",100,250))
        self.assertIn("350 ms", cue.review)

    def test_segment_honors_decoder_sentence_start_before_length_limit(self):
        words = [dict(text=t,start_ms=a,end_ms=b) for t,a,b in [
            ("欢迎使用字幕工作台",5100,7540),("我们今天学习如何",7540,9980),("制作视频字幕",9980,11480)]]
        self.assertEqual([c.source for c in segment_words(words,segment_starts={7540})],
                         ["欢迎使用字幕工作台","我们今天学习如何制作视频字幕"])

    def test_load_glossary_csv_and_duplicate_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            glossary = Path(tmp)/"test.csv"
            glossary.write_text("source,target\n汾河,Fen River\n", encoding="utf-8")
            self.assertEqual(load_glossary(glossary), {"汾河":"Fen River"})
            glossary = Path(tmp)/"test.json"
            glossary.write_text('{"a":"one","a":"two"}', encoding="utf-8")
            with self.assertRaises(LanguageError):
                load_glossary(glossary)


class ProviderTests(unittest.TestCase):
    def test_full_endpoint_and_local_base(self):
        a = Provider("https://api.example.org/v1/chat/completions/", "model")
        b = Provider("http://127.0.0.1:9000/v1", "model")
        self.assertEqual(a.endpoint, "https://api.example.org/v1/chat/completions")
        self.assertEqual(b.endpoint, "http://127.0.0.1:9000/v1/chat/completions")
        with self.assertRaises(LanguageError):
            Provider("http://api.example.org/v1", "model")

    def test_backoff_retry_with_no_secret_exposed(self):
        p = Provider("https://api.example.org/v1", "test", retries=1)
        requests = []
        def mock_open(req, **kwargs):
            requests.append(req)
            if len(requests) == 1:
                raise HTTPError(req.full_url, 429, "server error includes secrets", {}, io.BytesIO())
            value = {"choices":[{"message":{"content":'{"items":[]}'}}]}
            return io.BytesIO(json.dumps(value).encode())
        p._open = mock_open
        with patch.dict(os.environ, {"CAPTION_LLM_API_KEY": "test-key"}):
            self.assertEqual(p.complete("instrument", {}), '{"items":[]}')
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0].get_header("Authorization"), "Bearer test-key")
        self.assertEqual(json.loads(requests[0].data)["model"], "test")

    def test_does_not_read_remote_error_body(self):
        p = Provider("http://localhost:8080/v1", "test", retries=0)
        def mock_open(req, **kwargs):
            raise HTTPError(req.full_url, 401, "sensitive", {}, io.BytesIO(b"secret"))
        p._open = mock_open
        with self.assertRaisesRegex(LanguageError, r"^语言服务请求失败（HTTP 401）$"):
            p.complete("test", {})

    def test_billing_errors_are_redacted_and_not_retried(self):
        provider = Provider("http://localhost:8080/v1", "test", retries=2)
        for status, detail in [
            (429, {"code": "insufficient_quota"}), (429, {"type": "insufficient_user_quota"}),
            (403, {"message": "用户额度不足"}), (402, {}), (400, {"code": "insufficient_balance"}),
        ]:
            with self.subTest(status=status, detail=detail):
                body = json.dumps({"error": {**detail, "detail": "private data"}}).encode()
                error = HTTPError(provider.endpoint, status, "sensitive", {}, io.BytesIO(body))
                with patch.object(provider, "_open", side_effect=error) as request:
                    with self.assertRaisesRegex(LanguageError, "余额或额度不足") as caught:
                        provider.complete("test", {})
                    request.assert_called_once()
                    self.assertNotIn("private data", str(caught.exception))
                    self.assertIn(f"HTTP {status}", str(caught.exception))

    def test_throttling_is_distinct_from_billing(self):
        provider = Provider("http://localhost:8080/v1", "test", retries=0)
        for body, message in [(b'{"error":{"code":"rate_limit_exceeded"}}', "请求过于频繁"),
                              (b"unrelated message", "语言服务请求失败")]:
            error = HTTPError(provider.endpoint, 429, "private", {}, io.BytesIO(body))
            with patch.object(provider, "_open", side_effect=error):
                with self.assertRaisesRegex(LanguageError, message) as caught:
                    provider.complete("test", {})
                self.assertNotIn("额度不足", str(caught.exception))

    def test_error_in_success_response_and_timeout(self):
        provider = Provider("http://localhost:8080/v1", "test", retries=0)
        provider._open = lambda *args, **kw: io.BytesIO(b'{"error":{"code":"insufficient_quota"}}')
        with self.assertRaisesRegex(LanguageError, "余额或额度不足"):
            provider.complete("test", {})
        with patch.object(provider, "_open", side_effect=TimeoutError()):
            with self.assertRaisesRegex(LanguageError, "响应超时"):
                provider.complete("test", {})

    def test_base_resp_business_error_is_classified_without_the_provider_text(self):
        provider = Provider("http://localhost:8080/v1", "test", retries=0)
        cases = [(1026, BatchRejected, "涉敏"), (1027, BatchRejected, "涉敏"),
                 (1039, BatchRejected, "长度限制"), (1008, LanguageError, "余额或额度不足"),
                 (1004, LanguageError, "API 密钥无效"), (2013, LanguageError, "请求参数")]
        for code, kind, message in cases:
            with self.subTest(code=code):
                body = json.dumps({"base_resp": {"status_code": code, "status_msg": "private text"},
                                   "choices": []}).encode()
                provider._open = lambda *args, **kw: io.BytesIO(body)
                with self.assertRaises(kind) as caught:
                    provider.complete("test", {})
                self.assertIn(message, str(caught.exception))
                self.assertNotIn("private text", str(caught.exception))

    def test_base_resp_transient_error_is_retried_and_successful_status_is_ignored(self):
        provider = Provider("http://localhost:8080/v1", "test", retries=1)
        failing = json.dumps({"base_resp": {"status_code": 1000, "status_msg": "private text"},
                              "choices": []}).encode()
        good = json.dumps({"base_resp": {"status_code": 0, "status_msg": ""},
                           "choices": [{"message": {"content": '{"items":[]}'}}]}).encode()
        calls = []

        def mock_open(req, **kwargs):
            calls.append(req)
            return io.BytesIO(failing if len(calls) == 1 else good)

        provider._open = mock_open
        with patch.dict(os.environ, {"CAPTION_LLM_API_KEY": "test-key"}):
            self.assertEqual(provider.complete("test", {}), '{"items":[]}')
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
