import json
import unittest
from pathlib import Path
from studio.presets import preset
from studio.state import stamp,clamp

class StudioTests(unittest.TestCase):
    def test_presets(self):
        files=list(Path("presets").rglob("*.json"))
        self.assertEqual(len(files),512)
        ids=set()
        for path in files:
            data=json.loads(path.read_text(encoding="utf-8"))
            idx=data.pop("id")
            ids.add(idx)
            self.assertEqual(data,preset(idx))
        self.assertEqual(ids,set(range(512)))

    def test_time(self):
        self.assertEqual(stamp(65),"01:05")
        self.assertEqual(stamp(3661),"1:01:01")
        self.assertEqual(clamp(2,0,1),1)
