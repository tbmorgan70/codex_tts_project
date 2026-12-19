"""Beat Sync integration tests use a synthetic tone and the installed FFmpeg."""
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from studio import app, beats, ROOT

HEADERS = {"X-Formant": "1"}


class BeatTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=ROOT / "output")
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.src = self.folder / "tone.wav"
        self.original = .6 * np.sin(np.arange(24000*8)*2*np.pi*330/24000)
        sf.write(self.src, self.original, 24000)
        self.key = beats.catalog.key(self.src)
        for p in (patch.object(beats, "EXPORTS", self.folder / "clips"),
                  patch.object(beats.catalog, "recordings", return_value={self.key:self.src})):
            p.start()
            self.addCleanup(p.stop)
        self.client = TestClient(app.app, base_url=app.URL)
        self.addCleanup(self.client.close)
        beats.CACHE.clear()

    def request(self, **changes):
        args = dict(take=self.key, bpm=128, bars=4)
        args.update(changes)
        return self.client.post("/api/beats/preview", json=args, headers=HEADERS)

    def decode(self, **changes):
        result = self.request(**changes)
        self.assertEqual(result.status_code, 200, result.content[:200])
        wav = io.BytesIO(result.content)
        self.assertEqual(sf.info(wav).subtype, "PCM_24")
        wav.seek(0)
        return sf.read(wav)

    def test_exact_length_and_pitch(self):
        for bars, bpm, rate, meter, fit in [(4,128,48000,"4/4","auto"),
                                           (7,132.39,44100,"3/4","fill"),
                                           (4,110.37,24000,"6/8","auto"),
                                           (5,120,48000,"4/4","fill")]:
            with self.subTest(bpm=bpm):
                x, sr = self.decode(bpm=bpm, rate=rate, bars=bars, meter=meter, fit=fit)
                self.assertEqual(sr,rate)
                beats_in_bar = int(meter[0])*4/int(meter[2])
                self.assertEqual(len(x),round(bars*beats_in_bar*sr*60/bpm))
                middle = x[sr:sr*2]
                hz = np.argmax(np.abs(np.fft.rfft(middle)))
                self.assertAlmostEqual(hz,330,delta=1)
                self.assertTrue(.25 < max(abs(x)) < 1)

    def test_dry_padding_no_metronome(self):
        x, sr = self.decode(rate=24000, bpm=120, bars=6, lead=1.25)
        offset = round(1.25*sr/2)
        self.assertEqual(len(x),12*sr)
        self.assertFalse(np.any(x[:offset]))
        self.assertFalse(np.any(x[offset + len(self.original):]))
        np.testing.assert_array_equal(x[offset:offset+len(self.original)],sf.read(self.src)[0])

    def test_invalid(self):
        for change in [{"bpm":0},{"bpm":120.123},{"bpm":301},{"bars":True},{"bars":0},{"bars":1},
                       {"bars":65},{"lead":16},{"lead":.12},{"lead":-1},{"fit":"keep"},
                       {"rate":96000},{"meter":"x"},{"bars":60,"fit":"fill"},{"take":"../x"},
                       {"path":"any.wav"}]:
            with self.subTest(change=change):
                self.assertEqual(self.request(**change).status_code,422)
        self.assertEqual(self.request(take="b"*24).status_code,404)
        self.assertEqual(self.client.post("/api/beats/preview",json={}).status_code,403)
        self.assertFalse(beats.EXPORTS.exists())

    def test_save_is_exact_and_non_destructive(self):
        original = self.src.read_bytes()
        r = self.request()
        self.assertFalse(beats.EXPORTS.exists())
        prefix = "/api/beats/"+r.headers["x-beat-id"]
        self.assertEqual(self.client.get(prefix+"/wav").status_code,404)
        for _ in range(2):
            result = self.client.post(prefix+"/save",headers=HEADERS)
            self.assertEqual(result.status_code,200)
        self.assertIn("128BPM_4bar",result.json()["filename"])
        self.assertEqual(self.client.get(prefix+"/wav").content,r.content)
        self.assertEqual(len(list(beats.EXPORTS.glob("*.wav"))),1)
        self.assertEqual(self.src.read_bytes(),original)
        dest = beats.EXPORTS / result.json()["filename"]
        dest.write_bytes(b"edited")
        self.assertEqual(self.client.post(prefix+"/save",headers=HEADERS).status_code,409)
        self.assertEqual(dest.read_bytes(),b"edited")

    def test_only_saved_exports_can_open(self):
        for action in ("drag","show","save"):
            result = self.client.post("/api/beats/unknown/"+action,headers=HEADERS)
            self.assertIn(result.status_code,[404,409])
        self.assertEqual(self.client.get("/api/beats/no/wav").status_code,404)

    @unittest.skipUnless(os.name=="nt","Windows file drag")
    def test_windows_file_drop(self):
        token = self.request().headers["x-beat-id"]
        beats.save(token)
        exe = beats.drag_program()
        path = beats.exported(token)
        result = subprocess.run([exe,path,"--check"],timeout=10)
        self.assertEqual(result.returncode,0)
        with patch("studio.beats.subprocess.Popen") as launch:
            result = self.client.post("/api/beats/"+token+"/drag",headers=HEADERS)
            self.assertEqual(result.status_code,200)
            launch.assert_called_once_with([str(exe),str(path)])
