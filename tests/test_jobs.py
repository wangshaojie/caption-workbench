from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from caption_workbench.jobs import JobBusy, JobError, JobStore, LeaseLost


class JobTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "字幕 jobs.db"
        self.jobs = JobStore(self.path)

    def test_pipeline_progress_results_and_durable_state(self):
        jid = self.jobs.create("pipeline", {"text": "汾河"}, ["transcribe", "finalize"])

        def transcribe(ctx):
            ctx.report(.5)
            self.assertEqual(self.jobs.get(jid)["progress"], .25)
            ctx.report(.3)
            self.assertEqual(self.jobs.get(jid)["progress"], .25)
            return {"text": ctx.payload["text"]}

        calls = []
        def finalize(ctx):
            calls.append(ctx.step)
            return ctx.results["transcribe"]["text"] + "。"

        state = self.jobs.run(jid, {"transcribe": transcribe, "finalize": finalize})
        self.assertEqual(state["status"], "succeeded", state["error"])
        self.assertEqual(state["progress"], 1)
        self.assertEqual(state["result"], "汾河。")
        self.assertEqual(state, JobStore(self.path).get(jid))
        self.assertEqual(self.jobs.run(jid, {})["status"], "succeeded")
        self.assertEqual(calls, ["finalize"])

    def test_media_progress_weights_transcription_over_brief_steps(self):
        jid = self.jobs.create("media", {}, ["probe", "extract", "transcribe", "commit"])
        seen = {}

        def transcribe(ctx):
            ctx.report(.5)
            seen["progress"] = self.jobs.get(jid)["progress"]
            return {"ok": True}

        state = self.jobs.run(jid, {
            "probe": lambda ctx: None,
            "extract": lambda ctx: None,
            "transcribe": transcribe,
            "commit": lambda ctx: None,
        })
        self.assertEqual(state["status"], "succeeded", state["error"])
        self.assertAlmostEqual(seen["progress"], .02 + .05 + .90 * .5)
        self.assertEqual(state["progress"], 1)

    def test_resume_after_failure_and_targeted_rerun(self):
        jid = self.jobs.create("pipeline", {}, ["prepare", "work", "export"])
        calls = []
        def prepare(_):
            calls.append("prepare")
            return len(calls)

        def fail(ctx):
            calls.append("fail")
            ctx.report(.7)
            raise ValueError("temporary error")
        def work(ctx):
            calls.append("work")
            return ctx.results["prepare"] * 2
        def export(ctx):
            calls.append("export")
            return ctx.results["work"] + 1

        failed = self.jobs.run(jid, {"prepare": prepare, "work": fail})
        self.assertEqual(failed["status"], "failed")
        self.assertIn("temporary error", failed["error"])
        self.assertEqual([s["status"] for s in failed["steps"]], ["succeeded", "failed", "queued"])
        self.assertEqual(self.jobs.list("failed")[0]["id"], jid)

        other = JobStore(self.path)
        self.assertEqual(other.retry(jid)["progress"], 1 / 3)
        self.assertEqual(other.run(jid, {"work": work, "export": export})["result"], 3)
        self.assertEqual(calls, ["prepare", "fail", "work", "export"])

        self.assertEqual(other.retry(jid, "export")["progress"], 2 / 3)
        self.assertEqual(other.run(jid, {"export": export})["result"], 3)
        self.assertEqual(calls.count("prepare"), 1)
        self.assertEqual(calls.count("work"), 1)
        self.assertEqual(calls.count("export"), 2)

    def test_cancel_queued(self):
        jid = self.jobs.create("transcribe", {}, ["asr"])
        self.assertEqual(self.jobs.cancel(jid)["status"], "cancelled")
        self.assertEqual(self.jobs.run(jid, {})["status"], "cancelled")
        self.assertEqual(self.jobs.retry(jid)["status"], "queued")
        self.assertEqual(self.jobs.run(jid, {"asr": lambda _: []})["status"], "succeeded")

    def test_cancelled_recognition_cannot_resume_with_the_old_model(self):
        old = self.jobs.create("media", {"model": "medium"}, ["transcribe"])
        cancelled = self.jobs.cancel(old)
        for step in (None, "transcribe"):
            with self.assertRaisesRegex(JobError, "重新生成字幕"):
                self.jobs.retry(old, step)
        self.assertEqual(self.jobs.run(old, {}), cancelled)
        new = self.jobs.create("media", {"model": "small"}, ["transcribe"])
        result = self.jobs.run(new, {"transcribe": lambda ctx: ctx.payload["model"]})
        self.assertEqual(result["result"], "small")
        self.assertEqual(self.jobs.get(old), cancelled)

    def test_retry_cannot_clear_a_pending_recognition_cancellation(self):
        jid = self.jobs.create("media", {}, ["transcribe"])
        self.assertTrue(self.jobs._claim(jid, "worker", 90))
        self.jobs.cancel(jid)
        with self.assertRaisesRegex(JobError, "重新生成字幕"):
            self.jobs.retry(jid)
        self.assertTrue(self.jobs.get(jid)["cancel_requested"])

    def test_claim_is_exclusive_and_running_job_cancels(self):
        jid = self.jobs.create("live", {}, ["asr"])
        running = threading.Event()
        release = threading.Event()
        def run(ctx):
            running.set()
            if not release.wait(4):
                raise RuntimeError("test did not release thread")
            ctx.check_cancelled()
            return {"unexpected": True}

        with ThreadPoolExecutor() as pool:
            thread = pool.submit(self.jobs.run, jid, {"asr": run})
            try:
                self.assertTrue(running.wait(3))
                with self.assertRaises(JobBusy):
                    JobStore(self.path).run(jid, {})
                with self.assertRaises(JobBusy):
                    self.jobs.retry(jid)
                state = JobStore(self.path).cancel(jid)
                self.assertEqual(state["status"], "running")
                self.assertTrue(state["cancel_requested"])
            finally:
                release.set()
            final = thread.result(timeout=4)
        self.assertEqual(final["status"], "cancelled")
        self.assertEqual(final["steps"][0]["status"], "cancelled")
        self.assertIsNone(final["result"])

    def test_recover_abandoned_step_and_preserve_committed_result(self):
        jid = self.jobs.create("live", {}, ["done", "unfinished"])
        old = "old-runner"
        self.assertTrue(self.jobs._claim(jid, old, 90))
        self.assertEqual(self.jobs._next_step(jid, old), "done")
        self.jobs._commit_step(jid, old, "done", "cached")
        self.assertEqual(self.jobs._next_step(jid, old), "unfinished")
        self.jobs._report(jid, old, "unfinished", .4)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE caption_jobs SET heartbeat=? WHERE id=?", (time.time()-1000, jid))

        def resume(ctx):
            with self.assertRaises(LeaseLost):
                self.jobs._commit_step(jid, old, "unfinished", "lost worker")
            self.assertEqual(self.jobs.get(jid)["steps"][1]["progress"], 0)
            return ctx.results["done"]

        state = self.jobs.run(jid, {"unfinished": resume})
        self.assertEqual(state["result"], "cached", state["error"])

    def test_subprocess_crash_leaves_reusable_checkpoint(self):
        jid = self.jobs.create("live", {}, ["done", "unfinished"])
        script = (
            "from caption_workbench.jobs import JobStore\n"
            "import sys,time\n"
            "JobStore(sys.argv[1]).run(sys.argv[2], "
            "{'done':lambda _: 42, 'unfinished':lambda _: time.sleep(60)})\n"
        )
        proc = subprocess.Popen([sys.executable, "-c", script, str(self.path), jid])
        try:
            for _ in range(200):
                if self.jobs.get(jid)["steps"][1]["status"] == "running":
                    break
                if proc.poll() is not None:
                    self.fail(f"subprocess ended prematurely: {proc.returncode}")
                time.sleep(.015)
            else:
                self.fail("subprocess never reached the second step")
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=4)
        # Age the dead runner's timestamp rather than waiting for the lease.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE caption_jobs SET heartbeat=? WHERE id=?", (time.time()-1000, jid))
        new = JobStore(self.path).run(jid, {"unfinished": lambda ctx: ctx.results["done"] + 1})
        self.assertEqual(new["result"], 43, new["error"])

    def test_recover_cancelled_orphan_without_running_it(self):
        jid = self.jobs.create("live", {}, ["unfinished"])
        self.jobs._claim(jid, "old-runner", 90)
        self.jobs._next_step(jid, "old-runner")
        self.jobs.cancel(jid)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE caption_jobs SET heartbeat=? WHERE id=?", (time.time()-1000, jid))
        self.assertEqual(JobStore(self.path).run(jid, {})["status"], "cancelled")

    def test_job_definition_validation(self):
        with self.assertRaises(ValueError):
            self.jobs.create("live", {}, ["one", "one"])
        with self.assertRaises(ValueError):
            self.jobs.create("live", {}, "one")
        with self.assertRaises(JobError):
            self.jobs.get("not-found")

    def test_invalid_handler_result_records_error_without_committing(self):
        jid = self.jobs.create("live", {}, ["step"])
        state = self.jobs.run(jid, {"step": lambda _: float("nan")})
        self.assertEqual(state["status"], "failed")
        self.assertIsNone(state["steps"][0]["result"])


if __name__ == "__main__":
    unittest.main()
