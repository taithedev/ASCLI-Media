import sys
import time
from pathlib import Path
from studio.state import Settings
from studio.presets import preset
from studio.player import Player

def loading():
    if not sys.stdout.isatty(): return
    print("\x1b[2J\x1b[H",end="")
    print("\n  A S C L I   /   M E D I A\n  STUDIO 3.0  •  ZUZIFY\n")
    for label in ("Loading renderer","Reading preferences","Preparing workspace"):
        print("  [OK] "+label,flush=True)
        time.sleep(.12)

def launch(core):
    loading()
    settings=Settings.load()
    pending=[Path(x.strip('"')) for x in sys.argv[1:] if not x.startswith("--")]
    while True:
        print("\n  01  Open media studio     02  Rendering preferences")
        print("  03  Terminal ASCII       04  Quit")
        try:
            action="1" if pending else input("  Studio > ").strip()
            if action in ("4","04","q"): break
            if action in ("2","02"):
                settings.preset=core.number("Preset (0-511)",settings.preset,0,511)
                print(preset(settings.preset)["name"])
                settings.style=core.choose("Style",["dots","glyphs","pixels"],settings.style)
                settings.custom_budget=core.number("Custom dots (0 = preset)",settings.custom_budget,0,None)
                settings.custom_ramp=input("Custom character ramp (blank = preset): ")[:128]
                settings.fps=core.number("FPS",settings.fps,1,60)
                settings.brightness=core.number("Brightness",settings.brightness,.1,3,float)
                settings.contrast=core.number("Contrast",settings.contrast,.1,3,float)
                settings.speed=core.number("Playback speed",settings.speed,.5,2,float)
                settings.volume=core.number("Volume %",round(settings.volume*100),0,100)/100
                settings.loop=core.choose("Loop",["y","n"],"y" if settings.loop else "n")=="y"
                settings.save()
                continue
            if action not in ("1","01","3","03"): continue
            files=pending or [Path(input("  Drop media file: ").strip().strip('"'))]
            pending=[]
            files=[p for p in files if p.is_file()]
            if not files:
                print("  File not found.")
                continue
            if action in ("3","03"):
                opt=core.settings()
                if not core.still(files[0],opt): core.playback(files[0],opt)
            else:
                Player(core,files,settings).run()
                settings.save()
        except (EOFError,KeyboardInterrupt): break
        except Exception as e: print("  Error:",e)
