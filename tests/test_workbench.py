import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from caption_workbench.alignment import align_lines
from caption_workbench.subtitles import Cue, check, parse_subtitles, render


class SubtitleTests(unittest.TestCase):
    def test_no_punctuation_preserves_timing_words_and_languages(self):
        cue = Cue(500, 2500, "「大家好！」\n……\n再见，朋友。", locked=True,
                  translations={"en": "Hi,there! Don’t stop.\n“No”—really?"})
        expected = "Hi there Dont stop\nNo really\n大家好\n再见 朋友"
        for kind in ("srt", "vtt"):
            output = render([cue], kind, "en", True, strip_punctuation=True)
            item, = parse_subtitles(output, kind)
            self.assertEqual((item.start_ms, item.end_ms, item.source), (500, 2500, expected))
        ass = render([cue], "ass", "en", True, style='{"source":{},"target":{}}', strip_punctuation=True)
        self.assertIn(r"0:00:00.50,0:00:02.50,Default,,0,0,0,,大家好\N再见 朋友", ass)
        self.assertIn(r"Translation,,0,0,0,,Hi there Dont stop\NNo really", ass)
        self.assertIn("Hi,there!", render([cue], "srt", "en", False))
        self.assertIn("再见，朋友。", cue.source)

    def test_no_punctuation_omits_empty_events_and_renumbers(self):
        cues = [Cue(0, 500, "……"), Cue(600, 900, "你好！", translations={"en":"?!"}),
                Cue(900, 1500, "……", translations={"en":"Hi!"})]
        srt = render(cues, "srt", "en", True, strip_punctuation=True)
        self.assertEqual(srt, "1\n00:00:00,600 --> 00:00:00,900\n你好\n\n2\n00:00:00,900 --> 00:00:01,500\nHi\n\n")
        ass = render(cues, "ass", "en", True, style='{"source":{},"target":{}}', strip_punctuation=True)
        self.assertEqual(ass.count("Dialogue: "), 2)
        with self.assertRaisesRegex(ValueError, "没有可导出"):
            render(cues[:1], "vtt", None, False, strip_punctuation=True)
        with self.assertRaisesRegex(ValueError, "缺少"):
            render([Cue(0, 500, "你好。")], "srt", "en", True, strip_punctuation=True)

    def test_srt_round_trip(self):
        srt = "\ufeff1\r\n00:00:00,500 --> 00:00:02,500\r\n太原\r\n汾河\r\n"
        cues = parse_subtitles(srt, "srt")
        self.assertEqual((cues[0].start_ms, cues[0].end_ms, cues[0].source), (500, 2500, "太原\n汾河"))
        self.assertEqual(parse_subtitles(render(cues, "srt", None, False), "srt")[0].source, "太原\n汾河")

    def test_vtt_notes_identifier_and_settings(self):
        text = "WEBVTT\n\nNOTE ignored\ncomment\n\nmy-id\n00:00.500 --> 00:02.500 align:center\nHello\n"
        cues = parse_subtitles(text, "vtt")
        self.assertEqual(len(cues), 1)
        self.assertEqual(parse_subtitles(render(cues, "vtt", None, False), "vtt")[0].end_ms, 2500)

    def test_srt_bad_timestamp(self):
        with self.assertRaises(ValueError):
            parse_subtitles("1\n00:00:90,000 --> 00:01:00,000\nhi", "srt")

    def test_ass_bilingual_and_timestamp(self):
        c = Cue(3661008, 3662001, r"原文{\pos(0,0)}", translations={"en": "English"})
        value = render([c], "ass", "en", True)
        self.assertIn(r"Dialogue: 0,1:01:01.00,1:01:02.01,Default,,0,0,0,,English\N原文｛＼pos(0,0)｝", value)

    def test_bilingual_styles_have_independent_text_and_formatting(self):
        cue = Cue(500, 2500, "原文\n第二行", translations={"en": "English\n" + r"{\pos(10,20)}"})
        style = dict(source=dict(font="SimHei", size=52),
                     target=dict(font="Arial", size=36, position="top", color="#ffdf00",
                                 margin=10, box=True, stroke="#123456", outline=6))
        result = render([cue], "ass", "en", True, style=json.dumps(style))
        self.assertIn("Style: Default,SimHei,52,&H00FFFFFF,", result)
        self.assertIn("Style: Translation,Arial,36,&H0000DFFF,&H000000FF,&H00563412,", result)
        self.assertIn(",3,6,0,8,64,64,108,1", result)
        self.assertIn(r"0:00:00.50,0:00:02.50,Translation,,0,0,0,,English\N｛＼pos(10,20)｝", result)
        self.assertIn(r"0:00:00.50,0:00:02.50,Default,,0,0,0,,原文\N第二行", result)
        self.assertEqual(result.count("Dialogue: "), 2)
        single = render([cue], "ass", "en", True, style=json.dumps(style["source"]))
        self.assertEqual(single.count("Dialogue: "), 1)
        self.assertIn(r"English\N｛＼pos(10,20)｝\N原文\N第二行", single)

    def test_bilingual_shared_position_stacks_translation_above_original(self):
        cue = Cue(0, 1000, "原文", translations={"en": "English"})
        for position in ("top", "center", "bottom"):
            options = dict(position=position)
            result = render([cue], "ass", "en", True, style=json.dumps(dict(source=options, target=options)))
            events = [line.split(",")[3] for line in result.splitlines() if line.startswith("Dialogue:")]
            self.assertEqual(events, ["Default", "Translation"] if position == "bottom" else ["Translation", "Default"])
            if position == "center":
                self.assertIn(",2,64,64,540,1", result)
                self.assertIn(",8,64,64,540,1", result)

    def test_bilingual_shared_position_can_stack_original_above_translation(self):
        cue = Cue(0, 1000, "原文", translations={"en": "English"})
        margins = dict(source=4, target=12)
        for position in ("top", "center", "bottom"):
            style = dict(source=dict(margin=margins["source"], position=position),
                         target=dict(margin=margins["target"], position=position), order="source-top")
            result = render([cue], "ass", "en", True, style=json.dumps(style))
            events = [line.split(",")[3] for line in result.splitlines() if line.startswith("Dialogue:")]
            self.assertEqual(events, ["Translation", "Default"] if position == "bottom" else ["Default", "Translation"])
            styles = {line.split(",")[0]: line for line in result.splitlines() if line.startswith("Style: ")}
            if position == "bottom":
                # Upper original reserves room for the lower translation.
                self.assertTrue(styles["Style: Default"].endswith(",2,64,64,130,1"))
                self.assertTrue(styles["Style: Translation"].endswith(",2,64,64,130,1"))
            elif position == "top":
                # Lower translation keeps its larger margin below the upper original.
                self.assertTrue(styles["Style: Default"].endswith(",8,64,64,43,1"))
                self.assertTrue(styles["Style: Translation"].endswith(",8,64,64,130,1"))
            else:
                # Original occupies the upper half, translation the lower half.
                self.assertTrue(styles["Style: Default"].endswith(",2,64,64,540,1"))
                self.assertTrue(styles["Style: Translation"].endswith(",8,64,64,540,1"))

    def test_bilingual_order_validation(self):
        cue = Cue(0, 1000, "原文", translations={"en": "English"})
        for data in [dict(source={}, target={}, order="middle"), dict(source={}, target={}, order=None)]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                render([cue], "ass", "en", True, style=json.dumps(data))

    def test_bilingual_styles_validate_both_tracks(self):
        cue = Cue(0, 1000, "原文", translations={"en": "English"})
        for data in [dict(source={}, target=dict(font="Arial\n[Events]")), dict(source=None, target={}),
                     dict(source=dict(color="red"), target={}), dict(target={}), dict(source={}, target={}, extra=True)]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                render([cue], "ass", "en", True, style=json.dumps(data))

    def test_qc(self):
        cues = [Cue(0, 1000, "12345"), Cue(900, 1200, "2"), Cue(1200, 1200, "")]
        issues = check(cues, 1100, max_cps=4)
        self.assertEqual({i["code"] for i in issues}, {"bounds", "range", "overlap", "empty", "speed"})

    def test_translation_required_for_target_export(self):
        with self.assertRaises(ValueError):
            render([Cue(0, 1000, "原文")], "ass", "en", True)

    def test_custom_style_scales_and_rejects_ass_injection(self):
        cue = Cue(10, 1800, "字幕")
        opts = dict(font="Microsoft YaHei", color="#ffdf00", size=52, stroke="#123456",
                    outline=4, position="top", margin=10, box=False, bold=True)
        result = render([cue], "ass", None, False, style=json.dumps(opts), play_width=608)
        self.assertIn("PlayResX: 608", result)
        self.assertIn("ScaledBorderAndShadow: yes", result)
        self.assertIn("Microsoft YaHei,52,&H0000DFFF,&H000000FF,&H00563412,", result)
        self.assertIn(",1,4,0,8,20,20,108,1", result)
        for bad in [{"font":"Arial\n[Events]"}, {"size":True}, {"outline":999},
                    {"color":"#123456,"}, {"position":"left"}, {"bold":1}, ["Arial"]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                render([cue], "ass", None, False, style=json.dumps(bad))
        with self.assertRaises(ValueError):
            render([cue], "srt", None, False, style=json.dumps(opts))

    def test_align_pending_instead_of_fake_time(self):
        words = [{"text": "太原", "start_ms": 100, "end_ms": 450},
                 {"text": "汾河", "start_ms": 700, "end_ms": 1100}]
        cues, pending = align_lines("太原。\n没有读过。\n汾河。", words)
        self.assertEqual([(c.start_ms, c.source) for c in cues], [(100, "太原。"), (700, "汾河。")])
        self.assertEqual(pending[0]["line"], 2)
        self.assertNotIn("start_ms", pending[0])

    def test_align_validates_word_times(self):
        with self.assertRaises(ValueError):
            align_lines("太原", [{"text": "太原", "start_ms": 0, "end_ms": -1}])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "工作 台.db"

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-m", "caption_workbench", *map(str,args)],
                              capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def test_punctuation_preview_and_export_do_not_change_the_project(self):
        self.cli("import", self.db, "examples/sample.srt")
        first, second = json.loads(self.cli("show", self.db))["cues"]
        self.cli("edit", self.db, first["id"], "--lang", "en", "--text", "One,two!")
        self.cli("edit", self.db, first["id"], "--lang", "en", "--text", "Listen!", "--dubbing")
        self.cli("edit", self.db, second["id"], "--lang", "en", "--text", "Three.")
        before = json.loads(self.cli("show", self.db))
        preview = json.loads(self.cli("show", self.db, "--with-plain-text"))["cues"][0]
        self.assertEqual(preview["plain"], {"source":"汾河穿城而过", "translations":{"en":"One two"}})
        out = self.root / "no-punctuation.srt"
        self.cli("export", self.db, out, "--strip-punctuation", "--lang", "en", "--bilingual")
        self.assertEqual(parse_subtitles(out.read_text(encoding="utf-8"), "srt")[0].source, "One two\n汾河穿城而过")
        self.cli("export", self.db, out.with_suffix(".json"), "--strip-punctuation")
        item = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))["cues"][0]
        self.assertEqual(item["source"], preview["plain"]["source"])
        self.assertEqual(item["translations"], preview["plain"]["translations"])
        self.assertEqual(item["dubbing"], {"en":"Listen!"})
        self.assertEqual(json.loads(self.cli("show", self.db)), before)

    def test_simplify_is_explicit_reversible_and_preserves_locked_lines(self):
        srt = self.root / "traditional.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n這裡是臺灣。\n\n"
                       "2\n00:00:01,000 --> 00:00:02,000\n保留繁體。\n", encoding="utf-8")
        self.cli("import", self.db, srt)
        first, second = json.loads(self.cli("show", self.db))["cues"]
        self.cli("edit", self.db, first["id"], "--lang", "en", "--text", "Taiwan.")
        self.cli("edit", self.db, second["id"], "--lock")
        before = json.loads(self.cli("show", self.db))
        changed = json.loads(self.cli("simplify", self.db))
        self.assertEqual(changed["updated"], 1)
        self.assertEqual(json.loads(self.cli("simplify", self.db))["revision"], changed["revision"])
        after = json.loads(self.cli("show", self.db))["cues"]
        self.assertEqual(after, [{**before["cues"][0], "source":"这里是台湾。"}, before["cues"][1]])
        self.cli("restore", self.db, before["revision"])
        self.assertEqual(json.loads(self.cli("show", self.db))["cues"],before["cues"])

    def test_edit_lock_restore_and_export(self):
        self.cli("import", self.db, "examples/sample.srt")
        self.cli("import", self.db, "examples/sample.srt", code=1)
        baseline = json.loads(self.cli("show", self.db))
        ids = [x["id"] for x in baseline["cues"]]
        self.cli("edit", self.db, ids[0], "--text", "The river runs through the city.", "--lang", "en", "--lock")
        self.cli("edit", self.db, ids[0], "--text", "blocked", code=1)
        self.cli("edit", self.db, ids[1], "--text", "The lights come on.", "--lang", "en")
        out = self.root / "双语.ass"
        self.cli("export", self.db, out, "--lang", "EN", "--bilingual")
        self.assertIn(r"The lights come on.\N河岸", out.read_text(encoding="utf-8"))
        self.cli("export", self.db, out, "--lang", "en", "--bilingual", code=1)
        self.cli("restore", self.db, 1)
        current = json.loads(self.cli("show", self.db))
        self.assertEqual(current["cues"], baseline["cues"])
        self.assertEqual(len(json.loads(self.cli("history", self.db))), 4)

    def test_alignment_export_guard_and_resolution(self):
        self.cli("align", self.db, "examples/script.txt", "examples/words.json")
        out = self.root / "out.srt"
        self.cli("export", self.db, out, code=1)
        self.assertFalse(out.exists())
        payload = json.loads(self.cli("qc", self.db))
        self.assertEqual([x["line"] for x in payload if x["code"] == "unmatched_script_line"], [2])
        self.cli("resolve", self.db, 2, 2000, 2800, code=1)
        self.cli("resolve", self.db, 2, 2500, 2900)
        self.cli("export", self.db, out)
        self.assertIn("没有录进音轨的一句", out.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(self.cli("qc", self.db)), [])
        self.cli("qc", self.db, "--duration-ms", 5000, code=2)

    def test_missing_project_does_not_create_db(self):
        self.cli("show", self.db, code=1)
        self.assertFalse(self.db.exists())


if __name__ == "__main__":
    unittest.main()
