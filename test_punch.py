"""End-to-end splice checks with isolated WAVs, voice metadata and timing."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import numpy as np
import soundfile as sf

from studio import ROOT, app, catalog, engine, jobs, punch

RATE = 24000
SCRIPT = "  First line.  \r\n\n  Second line.\r\nThird line. "
FRAMES = [[0,24000], [30000,54000], [60000,84000]]


def tone(freq=440, frames=RATE):
    return np.rint(10000*np.sin(np.arange(frames)*2*np.pi*freq/RATE+.4)).astype(np.int16)


class PunchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT/"output")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for module, key, value in [(punch,"OUTPUT",self.folder), (catalog,"OUTPUT",self.folder),
                                   (punch,"DRAFTS",self.folder/"drafts"), (app,"jobs",jobs.Jobs())]:
            ctx = patch.object(module,key,value)
            ctx.start()
            self.addCleanup(ctx.stop)
        self.path = self.folder/"source.wav"
        self.data = np.zeros(84000,dtype=np.int16)
        for i,(a,b) in enumerate(FRAMES):
            self.data[a:b] = tone(150+i*70)
        sf.write(self.path, self.data, RATE, subtype="PCM_16")
        self.settings = jobs.Controls(text=SCRIPT, voice="Aiden", pitch=-2, tone="Dry",
                                      emotion="calm", direction="Whisper the last word.").model_dump()
        self.meta = self.path.with_suffix(".json")
        self.meta.write_text(json.dumps(dict(settings=self.settings,line_frames=FRAMES)))
        self.take = catalog.key(self.path)
        self.c = TestClient(app.app,base_url=app.URL,headers={"X-Formant":"1"})
        self.addCleanup(self.c.close)
        self.sheet = punch.sheet(self.take)
        self.query = dict(take=self.take, revision=self.sheet["revision"], index=1,
                          start=30000,end=54000,text="A new middle.",device="cpu")

    def prepare(self, key="a", lengths=(24000,24000,24000)):
        batch = key*32
        work = self.folder/batch
        work.mkdir()
        for i, slot in enumerate("ABC"):
            sf.write(work/(slot+".wav"),tone(460+50*i,lengths[i]),RATE)
            info = dict(model="Test",device="cpu",settings=dict(seed=9+i))
            (work/(slot+".json")).write_text(json.dumps(info))
        draft = punch.prepare(work, self.query, batch)
        punch.publish(work,draft)
        return "/api/punch/"+self.query["take"]+"/"+batch+"/"

    def test_splice_matches_preview_and_preserves_rest(self):
        original = self.path.read_bytes()
        original_meta = self.meta.read_bytes()
        self.assertEqual([r["text"] for r in self.sheet["lines"]],["First line.","Second line.","Third line."])
        self.assertFalse(any(r["estimated"] for r in self.sheet["lines"]))
        url = self.prepare()
        self.assertEqual(len(punch.sheet(self.take)["draft"]["options"]),3)
        preview = self.c.get(url+"C").content
        sample,rate = sf.read(io.BytesIO(preview),dtype="int16")
        self.assertEqual(rate,RATE)
        result = self.c.post(url+"C",json={}).json()
        self.assertEqual(self.c.post(url+"C",json={}).json(),result)
        copy = catalog.recordings()[result["take"]]
        self.assertNotEqual(copy,self.path)
        after,rate = sf.read(copy,dtype="int16")
        self.assertEqual(len(self.data),len(after))
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(self.meta.read_bytes(),original_meta)
        np.testing.assert_array_equal(self.data[:30001],after[:30001])
        np.testing.assert_array_equal(self.data[53999:],after[53999:])
        np.testing.assert_array_equal(after[30000:54000],sample)
        self.assertFalse(np.array_equal(after,self.data))
        meta = json.loads(copy.with_suffix(".json").read_text())
        self.assertEqual(meta["settings"]["text"],SCRIPT.replace("Second line.","A new middle."))
        self.assertEqual(meta["punch"]["seed"],11)
        self.assertEqual(meta["punch"]["parent"],self.take)
        self.assertEqual(meta["settings"]["voice"],"Aiden")
        sheet = punch.sheet(result["take"])
        self.assertEqual(sheet["lines"][2]["text"],"Third line.")
        self.query.update(take=result["take"],revision=sheet["revision"],index=2,
                          start=60000,end=84000,text="Final.")
        new = self.c.post(self.prepare("b")+"B",json={}).json()["take"]
        self.assertEqual(punch.sheet(new)["lines"][1]["text"],"A new middle.")
        last = sf.read(catalog.recordings()[new],dtype="int16")[0]
        np.testing.assert_array_equal(last[:60000],after[:60000])
        response = self.c.post("/api/beats/preview",json=dict(take=new,bpm=120,bars=2))
        self.assertEqual(response.headers["X-Beat-Frames"],"192000")

    def test_old_script_estimates_and_adjustments(self):
        self.settings["text"]="A test. A test! A test?"
        self.meta.write_text(json.dumps(dict(settings=self.settings)))
        sheet=punch.sheet(self.take)
        self.assertTrue(all(x["estimated"] for x in sheet["lines"]))
        self.assertTrue(24000<=sheet["lines"][1]["start"]<=30000)
        self.query.update(revision=sheet["revision"],start=26400,end=57312)
        new=self.c.post(self.prepare()+"A",json={}).json()["take"]
        lines=punch.sheet(new)["lines"]
        self.assertEqual(lines[1]["text"],self.query["text"])
        self.assertEqual([lines[1]["start"],lines[1]["end"]],[26400,57312])
        self.assertLessEqual(lines[0]["end"],26400)
        self.assertGreaterEqual(lines[2]["start"],57312)

    def test_stale_and_invalid_edits(self):
        for invalid in [dict(text=" "),dict(text="x\ny"),dict(voice="Ryan"),dict(start=-1),
                        dict(take="../../"),dict(text="x",seed=77),dict(index=False)]:
            r=self.c.post("/api/punch",json={**self.query,**invalid})
            self.assertEqual(r.status_code,422,r.text)
        self.assertEqual(self.sheet["lines"][1]["limits"],(24000,60000))
        for invalid in [dict(revision="0"*64),dict(start=55000),dict(index=4),dict(end=84000),
                        dict(start=23999),dict(end=60001)]:
            r=self.c.post("/api/punch",json={**self.query,**invalid})
            self.assertEqual(r.status_code,409,r.text)
        self.assertEqual(self.c.get("/api/punch/settings.json").status_code,409)
        url=self.prepare()
        self.assertEqual(self.c.get(url+"D").status_code,404)
        self.assertEqual(self.c.post(url+"A",json={},headers={"X-Formant":"0"}).status_code,403)
        path,_=punch.candidate(self.take,"a"*32,"B")
        sf.write(path,tone(123),RATE)
        self.assertEqual(self.c.post(url+"B",json={}).status_code,409)
        sf.write(self.path,-self.data,RATE)
        self.assertEqual(self.c.post(url+"C",json={}).status_code,409)
        self.assertIsNone(punch.sheet(self.take)["draft"])
        self.assertFalse(list(self.folder.glob("*punch*.wav")))

    def test_seeded_variations_reuse_settings(self):
        with patch.object(jobs,"ready",return_value=True),patch.object(jobs.threading,"Thread") as thread:
            result=self.c.post("/api/punch",json=self.query)
            self.assertEqual(result.json()["engine"],"punch")
            self.assertEqual(self.c.post("/api/jobs",json={"text":"Busy"}).status_code,409)
            _,settings,_,_=thread.call_args.kwargs["args"]
        for key in ("voice","emotion","tone","direction","pitch","speed","gain","language"):
            self.assertEqual(settings[key],self.settings[key])
        settings["seed"]=2**32-1
        settings.pop("_edit")
        req=dict(settings=settings,punch=True,device="cpu",paths=[],compare=False)
        (self.folder/"job.json").write_text(json.dumps(req))
        synth=Mock(return_value=tone().astype(np.float32)/32768)
        with patch.object(engine,"load_qwen",return_value=(Mock(),dict(model="Test"))) as load, \
             patch.object(engine,"seed_all") as seed, patch.object(engine,"speak",synth):
            engine.render(self.folder)
        load.assert_called_once()
        self.assertEqual([c.args[0] for c in seed.call_args_list],[2**32-1,0,1])
        self.assertEqual([c.args[1] for c in synth.call_args_list],[self.query["text"]]*3)

    def test_missing_references_never_substitute_a_voice(self):
        for engine_name in ("custom","xtts"):
            self.settings.update(engine=engine_name,language="en" if engine_name=="xtts" else "English",
                                 custom_id="b"*32, reference="a"*24)
            self.meta.write_text(json.dumps(dict(settings=self.settings,line_frames=FRAMES)))
            data=dict(self.query,revision=punch.sheet(self.take)["revision"])
            r=self.c.post("/api/punch",json=data)
            self.assertEqual(r.status_code,409,r.text)
            self.assertIsNone(app.jobs.current)

    def test_fit_and_reject_too_long(self):
        url=self.prepare(lengths=(12000,30000,63000))
        draft=punch.sheet(self.take)["draft"]
        self.assertAlmostEqual(draft["options"][1]["speed"],1.25)
        self.assertIn("error",draft["options"][2])
        self.assertEqual(self.c.get(url+"C").status_code,404)
        for slot in ("A","B"):
            data,rate=sf.read(io.BytesIO(self.c.get(url+slot).content),dtype="int16")
            self.assertEqual((len(data),rate),(24000,RATE))
        with self.assertRaisesRegex(ValueError,"audible"):
            punch.conform(tone(),np.zeros(RATE,dtype=np.int16))

    def test_long_line_and_pause_map(self):
        info={"model":"test"}
        with patch.object(engine,"seed_all"):
            engine.render_take(self.folder/"timing",self.settings,["a","b","c"],
                               lambda text:tone().astype(np.float32)/32768,info,"cpu",0,"",{2,3})
        self.assertEqual(info["line_frames"],[[0,52800],[57600,81600]])
