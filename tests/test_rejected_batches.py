from contextlib import closing, redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from urllib.error import HTTPError

from caption_workbench import cli, project
from caption_workbench.language_work import LanguageCancelled, Provider
from caption_workbench.optimization import suggest
from caption_workbench.subtitles import Cue


class RejectedBatchTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.db"
        self.requests = []
        self.translate = ["language", str(self.path), "translate", "--provider", "llm", "--lang", "zh", "--resume",
                       "--speed", "stable"]
        self.optimize = ["optimize", str(self.path), "--ai"]
        self.reject = lambda payload: None
        env = mock.patch.dict(os.environ, CAPTION_LLM_BASE_URL="http://localhost/v1",
                              CAPTION_LLM_MODEL="demo", CAPTION_LLM_API_KEY="")
        http = mock.patch("urllib.request.OpenerDirector.open", side_effect=self.service)
        for patch in (env, http):
            patch.start()
            self.addCleanup(patch.stop)

    def create(self, count=18, done=0):
        cues = [Cue(i*1000, i*1000+900, f"line {i}", id=str(i),
                    translations={"zh": f"原译{i}"} if i <= done else {}) for i in range(1, count+1)]
        project.create(self.path, cues, [], "test")
        return cues

    def read(self):
        with closing(project.connect(self.path)) as db:
            return project.read(db)[1]

    def service(self, req, timeout):
        payload = json.loads(json.loads(req.data)["messages"][1]["content"])
        self.requests.append([item["id"] for item in payload["items"]])
        if detail := self.reject(payload):
            body = detail if isinstance(detail, dict) else {"detail": detail}
            raise HTTPError(req.full_url, 422, "private", {}, BytesIO(json.dumps(body).encode()))
        items = [{"id": item["id"], "text": (item["source"].replace(" 2", " 9")
                  if payload["mode"] == "correct" else "译" + item["id"])} for item in payload["items"]]
        content = json.dumps({"items": items})
        return BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    def command(self, args, data=None, expected=0):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err, \
                mock.patch("sys.stdin", StringIO(json.dumps(data))):
            self.assertEqual(cli.main(args), expected, err.getvalue())
        self.assertNotIn("private", out.getvalue() + err.getvalue())
        return err.getvalue() if expected else json.loads(out.getvalue())

    def test_resume_after_42_isolates_rejected_line_and_its_context(self):
        cues = self.create(480, 42)

        def reject_line(payload):
            context = payload.get("context") or {}
            lines = list(payload["items"]) + list(context.get("before", [])) + list(context.get("after", []))
            for gap in context.get("gaps", []):
                lines += list(gap.get("lines", []))
            if any(line["source"] == "line 43" for line in lines):
                return "private"

        self.reject = reject_line
        err = self.command(self.translate, expected=1)
        self.assertIn("第 43 条", err)
        self.assertIn("HTTP 422", err)
        self.assertIn("437/438", err)
        self.assertNotIn("438/438", err)
        saved = self.read()
        self.assertEqual(saved[:43], cues[:43])
        self.assertTrue(all(c.translations["zh"] == "译" + c.id for c in saved[43:]))
        self.assertEqual([c.source for c in saved], [c.source for c in cues])
        self.requests.clear()
        self.reject = lambda p: None
        self.command(self.translate)
        self.assertEqual(self.requests, [["43"]])
        self.assertEqual(self.read()[42].translations["zh"], "译43")

    def test_partial_preview_preserves_unverified_spelling_and_flags_numbers(self):
        original = self.create(8)
        self.reject = lambda p: "private" if "4" in self.requests[-1] else None
        proposal = self.command(self.optimize, {"speed": "stable", "terms": {"line": "Line"}})
        self.assertEqual(self.read(), original)
        self.assertEqual(proposal["partial"]["completed"], 7)
        self.assertIn("第 4 条", proposal["partial"]["reason"])
        changes = {c["id"]: c["text"] for c in proposal["changes"] if not c["warning"]}
        self.assertEqual(set(changes), {"1", "3", "5", "6", "7", "8"})
        self.command(["optimize", str(self.path), "--apply"],
                     {"revision": proposal["revision"], "changes": changes})
        saved = self.read()
        self.assertEqual(saved[0].source, "Line 1")
        self.assertEqual(saved[1], original[1])
        self.assertEqual(saved[3], original[3])

    def test_validation_error_after_successful_batch_returns_partial_without_retry(self):
        self.create()
        detail = [{"msg": "Field required", "input": "private content filter"}]
        self.reject = lambda p: detail if len(self.requests) > 1 else None
        proposal = self.command(self.optimize, {"speed": "stable"})
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(proposal["partial"]["completed"], 6)
        self.assertIn("请求参数", proposal["partial"]["reason"])

    def test_user_stop_after_a_valid_batch_discards_partial_proposal(self):
        original = self.create()
        progress, partial = [], []
        with self.assertRaises(LanguageCancelled):
            suggest(original, provider=Provider("http://localhost/v1", "demo", timeout=120),
                    speed="stable", on_progress=lambda done, total: progress.append(done),
                    should_cancel=lambda: 6 in progress, on_partial=partial.append)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(partial, [])
        self.assertEqual(self.read(), original)

    def test_content_rejection_keeps_the_cue_and_names_its_line(self):
        original = self.create()
        self.reject = lambda p: "content_policy private"
        err = self.command(self.translate, expected=1)
        self.assertIn("拒绝处理", err)
        self.assertIn("第 1、2、3 条", err)
        self.assertLessEqual(len(self.requests), 8)
        saved = self.read()
        self.assertEqual([c.source for c in saved], [c.source for c in original])
        self.assertTrue(all(not c.translations.get("zh") for c in saved[:3]))

    def test_minimax_content_filter_body_translates_the_rest(self):
        cues = self.create(480, 42)
        body = {"type": "error", "error": {
            "type": "content_filter_error",
            "message": "input sensitive, the request was rejected by the content filter",
            "http_code": "422"}, "request_id": "abc"}

        def reject_line(payload):
            context = payload.get("context") or {}
            lines = list(payload["items"]) + list(context.get("before", [])) + list(context.get("after", []))
            for gap in context.get("gaps", []):
                lines += list(gap.get("lines", []))
            if any(line["source"] == "line 43" for line in lines):
                return body

        self.reject = reject_line
        err = self.command(self.translate, expected=1)
        self.assertIn("拒绝处理本批内容", err)
        self.assertIn("第 43 条", err)
        self.assertIn("437/438", err)
        saved = self.read()
        self.assertEqual(saved[:43], cues[:43])
        self.assertFalse(saved[42].translations.get("zh"))
        self.assertTrue(all(c.translations["zh"] == "译" + c.id for c in saved[43:]))
        self.assertEqual([c.source for c in saved], [c.source for c in cues])

    def test_length_limit_recovers(self):
        self.create()
        self.reject = lambda p: "context_length_exceeded" if len(p["items"]) > 3 else None
        self.command(self.translate)
        self.assertTrue(all(c.translations["zh"] == "译" + c.id for c in self.read()))

    def test_persistent_generic_error_stops_early(self):
        original = self.create(480)
        self.reject = lambda p: "private"
        self.assertIn("第 1、2、3 条", self.command(self.translate, expected=1))
        self.assertLessEqual(len(self.requests), 8)
        self.assertEqual(self.read(), original)
