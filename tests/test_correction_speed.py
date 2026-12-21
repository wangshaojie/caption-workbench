from collections import Counter
from io import BytesIO
import json
from threading import Barrier, Event, Lock, get_ident
from unittest import TestCase
from urllib.error import HTTPError

from caption_workbench.language_work import (
    InvalidSubtitleReply, LanguageCancelled, LanguageError, Provider, run_language,
)
from caption_workbench.optimization import suggest
from caption_workbench.subtitles import Cue


def cues(n):
    return [Cue(i * 1000, i * 1000 + 900, f"原文{i}", id=str(i)) for i in range(n)]


def service(handle, model="MiniMax-M3.1-Flash"):
    provider = Provider("http://localhost/v1", model, timeout=120)

    def respond(req, timeout):
        chat = json.loads(req.data)
        payload = json.loads(chat["messages"][1]["content"])
        reply = handle(chat, payload)
        if reply is None:
            # The response order is deliberately different from the source.
            reply = json.dumps({"items": [{"id": item["id"], "text": item["source"] + "。"}
                                          for item in reversed(payload["items"])]})
        return BytesIO(json.dumps({"choices": [{"message": {"content": reply}}]}).encode())

    provider._open = respond
    return provider


class CorrectionSpeedTests(TestCase):
    def test_three_concurrent_batches_return_out_of_order_but_keep_ids_and_timing(self):
        barrier = Barrier(3, timeout=5)
        first_completed = Event()
        owner = get_ident()
        progress, calls, finished = [], [], []

        def respond(chat, payload):
            self.assertEqual(chat["reasoning_effort"], "low")
            items = payload["items"]
            start = int(items[0]["id"])
            calls.append((start, len(items)))
            if start < 30:
                barrier.wait()
                if start != 20:
                    self.assertTrue(first_completed.wait(5))

        def accept(batch):
            self.assertEqual(get_ident(), owner)
            finished.append(batch[0].id)
            first_completed.set()

        original = cues(37)
        output = run_language(original, provider=service(respond), mode="correct", on_batch=accept,
                              on_progress=lambda n, total: progress.append((n, total)))
        self.assertEqual(sorted(calls), [(0, 10), (10, 10), (20, 10), (30, 7)])
        self.assertEqual(finished[0], "20")
        self.assertEqual(progress, sorted(set(progress)))
        self.assertEqual((progress[0], progress[-1]), ((0, 37), (37, 37)))
        self.assertEqual([c.source for c in output], [f"原文{i}。" for i in range(37)])
        self.assertEqual([(c.start_ms, c.end_ms) for c in original], [(c.start_ms, c.end_ms) for c in output])
        self.assertEqual(original, cues(37))

    def test_shared_context_deduplicates_locked_lines_and_limits_sparse_selections(self):
        seen = []
        original = cues(17)
        original[3].locked = True
        run_language(original, provider=service(lambda chat, payload: seen.append(payload)),
                     mode="correct", cue_ids={"2", "3", "4", "5", "14"})
        request, = seen
        self.assertEqual([item["id"] for item in request["items"]], ["2", "4", "5", "14"])
        self.assertTrue(all("before" not in item and "after" not in item for item in request["items"]))
        ctx = request["context"]
        self.assertEqual([c["source"] for c in ctx["before"]], ["原文0", "原文1"])
        self.assertEqual([c["source"] for c in ctx["after"]], ["原文15", "原文16"])
        self.assertEqual([gap["after_id"] for gap in ctx["gaps"]], ["2", "5"])
        self.assertEqual([c["source"] for gap in ctx["gaps"] for c in gap["lines"]],
                         ["原文3", "原文6", "原文7", "原文12", "原文13"])

    def test_single_preview_preserves_topic_terminology_and_risk_checks(self):
        def respond(chat, payload):
            self.assertEqual(payload["reference"], {"topic": "测试", "names": ["MiniMax"]})
            self.assertEqual(payload["items"][0]["terminology"], {"MiniMax": "MiniMax"})
            self.assertEqual([c["source"] for c in payload["context"]["after"]], ["原文2", "原文3"])
            return '{"items":[{"id":"1","text":"MiniMax 价格 20 元"}]}'

        original = cues(5)
        original[1].source = "迷你 价格 10 元"
        edits = suggest(original, provider=service(respond), only="1", topic="测试", terms={"迷你":"MiniMax"})
        self.assertEqual(edits[0]["warning"], "数字有变化")
        self.assertEqual(original[1].source, "迷你 价格 10 元")

    def test_timeouts_and_malformed_batch_recover_without_replaying_successes(self):
        reduced = Event()
        lock = Lock()
        processed, sizes, retries = [], [], []

        def respond(chat, payload):
            ids = [int(item["id"]) for item in payload["items"]]
            if ids[0] == 0 and len(ids) == 10:
                raise TimeoutError()
            if ids[0] == 0 and len(ids) == 5:
                return '{"items":['
            if ids[0] in {10, 20}:
                self.assertTrue(reduced.wait(5))
            with lock:
                processed.extend(ids)
                if ids[0] >= 30:
                    sizes.append(len(ids))

        def resize(done, total, size):
            retries.append(size)
            if size == 2:
                reduced.set()

        output = suggest(cues(160), provider=service(respond), on_resize=resize)
        self.assertEqual(retries, [5, 2])
        self.assertEqual(Counter(processed), Counter(range(160)))
        self.assertEqual([e["id"] for e in output], [str(i) for i in range(160)])
        self.assertTrue({4, 8, 10}.issubset(sizes), sizes)

    def test_cancel_with_three_in_flight_never_starts_a_fourth_or_applies_work(self):
        stop = Event()
        barrier = Barrier(3, action=stop.set, timeout=5)
        calls, batches = [], []

        def respond(chat, payload):
            calls.append(payload)
            barrier.wait()

        with self.assertRaises(LanguageCancelled):
            run_language(cues(70), provider=service(respond), mode="correct", should_cancel=stop.is_set,
                         on_batch=batches.append)
        self.assertEqual(len(calls), 3)
        self.assertFalse(batches)

    def test_terminal_failures_have_bounded_requests(self):
        calls = []

        def invalid(chat, payload):
            calls.append(payload)
            return '{"items":[{"id":"other","text":"bad"}]}'

        with self.assertRaisesRegex(LanguageError, "第 1 条"):
            suggest(cues(1), provider=service(invalid))
        self.assertEqual(len(calls), 2)
        calls.clear()

        def fatal(chat, payload):
            calls.append(payload)
            raise LanguageError("余额不足")

        with self.assertRaisesRegex(LanguageError, "余额不足"):
            suggest(cues(100), provider=service(fatal))
        self.assertLessEqual(len(calls), 6)

    def test_one_unusable_reply_keeps_original_and_continues_other_cues(self):
        calls = []

        def respond(chat, payload):
            ids = [item["id"] for item in payload["items"]]
            calls.append(ids)
            return json.dumps({"items": [
                {"id": item["id"], "text": "" if item["id"] == "0" else item["source"] + "。"}
                for item in payload["items"]
            ]})

        original = cues(12)
        partial = []
        edits = suggest(original, provider=service(respond, "custom"), speed="stable",
                        on_partial=partial.append)
        self.assertEqual([e["id"] for e in edits], [str(i) for i in range(1, 12)])
        self.assertEqual(len(partial), 1)
        self.assertEqual((partial[0]["completed"], partial[0]["total"]), (11, 12))
        self.assertIn("第 1 条", partial[0]["reason"])
        self.assertIn("无效字幕文本", partial[0]["reason"])
        # One 6-cue batch, one 3-cue batch, one single attempt and one single retry.
        self.assertEqual(sum(1 for ids in calls if "0" in ids), 4)
        self.assertEqual(original, cues(12))

    def test_all_speeds_use_shared_context_and_bounded_parallelism_for_custom_models(self):
        for speed, workers, size in [("stable", 1, 6), ("balanced", 6, 10), ("fast", 8, 15)]:
            with self.subTest(speed=speed):
                barrier = Barrier(workers, timeout=5)
                calls = []

                def respond(chat, payload):
                    self.assertNotIn("reasoning_effort", chat)
                    self.assertIn("context", payload)
                    self.assertNotIn("before", payload["items"][0])
                    calls.append(len(payload["items"]))
                    if len(payload["items"]) == size:
                        barrier.wait()

                suggest(cues(workers * size + 1), provider=service(respond, "custom"), speed=speed)
                self.assertEqual(sorted(calls), [1] + [size] * workers)
        with self.assertRaisesRegex(LanguageError, "校正速度"):
            suggest(cues(1), provider=service(respond), speed="unknown")

    def test_translation_keeps_its_own_settings(self):
        sizes = []

        def respond(chat, payload):
            self.assertEqual(chat.get("reasoning_effort"), "low")
            self.assertIn("context", payload)
            self.assertNotIn("before", payload["items"][0])
            sizes.append(len(payload["items"]))

        run_language(cues(13), provider=service(respond), mode="translate", language="en", speed="stable")
        self.assertEqual(sizes, [6, 6, 1])
        for speed, size in [("stable", 6), ("balanced", 10), ("fast", 14)]:
            with self.subTest(speed=speed):
                sizes.clear()
                run_language(cues(13), provider=service(respond), mode="translate", language="en", speed=speed)
                self.assertEqual(sum(sizes), 13)
                self.assertTrue(all(count <= size for count in sizes))

    def test_translation_sends_several_batches_at_once(self):
        barrier = Barrier(4, timeout=10)
        calls = []

        def respond(chat, payload):
            calls.append(len(payload["items"]))
            barrier.wait()
            return None

        run_language(cues(40), provider=service(respond), mode="translate", language="en",
                     speed="balanced")
        self.assertEqual(sorted(calls), [10, 10, 10, 10])

    def test_translation_request_carries_one_shared_context(self):
        seen = []

        def respond(chat, payload):
            seen.append(payload)
            return None

        run_language(cues(12), provider=service(respond), mode="translate", language="en",
                     speed="stable")
        self.assertEqual(len(seen), 2)
        for payload in seen:
            self.assertNotIn("before", payload["items"][0])
            self.assertNotIn("after", payload["items"][0])
            self.assertIn("context", payload)
        self.assertEqual(len(seen[0]["items"]), 6)
        self.assertEqual(seen[0]["context"]["before"], [])
        self.assertEqual([line["source"] for line in seen[0]["context"]["after"]], ["原文6", "原文7"])

    def test_model_specific_effort_and_compatibility_fallback(self):
        for model in ("MiniMax-M3", "gpt-5.4-mini", "glm-4.7-flash"):
            suggest(cues(1), provider=service(lambda chat, _: self.assertNotIn("reasoning_effort", chat), model))
        for model in ("MiniMax-M3.1-Flash", "deepseek-flash", "gpt-5.5"):
            suggest(cues(1), provider=service(lambda chat, _: self.assertEqual(chat.get("reasoning_effort"), "low"), model))
        for model, status in (("MiniMax-M3.1-Flash", 422), ("MiniMax-M4", 400), ("gpt-5.5", 400)):
            attempts = []

            def respond(chat, payload):
                attempts.append(chat.get("reasoning_effort"))
                if "reasoning_effort" in chat:
                    raise HTTPError("http://localhost", status, "bad field", {},
                                    BytesIO(b'{"error":{"param":"reasoning_effort"}}'))

            suggest(cues(7), provider=service(respond, model), speed="stable")
            self.assertEqual(attempts, ["low", None, None])

    def test_rate_limit_reduces_parallelism_without_losing_or_duplicating_cues(self):
        limits, valid = [], []
        barrier = Barrier(3, timeout=5)
        backoff = Event()
        lock = Lock()
        active = peak = 0
        first = {0, 10, 20}

        def respond(chat, payload):
            nonlocal active, peak
            ids = [int(item["id"]) for item in payload["items"]]
            if ids[0] in first:
                first.remove(ids[0])
                barrier.wait()
                if ids[0] != 20:
                    raise HTTPError("http://localhost", 429, "slow", {"Retry-After": "1"}, BytesIO())
                self.assertTrue(backoff.wait(5))
            else:
                with lock:
                    active += 1
                    peak = max(active, peak)
                Event().wait(.02)
                with lock:
                    active -= 1
            valid.extend(ids)

        def throttle(done, total, workers):
            limits.append(workers)
            if not backoff.is_set():
                backoff.set()

        suggest(cues(60), provider=service(respond, "custom"), on_throttle=throttle)
        self.assertTrue(limits)
        self.assertTrue(all(count < 6 for count in limits), limits)
        self.assertLessEqual(peak, 6)
        self.assertEqual(sorted(valid), list(range(60)))

    def test_quota_and_cancellation_do_not_trigger_paid_retries(self):
        for detail in (b'{"error":{"code":"insufficient_quota"}}', b'{"error":{"code":"rate_limit"}}'):
            calls = []
            stop = Event()

            def respond(chat, payload):
                calls.append(payload)
                raise HTTPError("http://localhost", 429, "limited", {}, BytesIO(detail))

            with self.assertRaises(LanguageError) as caught:
                suggest(cues(7), provider=service(respond, "custom"), speed="stable",
                        should_cancel=stop.is_set, on_throttle=lambda *args: stop.set())
            self.assertEqual(len(calls), 1)
            if b"quota" in detail:
                self.assertIn("额度不足", str(caught.exception))
                self.assertFalse(stop.is_set())
            else:
                self.assertIsInstance(caught.exception, LanguageCancelled)
