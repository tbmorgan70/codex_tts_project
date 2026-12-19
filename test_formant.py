"""Fast local API checks, plus opt-in real synthesis through both isolated workers."""
import json
import os
import subprocess
import sys
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import numpy as np
import soundfile as sf
from studio import app, catalog, engine, jobs, ROOT
import download_models

HEADERS = {"X-Formant": "1"}


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT / "output")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.audio = self.folder / "fixture.wav"
        sf.write(self.audio, .35 * np.sin(2 * np.pi * 330 * np.arange(4 * 24000) / 24000), 24000)
        for module, attribute, value in [(catalog, "UPLOADS", self.folder/"references"),
                                          (jobs, "OUTPUT", self.folder), (catalog, "OUTPUT", self.folder)]:
            context = patch.object(module, attribute, value)
            context.start()
            self.addCleanup(context.stop)
        self.client = TestClient(app.app, base_url=app.URL)
        self.addCleanup(self.client.close)

    def test_boundaries(self):
        self.assertEqual(self.client.get("/api/studio", headers={"Host": "foreign.test"}).status_code, 403)
        self.assertEqual(self.client.post("/api/jobs", json={}).status_code, 403)
        self.assertEqual(self.client.get("/api/studio", headers={"Origin": "http://foreign.test"}).status_code, 403)
        for url in ("audio/settings.json", "script/unknown", "reference/unknown", "preview/unknown"):
            self.assertEqual(self.client.get("/api/" + url).status_code, 404)
        for cfg in ({"text":""}, {"text":"Hello","output":"outside"}, {"text":"a","pitch":15},
                    {"text":"hello","language":"x"}, {"text":"a","voice":"x"}, {"text":"a","seed":False}):
            self.assertEqual(self.client.post("/api/jobs", json=cfg, headers=HEADERS).status_code, 422)

    def test_catalog(self):
        state = self.client.get("/api/studio").json()
        self.assertEqual(len(state["voices"]), 9)
        self.assertEqual(set(state["engines"]), {"qwen", "xtts", "custom", "design"})
        for name, available in state["engines"].items():
            self.assertIs(available, jobs.ready(name))
        self.assertEqual(len(state["languages"]["xtts"]), 17)
        response = self.client.get("/api/audio/"+catalog.key(self.audio), headers={"Range":"bytes=0-3"})
        self.assertEqual(response.content, b"RIFF")
        script = next(key for key,name in state["scripts"].items() if name == "preset_voice_demo")
        self.assertIn("rhythm", self.client.get("/api/script/"+script).json()["text"])

    def test_empty_install_can_load_studio(self):
        with patch.object(app, "ready", return_value=False), patch.object(catalog, "recordings", return_value={}):
            self.assertEqual(self.client.get("/api/health").json(), {"application": "Formant"})
            state = self.client.get("/api/studio").json()
            self.assertFalse(any(state["engines"].values()))
            self.assertEqual(state["takes"], [])
            page = self.client.get("/")
            self.assertEqual(page.status_code, 200)
            assets = re.findall(r'(?:href|src)="(/[^"]+)"', page.text)
            self.assertIn("/studio.js", assets)
            for asset in assets:
                self.assertEqual(self.client.get(asset).status_code, 200, asset)

    def test_download_groups(self):
        presets = (download_models.MODEL,)
        designer = (download_models.DESIGN_MODEL, download_models.BASE_MODEL)
        for group, models in [("presets", presets), ("designer", designer), ("all", presets + designer)]:
            with self.subTest(group=group), patch.object(sys, "argv", ["download_models.py", group]), \
                    patch.object(download_models, "download") as download:
                download_models.main()
                download.assert_called_once_with(models)

    def upload(self):
        headers = {**HEADERS, "x-filename":"..%2Fsample.wav"}
        self.assertEqual(self.client.post("/api/upload", content=b"invalid", headers=headers).status_code, 400)
        result = self.client.post("/api/upload", content=self.audio.read_bytes(), headers=headers)
        self.assertEqual(result.status_code, 200, result.text)
        ref = result.json()["selected"]
        self.assertEqual(catalog.references()[ref][0], "sample")
        self.assertTrue(self.client.get("/api/reference/"+ref).content.startswith(b"RIFF"))
        return ref

    def test_reference(self):
        self.upload()
        self.assertEqual(jobs.Controls(text="",engine="xtts",language="en").text,catalog.DEMO)
        r = self.client.post("/api/jobs", headers=HEADERS, json={"text":"Hello","engine":"xtts","language":"en"})
        self.assertEqual(r.status_code,409)

    def test_formats(self):
        for fmt in ("mp3","m4a","wav","ogg","flac"):
            with self.subTest(fmt=fmt):
                dest = self.folder / ("input." + fmt)
                subprocess.run(["ffmpeg", "-v", "error", "-i",str(self.audio),str(dest)],check=True)
                name = catalog.save_upload(dest.read_bytes(), dest.name)
                self.assertAlmostEqual(sf.info(catalog.references()[name][1][0]).duration,
                                       sf.info(self.audio).duration, delta=.15)

    def test_dsp_and_instructions(self):
        samples, rate = sf.read(self.audio)
        result = engine.process(samples, 1.2, 2, -2)
        self.assertAlmostEqual(len(samples) / 1.2 / rate, len(result) / rate, places=1)
        cfg = jobs.Controls(text="Hello", tone="Warm", expression=75, emotion="happy",
                            direction="Emphasize the last word.")
        prompt = engine.direction(cfg.model_dump())
        for term in ("happy", "warm", "expressive", "last word"):
            self.assertIn(term, prompt)

    @patch.object(jobs, "ready", return_value=True)
    @patch.object(jobs, "executable", return_value=Path(sys.executable))
    def test_cancel(self, _executable, _ready):
        job = self.client.post("/api/jobs", headers=HEADERS, json={"text":"Cancel this."}).json()
        self.assertEqual(self.client.post("/api/jobs", headers=HEADERS, json={"text":"Second."}).status_code, 409)
        path = "/api/jobs/" + job["id"]
        self.client.post(path + "/cancel", headers=HEADERS)
        for _ in range(40):
            if self.client.get(path).json()["state"] == "cancelled":
                return
            time.sleep(.25)
        self.fail("Cancel did not finish")

    @unittest.skipUnless(os.getenv("FORMANT_RENDER_TEST") == "1", "Set FORMANT_RENDER_TEST=1 for model runs")
    def test_render(self):
        self.audio = ROOT / "output/qwen/ryan_demo_natural_seed42.wav"
        self.assertTrue(self.audio.is_file(), "Run run_qwen.py --offline --compare first")
        ref = self.upload()
        for settings in [
                dict(engine="xtts", reference=ref, language="en", text="Feel the rhythm.", compare=True, speed=.95),
                dict(engine="qwen", voice="Aiden", pitch=1, speed=1.05, emotion="calm",
                     tone="Warm", text="Take a breath.\nFeel the rhythm.", compare=True),
                dict(engine="xtts", reference=ref, language="en", text="This is a test.")]:
            with self.subTest(engine=settings["engine"]):
                result = self.client.post("/api/jobs", headers=HEADERS, json=settings).json()
                path = "/api/jobs/"+result["id"]
                while result["state"] == "running":
                    time.sleep(1)
                    result = self.client.get(path).json()
                self.assertEqual(result["state"], "done", result)
                all_takes = {t["id"]:t for t in self.client.get("/api/takes").json()}
                take = all_takes[result["take"]]
                if settings.get("compare"):
                    self.assertEqual([all_takes[k]["style"].lower() for k in result["takes"]],
                                     list(jobs.COMPARISONS[settings["engine"]]))
                    for k in result["takes"]:
                        audio, sr = sf.read(self.folder/all_takes[k]["filename"])
                        self.assertTrue(.01 < max(abs(audio)) < 1)
                        self.assertEqual(sr,24000)
                output = self.folder/take["filename"]
                data, rate = sf.read(output)
                self.assertEqual(rate, 24000)
                self.assertTrue(.5 < len(data)/rate < 20)
                self.assertTrue(.01 < max(abs(data)) < 1)
                meta = json.loads(output.with_suffix(".json").read_text())
                self.assertEqual(meta["settings"]["text"], settings["text"])
                self.assertEqual(len(meta["sections"]), len(settings["text"].splitlines()))
                print(take["engine"], meta["device"], round(meta["seconds"],2), "s, peak", max(abs(data)), flush=True)
