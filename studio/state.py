import json
import os
from pathlib import Path
from dataclasses import dataclass, asdict

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def stamp(t):
    n = int(max(0,t))
    return f"{n//3600}:{n//60%60:02}:{n%60:02}" if n>=3600 else f"{n//60:02}:{n%60:02}"

@dataclass
class Settings:
    volume: float = .8
    preset: int = 7
    style: str = "dots"
    brightness: float = 1.
    contrast: float = 1.
    speed: float = 1.
    loop: bool = False
    fps: int = 30
    custom_ramp: str = ""
    custom_budget: int = 0

    @classmethod
    def load(cls):
        try:
            data = json.loads(config_path().read_text(encoding="utf-8"))
            s = cls(**{k:v for k,v in data.items() if k in cls.__dataclass_fields__})
            s.volume = clamp(float(s.volume),0,1)
            s.speed = clamp(float(s.speed),.5,2)
            s.fps = int(clamp(int(s.fps),1,60))
            s.preset = int(s.preset)%512
            s.brightness = clamp(float(s.brightness),.1,3)
            s.contrast = clamp(float(s.contrast),.1,3)
            s.custom_budget = max(0,int(s.custom_budget))
            s.custom_ramp = str(s.custom_ramp)[:128]
            if s.style not in ("dots","glyphs","pixels"): s.style="dots"
            return s
        except (OSError,ValueError,TypeError):
            return cls()

    def save(self):
        p = config_path()
        p.parent.mkdir(parents=True,exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self),indent=2),encoding="utf-8")
        tmp.replace(p)

def config_path():
    return Path(os.environ.get("LOCALAPPDATA",str(Path.home()))) / "ASCLI-Media" / "studio.json"
