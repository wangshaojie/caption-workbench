"""The review loop: a stale translation must be marked, then settled again."""
from __future__ import annotations

from argparse import Namespace
from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from caption_workbench import commands, project, review
from caption_workbench.language_work import run_language
from caption_workbench.subtitles import Cue


class Fake:
    """A model service that answers with a fixed translation."""

    def __init__(self, transform=None):
        self.transform = transform or (lambda item: "New " + item["source"])

    def complete(self, instructions, payload, **kwargs):
        return json.dumps({"items": [{"id": item["id"], "text": self.transform(item)}
                                     for item in payload["items"]]})


class ReviewStateTests(unittest.TestCase):
    def cue(self, **kwargs):
        return Cue(0, 1000, "原文", **kwargs)

    def test_older_wording_covers_every_language_of_the_cue(self):
        cue = self.cue(translations={"en": "a", "ja": "b"}, dubbing={"en": "c"})
        cue.review = "原文已修改，请复核现有译文"
        state = review.parse(cue)
        self.assertEqual(state.translation, frozenset({"en", "ja"}))
        self.assertEqual(state.dubbing, frozenset())
        cue.review = "原文已修改，请复核现有译文和配音稿"
        self.assertEqual(review.parse(cue).dubbing, frozenset({"en"}))

    def test_free_notes_survive_every_review_change(self):
        cue = self.cue(translations={"en": "a"})
        cue.review = "字幕停留少于 350 ms，请试听"
        review.mark_source_changed(cue)
        self.assertIn("350 ms", cue.review)
        self.assertIn("（en）", cue.review)
        review.resolve_translation(cue, "en")
        self.assertEqual(cue.review, "字幕停留少于 350 ms，请试听")

    def test_one_language_does_not_clear_another(self):
        cue = self.cue(translations={"en": "a", "ja": "b"})
        review.mark_source_changed(cue)
        review.resolve_translation(cue, "en")
        self.assertEqual(review.parse(cue).translation, frozenset({"ja"}))

    def test_pending_payload_lists_the_waiting_languages(self):
        cue = self.cue(translations={"en": "a", "ja": "b"}, dubbing={"en": "c"})
        review.mark_source_changed(cue)
        payload = review.pending_payload(cue)
        self.assertEqual(payload["translation"], ["en", "ja"])
        self.assertEqual(payload["dubbing"], ["en"])


class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "复核.db"
        project.create(self.path, [Cue(0, 1000, "原文", id="a", translations={"en": "Old"}),
                                   Cue(1000, 2000, "第二句", id="b", translations={"en": "Old"})], [], "start")

    def read(self):
        with closing(project.connect(self.path)) as db:
            return project.read(db)[1]

    def edit(self, **kwargs):
        options = {"text": None, "lang": None, "start": None, "end": None, "lock": None}
        options.update(kwargs)
        with closing(project.connect(self.path)) as db, db:
            project.edit(db, "a", **options)

    def test_editing_the_source_marks_every_translation(self):
        self.edit(text="新原文")
        state = review.parse(self.read()[0])
        self.assertEqual(state.translation, frozenset({"en"}))

    def test_editing_the_translation_settles_the_review(self):
        self.edit(text="新原文")
        self.assertIn("复核", self.read()[0].review)
        self.edit(text="New", lang="en")
        cue = self.read()[0]
        self.assertEqual(review.parse(cue).translation, frozenset())
        self.assertEqual(cue.review, "")
        self.assertEqual(cue.translations["en"], "New")

    def test_editing_the_dubbing_settles_only_its_own_mark(self):
        self.edit(text="Spoken", lang="en", dubbing=True)
        self.edit(text="新原文")
        self.assertEqual(review.parse(self.read()[0]).dubbing, frozenset({"en"}))
        self.edit(text="Spoken again", lang="en", dubbing=True)
        state = review.parse(self.read()[0])
        self.assertEqual(state.dubbing, frozenset())
        self.assertEqual(state.translation, frozenset({"en"}))

    def test_a_translation_run_settles_the_review(self):
        cue = Cue(0, 1000, "原文", id="a", translations={"en": "Old"},
                  review=review.render([], ["en"], []))
        output = run_language([cue], provider=Fake(), mode="translate", language="en", cue_ids=["a"])
        self.assertEqual(review.parse(output[0]).translation, frozenset())

    def test_a_changed_translation_marks_the_spoken_script(self):
        cue = Cue(0, 1000, "原文", id="a", translations={"en": "Old"}, dubbing={"en": "Spoken"})
        output = run_language([cue], provider=Fake(), mode="translate", language="en", cue_ids=["a"])
        state = review.parse(output[0])
        self.assertEqual(state.translation, frozenset())
        self.assertEqual(state.dubbing, frozenset({"en"}))

    def test_a_corrected_source_marks_the_translation_again(self):
        cue = Cue(0, 1000, "原文", id="a", translations={"en": "Old"})
        output = run_language([cue], provider=Fake(lambda item: "定稿"), mode="correct", cue_ids=["a"])
        self.assertEqual(review.parse(output[0]).translation, frozenset({"en"}))

    def test_a_dubbing_run_settles_the_spoken_script(self):
        cue = Cue(0, 1000, "原文", id="a", translations={"en": "Hi"}, dubbing={"en": "Old"},
                  review=review.render([], [], ["en"]))
        output = run_language([cue], provider=Fake(), mode="dub", language="en", cue_ids=["a"])
        self.assertEqual(review.parse(output[0]).dubbing, frozenset())

    def test_the_command_saves_the_settled_review(self):
        args = Namespace(project=self.path, action="translate", lang="en", variant="subtitles",
                         provider="llm", glossary=None, ids=["a"], resume=False, batch_size=10,
                         speed="balanced", context_size=2, source=None, model_dir=None)
        with patch.object(commands, "_llm_provider", return_value=Fake()), redirect_stdout(io.StringIO()):
            commands._run_language(args)
        cue = self.read()[0]
        self.assertEqual(cue.translations["en"], "New 原文")
        self.assertEqual(review.parse(cue).translation, frozenset())
        self.assertEqual(cue.review, "")

    def test_the_command_keeps_the_review_when_the_text_did_not_change(self):
        cue = self.read()[0]
        with closing(project.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, cues, pending = project.read(db)
            cues[0].review = review.render([], ["en"], [])
            project._insert(db, cues, pending, "manual")
        args = Namespace(project=self.path, action="translate", lang="en", variant="subtitles",
                         provider="llm", glossary=None, ids=["a"], resume=False, batch_size=10,
                         speed="balanced", context_size=2, source=None, model_dir=None)
        with patch.object(commands, "_llm_provider", return_value=Fake(lambda item: "Old")), \
                redirect_stdout(io.StringIO()):
            commands._run_language(args)
        self.assertEqual(review.parse(self.read()[0]).translation, frozenset())


    def test_the_command_accepts_many_cue_ids(self):
        from caption_workbench import cli
        with patch.object(commands, "_llm_provider", return_value=Fake()), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["language", str(self.path), "translate", "--lang", "en",
                                        "--id", "a", "--id", "b"]), 0)
        self.assertEqual([c.translations["en"] for c in self.read()], ["New 原文", "New 第二句"])

    def test_the_project_payload_reports_the_waiting_languages(self):
        from caption_workbench import cli
        self.edit(text="新原文")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["show", str(self.path)]), 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["cues"][0]["pending"], {"translation": ["en"], "dubbing": []})
        self.assertIn("复核", payload["cues"][0]["review"])


if __name__ == "__main__":
    unittest.main()
