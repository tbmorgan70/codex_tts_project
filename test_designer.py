"""Voice Designer API, local storage and worker integration tests."""
import json
import os
import sys
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

from fastapi.testclient import TestClient
import numpy as np
import soundfile as sf

from studio import ROOT, app, catalog, designer, engine, jobs
from download_designer import DESIGN_MODEL, BASE_MODEL

HEADERS = {"X-Formant": "1"}
BRIEF = dict(description="Low, warm voice with a quiet smile and a light rasp.",
             text="There is a little light left in the sky. Let's stay for one more song.",
             language="English", seed=201, device="cpu")


class DesignerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / "output")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for module, attr, value in [
            (designer, "DESIGNS", self.folder / "designs"), (designer, "VOICES", self.folder / "voices"),
            (catalog, "OUTPUT", self.folder), (jobs, "OUTPUT", self.folder), (app, "jobs", jobs.Jobs())
        ]:
            ctx = patch.object(module, attr, value)
            ctx.start()
            self.addCleanup(ctx.stop)
        self.client = TestClient(app.app, base_url=app.URL)
        self.addCleanup(self.client.close)
        self.key = "a" * 32

    def post(self, resource, data):
        return self.client.post("/api/" + resource, headers=HEADERS, json=data)

    def prepare(self):
        model = Mock()
        model.generate_voice_design.side_effect = [
            ([np.sin(np.arange(24000) / n) * .5], 24000) for n in (10, 20, 30)
        ]
        with patch.object(engine, "load_qwen", return_value=(model, {"model":DESIGN_MODEL,"revision":"test"})), \
             patch.object(engine, "seed_all") as seeds:
            engine.auditions(self.folder, BRIEF, "cpu")
            self.assertEqual([c.args[0] for c in seeds.call_args_list], [201,202,203])
            for call in model.generate_voice_design.call_args_list:
                self.assertEqual(call.kwargs["instruct"], BRIEF["description"])
                self.assertEqual(call.kwargs["text"], BRIEF["text"])
        designer.publish(self.folder, self.key)

    def test_boundaries(self):
        self.assertEqual(self.client.post("/api/designs", json=BRIEF).status_code, 403)
        for invalid in [{"text":"  "}, {"description":""}, {"text":"a"*241}, {"language":"en"},
                        {"engine":"qwen"}, {"seed":4294967294}, {"path":"outside.wav"}]:
            self.assertEqual(self.post("designs", {**BRIEF, **invalid}).status_code, 422)
        for invalid in [{"design":".."}, {"slot":"D"}, {"name":" "}, {"name":"bad\nname"}]:
            item = dict(design=self.key, slot="A", name="Test")
            self.assertEqual(self.post("voices", {**item, **invalid}).status_code, 422)
        for path in ["voices/nope", "voices/info.json", "designs/"+self.key+"/A", "designs/"+self.key+"/..x"]:
            self.assertEqual(self.client.get("/api/"+path).status_code, 404)
        self.assertEqual(self.post("voices", item).status_code, 409)
        controls = dict(engine="custom", custom_id="../bad", text="Hello")
        self.assertEqual(self.post("jobs", controls).status_code, 409)
        self.assertEqual(self.post("jobs", dict(controls, compare=True)).status_code, 422)
        self.assertEqual(self.post("jobs", dict(controls, transcript="unauthorized")).status_code, 422)

    def test_save_multiple_and_reopen(self):
        self.prepare()
        state = self.client.get("/api/designer").json()
        self.assertEqual([s["slot"] for s in state["designs"][0]["samples"]], ["A","B","C"])
        item = dict(design=self.key, slot="B", name="  Minuit / B  ")
        saved = self.post("voices", item).json()
        self.assertEqual(saved["name"], "Minuit / B")
        self.assertEqual(saved["seed"], 202)
        self.assertEqual(self.post("voices", item).json(), saved)
        self.assertEqual(self.post("voices", dict(item,slot="C",name="minuit / b")).status_code,409)
        self.assertEqual(self.post("voices", dict(item,slot="C",name="Écho")).status_code,200)
        wav = self.client.get("/api/designs/"+self.key+"/B").content
        self.assertTrue(wav.startswith(b"RIFF"))
        designer.DESIGNS.rename(self.folder/"archived")
        with TestClient(app.app, base_url=app.URL) as reopened:
            state = reopened.get("/api/studio").json()
            self.assertEqual(len(state["favorites"]), 2)
            self.assertEqual(state["designs"], [])
            self.assertIn(saved,state["favorites"])
            self.assertEqual(wav,reopened.get("/api/voices/"+saved["id"]).content)
            self.assertFalse(any(t["filename"]=="sample.wav" for t in state["takes"]))

    def test_design_queue_and_missing_models(self):
        with patch.object(jobs, "ready", return_value=False):
            self.assertEqual(self.post("designs", BRIEF).status_code,409)
        with patch.object(jobs, "ready", return_value=True), patch.object(
                jobs, "executable", return_value=Path(sys.executable)):
            job = self.post("designs", BRIEF).json()
            path = "jobs/" + job["id"]
            self.assertEqual(job["engine"], "design")
            self.assertEqual(self.post("jobs", {"text":"Do not interrupt."}).status_code,409)
            self.post(path + "/cancel", {})
            for _ in range(60):
                if self.client.get("/api/"+path).json()["state"] == "cancelled":
                    self.assertEqual(designer.library(), {"designs":[], "favorites":[]})
                    return
                time.sleep(.1)
            self.fail("Cancellation did not release the design worker")

    def test_bad_sample_does_not_publish_partial_batch(self):
        model = Mock()
        model.generate_voice_design.side_effect = [
            ([np.ones(24000)*.25],24000), ([np.zeros(24000)],24000)]
        with patch.object(engine, "load_qwen", return_value=(model, {})), patch.object(engine, "seed_all"):
            with self.assertRaisesRegex(ValueError, "silent"):
                engine.auditions(self.folder, BRIEF, "cpu")
        self.assertEqual(designer.library()["designs"], [])

    def test_custom_worker(self):
        self.prepare()
        saved = self.post("voices", dict(design=self.key, slot="A", name="Night")).json()
        controls = jobs.Controls(engine="custom",custom_id=saved["id"],text="First.\nSecond.",pause=300)
        with patch.object(jobs, "ready", return_value=True), patch.object(jobs.threading,"Thread") as thread:
            manager = jobs.Jobs()
            manager.start(controls)
            _, settings, paths, transcript = thread.call_args.kwargs["args"]
            self.assertEqual(transcript, BRIEF["text"])
            self.assertEqual(settings["custom_name"], "Night")
            self.assertEqual(self.client.get("/api/voices/"+saved["id"]).content, Path(paths[0]).read_bytes())
        data = dict(settings=settings, paths=paths, transcript=transcript, device="cpu",compare=False)
        (self.folder/"job.json").write_text(json.dumps(data))
        model = Mock()
        model.generate_voice_clone.return_value = ([np.ones(24000)*.25],24000)
        with patch.object(engine,"load_qwen",return_value=(model,dict(model=BASE_MODEL))) as loader, \
             patch.object(engine,"seed_all"):
            engine.render(self.folder)
            loader.assert_called_once_with("cpu",BASE_MODEL)
            model.create_voice_clone_prompt.assert_called_once()
            self.assertEqual(model.create_voice_clone_prompt.call_args.kwargs["ref_text"], BRIEF["text"])
            self.assertEqual([c.kwargs["text"] for c in model.generate_voice_clone.call_args_list],["First.","Second."])
        take = catalog.describe(self.folder/"custom.wav",time.time())
        self.assertEqual(take["voice"],"Night")
        self.assertEqual(take["settings"]["custom_id"],saved["id"])
        self.assertAlmostEqual(take["seconds"],2.3)

    def finish(self, result):
        self.assertEqual(result.status_code,200,result.text)
        value = result.json()
        while value["state"] == "running":
            time.sleep(1)
            value = self.client.get("/api/jobs/"+value["id"]).json()
        self.assertEqual(value["state"],"done",value)
        return value

    @unittest.skipUnless(os.getenv("FORMANT_DESIGN_TEST") == "1","Set FORMANT_DESIGN_TEST=1 for synthesis")
    def test_real_pair(self):
        group = self.finish(self.post("designs",BRIEF))
        self.assertEqual(len({self.client.get("/api/designs/"+group["design"]+"/"+slot).content
                              for slot in "ABC"}),3)
        voice = self.post("voices",dict(design=group["design"],slot="B",name="Test voice")).json()
        job = self.finish(self.post("jobs",dict(engine="custom",custom_id=voice["id"],device="cpu",
                                                 text="Watch the sun rise over the river.")))
        path = catalog.recordings()[job["take"]]
        samples, rate = sf.read(path)
        self.assertEqual(rate,24000)
        self.assertTrue(1 < len(samples)/rate < 15)
        self.assertTrue(.01 < max(abs(samples)) < 1)
        meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        self.assertEqual(meta["model"],BASE_MODEL)
        self.assertEqual(meta["settings"]["custom_id"],voice["id"])
