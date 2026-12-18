from contextlib import closing, redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase, mock
from urllib.error import HTTPError, URLError

from caption_workbench import cli, project
from caption_workbench.language_work import LanguageCancelled, LanguageTimeout
from caption_workbench.optimization import suggest, apply_changes
from caption_workbench.subtitles import Cue


class OptimizationTests(TestCase):
    def test_slow_correction_shrinks_in_place_and_only_previews_unlocked_cues(self):
        requests = []

        def slow_service(req, timeout):
            self.assertEqual(timeout, 240)
            payload = json.loads(json.loads(req.data)["messages"][1]["content"])
            self.assertEqual(payload["reference"]["topic"], "示例")
            items = payload["items"]
            requests.append([item["id"] for item in items])
            if len(requests) == 2:
                raise URLError(TimeoutError("private"))
            if len(requests) == 3:
                raise HTTPError(req.full_url, 504, "gateway", {}, BytesIO())
            if items[0]["id"] == "6":
                self.assertEqual(payload["context"]["before"][-1], {"source": "第5句"})
            answer = {"items": [{"id": item["id"], "text": item["source"] + "。"} for item in items]}
            return BytesIO(json.dumps({"choices":[{"message":{"content":json.dumps(answer)}}]}).encode())

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.dict(os.environ, CAPTION_LLM_BASE_URL="http://localhost/v1", CAPTION_LLM_MODEL="demo"), \
                mock.patch("urllib.request.OpenerDirector.open", side_effect=slow_service), \
                mock.patch("sys.stdin", StringIO('{"topic":"示例","speed":"stable"}')), \
                redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            path = Path(folder) / "sample.db"
            original = [Cue(i*1000, i*1000+900, f"第{i}句", id=str(i), locked=i == 12) for i in range(13)]
            revision = project.create(path, original, [], "test")
            self.assertEqual(cli.main(["optimize", str(path), "--ai"]), 0, err.getvalue())
            self.assertEqual([len(ids) for ids in requests], [6, 6, 3, 1, 1, 1, 2, 1])
            self.assertEqual(requests[0] + [cid for ids in requests[3:] for cid in ids], [str(i) for i in range(12)])
            self.assertEqual(err.getvalue().splitlines()[:4], ["0/12", "6/12", "6/12 batch=3", "6/12 batch=1"])
            self.assertEqual(err.getvalue().splitlines()[-1], "12/12")
            self.assertEqual(len(json.loads(out.getvalue())["changes"]), 12)
            with closing(project.connect(path)) as db:
                self.assertEqual(project.read(db)[:2], (revision, original))

    def test_correction_cancel_and_single_timeout_never_repeat_the_request(self):
        cues = [Cue(0, 900, "第一句", id="first"), Cue(900, 2000, "第二句", id="second")]
        service = mock.Mock(spec=["complete"])
        service.complete.side_effect = LanguageTimeout("超时")
        with self.assertRaises(LanguageCancelled):
            suggest(cues, provider=service, should_cancel=lambda: service.complete.called)
        self.assertEqual(service.complete.call_count, 1)
        with self.assertRaises(LanguageTimeout):
            suggest(cues, only="first", provider=service)
        self.assertEqual(service.complete.call_count, 2)
        self.assertEqual(cues[0].source, "第一句")

    def test_local_terms_pauses_and_repeats(self):
        cues = [Cue(0,900,"嗯，我们我们今天学习语音时别",id="a"),
                Cue(920,1800,"你听清楚了吗",id="b"), Cue(3000,4100,"非常非常好！",id="c"),
                Cue(4200,4500,"呃，不能改",locked=True,id="d")]
        edits = suggest(cues,terms={"时别":"识别"})
        self.assertEqual([(e["id"],e["text"]) for e in edits],
                         [("a","我们今天学习语音识别"),("b","你听清楚了吗？")])
        self.assertEqual(cues[0].source, "嗯，我们我们今天学习语音时别")
        self.assertEqual(suggest(cues,only="a",clean=False), [])

    def test_terms_respect_boundaries_and_do_not_cascade(self):
        cue = Cue(0,1000,"chair ai open ai")
        result = suggest([cue],terms={"ai":"AI","open ai":"OpenAI","OpenAI":"other"})
        self.assertEqual(result[0]["text"], "chair AI OpenAI")
        protected = suggest([Cue(0,1000,"定价三十元")],terms={"三十元":"四十元"})
        self.assertEqual(protected[0]["warning"],"数字有变化")

    def test_recognition_boundaries_and_chinese_greeting(self):
        cues = [Cue(0,4280,"大家好 这里是中文语音识别测试"),
                Cue(5100,7540,"欢迎使用字幕工作台"), Cue(7540,11480,"我们今天学习如何制作视频字幕")]
        self.assertEqual([edit["text"] for edit in suggest(cues)],
                         ["大家好，这里是中文语音识别测试。","欢迎使用字幕工作台。","我们今天学习如何制作视频字幕。"])

    def test_context_correction_risks_and_locked_cues(self):
        class Service:
            def complete(self, instructions, payload, **kwargs):
                self.request = payload
                self.instructions = instructions
                return json.dumps({"items":[{"id":"a","text":"运费是 35 元。"},
                                             {"id":"b","text":"可以退货。"}]})
        provider = Service()
        cues = [Cue(0,600,"运费是 15 元",id="a"),Cue(650,1200,"不可以退货",id="b"),
                Cue(1200,1800,"已锁定",id="c",locked=True)]
        edits = suggest(cues,provider=provider,topic="购物",terms={"顺丰":"顺丰"})
        self.assertEqual([e["warning"] for e in edits],["数字有变化","请复核否定含义"])
        self.assertEqual(provider.request["reference"],{"topic":"购物","names":["顺丰"]})
        self.assertEqual([i["id"] for i in provider.request["items"]],["a","b"])
        self.assertEqual(provider.request["context"]["after"],[{"source":"已锁定"}])
        self.assertNotIn("before", provider.request["items"][1])
        self.assertIn("homophones",provider.instructions)

    def test_apply_is_one_revision_preserves_times_and_can_be_restored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.db"
            original = [Cue(12,450,"时别",id="a",translations={"en":"ASR"}),
                        Cue(451,800,"锁定",id="b",locked=True), Cue(820,990,"待定",id="c")]
            first = project.create(path,original,[],"test")
            with closing(project.connect(path)) as db:
                with self.assertRaisesRegex(ValueError,"锁定"), db:
                    apply_changes(db,first,{"a":"错误","b":"错误"})
                with db:
                    result = apply_changes(db,first,{"a":"识别","c":"待定。"})
                revision, cues, _ = project.read(db)
                self.assertEqual((result["updated"],revision),(2,first+1))
                self.assertEqual((cues[0].start_ms,cues[0].end_ms,cues[0].source),(12,450,"识别"))
                self.assertEqual(cues[0].translations,original[0].translations)
                self.assertTrue(cues[0].review)
                self.assertEqual(cues[1],original[1])
                with self.assertRaisesRegex(ValueError,"工程已变更"), db:
                    apply_changes(db,first,{"a":"覆盖"})
                with db:
                    project.restore(db,first)
                self.assertEqual(project.read(db)[1],original)
