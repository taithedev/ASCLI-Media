import os
import sys
import re
import math
import time
import shutil
import tempfile
import subprocess
import ctypes
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame
import imageio_ffmpeg
from PIL import Image, ImageOps

VERSION = "3.0.0"
RAMP = " .:-=+*#%@"
ESC = "\x1b["
FF = imageio_ffmpeg.get_ffmpeg_exe()
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

def cmd(args):
    return [FF, "-hide_banner", "-nostdin", *args]

def run(args):
    return subprocess.run(cmd(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=FLAGS)

def checked(args):
    p = run(args)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[-1500:])
    return p.stdout

def terminal():
    if not sys.stdout.isatty():
        raise RuntimeError("Open ASCLI Media in Windows Terminal or a console.")
    if os.name == "nt":
        k = ctypes.windll.kernel32
        k.GetStdHandle.restype = ctypes.c_void_p
        handle = k.GetStdHandle(-11)
        mode = ctypes.c_uint()
        if not k.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode)) or not k.SetConsoleMode(ctypes.c_void_p(handle), mode.value | 4):
            raise RuntimeError("This console does not support ANSI colors. Try Windows Terminal.")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def number(label, default, low, high, cast=int):
    while True:
        try:
            s = input(f"{label} [{default}]: ").strip()
            v = cast(s) if s else default
            if low <= v and (high is None or v <= high):
                return v
        except ValueError:
            pass
        print(f"Enter a number of at least {low}." if high is None else f"Enter a number between {low} and {high}.")

def choose(label, options, default):
    while True:
        v = input(f"{label} ({'/'.join(options)}) [{default}]: ").strip().lower() or default
        if v in options:
            return v

def settings():
    res = number("Res - requested character cells", 6000, 16, None)
    mode = choose("Render mode", ["rgb", "mono", "dots", "blocks"], "rgb")
    ramp = RAMP
    if mode != "blocks":
        ramp = input("Custom characters (dark to bright, Enter for default): ") or (" .oO@" if mode == "dots" else RAMP)
        if not ramp or len(ramp) > 128 or any(not (32 <= ord(c) <= 126) for c in ramp):
            print("Using default ASCII characters.")
            ramp = RAMP
    return dict(res=res, mode=mode, ramp=ramp, fps=number("FPS", 30, 1, 60), bright=number("Brightness", 1.0, 0.1, 3.0, float), contrast=number("Contrast", 1.0, 0.1, 3.0, float), volume=number("Volume %", 80, 0, 100)/100, loop=choose("Loop video", ["y","n"], "n")=="y")

def dimensions(w, h, budget, fit=True):
    ratio = max(0.01, min(100.0, w / max(1,h) * 2.0))
    cols = max(1, min(budget, int(math.sqrt(budget * ratio))))
    rows = max(1, min(budget // cols, int(round(cols / ratio))))
    if fit:
        s = shutil.get_terminal_size((100, 35))
        factor = min(1, max(1,s.columns-1)/cols, max(1,s.lines-3)/rows)
        cols, rows = max(1,int(cols*factor)), max(1,int(rows*factor))
    return cols, rows

def render(data, w, h, opt, ansi=True):
    if len(data) != w*h*3:
        raise ValueError("Invalid RGB frame size")
    ramp, mode = opt["ramp"], opt["mode"]
    lookup = [max(0,min(255,round((i-128)*opt["contrast"]+128)*opt["bright"])) for i in range(256)]
    lookup = [int(v) for v in lookup]
    out = []
    last = None
    for y in range(h):
        for x in range(w):
            i = (y*w+x)*3
            r,g,b = (lookup[data[i]],lookup[data[i+1]],lookup[data[i+2]])
            lum = (54*r+183*g+19*b)//256
            ch = ramp[lum*(len(ramp)-1)//255]
            if mode == "blocks" and ansi:
                ch = "█"
            if ansi and mode != "mono":
                rgb = (r,g,b)
                if rgb != last:
                    out.append(f"{ESC}38;2;{r};{g};{b}m")
                    last = rgb
            out.append(ch)
        if y+1 < h:
            out.append("\n")
    if ansi:
        out.append(ESC+"0m")
    return "".join(out)

def probe(path):
    p = run(["-i", str(path)])
    log = p.stderr.decode("utf-8","replace")
    video = False
    audio = False
    w,h = 640,360
    for line in log.splitlines():
        if "Stream #" not in line:
            continue
        if "Audio:" in line:
            audio = True
        if "Video:" in line and "(attached pic)" not in line and not video:
            video = True
            m = re.search(r"\b(\d{2,6})x(\d{2,6})\b",line)
            if m:
                w,h = map(int,m.groups())
    if not audio and not video:
        raise RuntimeError("No supported audio or video stream found.")
    d = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",log)
    duration = int(d[1])*3600+int(d[2])*60+float(d[3]) if d else 0
    return video,audio,w,h,duration

def frame_args(path, video, w,h,fps):
    if video:
        filters = f"fps={fps},scale={w}:{h}:flags=area"
        select = ["-map","0:v:0","-vf",filters]
    else:
        select = ["-filter_complex",f"[0:a:0]showwaves=s={w}x{h}:mode=line:r={fps}:colors=cyan,format=rgb24[v]","-map","[v]"]
    return ["-loglevel","error","-i",str(path),*select,"-an","-pix_fmt","rgb24","-f","rawvideo","pipe:1"]

def audio_file(path, target):
    checked(["-loglevel","error","-y","-i",str(path),"-map","0:a:0","-vn","-ac","2","-ar","44100","-c:a","pcm_s16le",str(target)])

def key():
    if os.name == "nt":
        import msvcrt
        if msvcrt.kbhit():
            k = msvcrt.getwch()
            if k in ("\x00","\xe0"):
                msvcrt.getwch()
                return ""
            return k.lower()
    return ""

def read_frame(pipe, size):
    buf = bytearray()
    while len(buf)<size:
        b = pipe.read(size-len(buf))
        if not b:
            break
        buf.extend(b)
    return bytes(buf) if len(buf)==size else None

def still(path,opt):
    try:
        with Image.open(path) as im:
            if getattr(im,"n_frames",1)>1:
                return False
            im = ImageOps.exif_transpose(im).convert("RGBA")
            bg = Image.new("RGBA",im.size,(0,0,0,255))
            bg.alpha_composite(im)
            im = bg.convert("RGB")
            w,h = dimensions(*im.size,opt["res"])
            data = im.resize((w,h),Image.Resampling.LANCZOS).tobytes()
            print(ESC+"2J"+ESC+"H"+render(data,w,h,opt))
            print(f"{w*h:,} visible cells | {w} x {h}")
            if choose("Export plain ASCII text",["y","n"],"n")=="y":
                out = Path(input("Output .txt path: ").strip().strip('"'))
                if out.suffix.lower()!=".txt":
                    out = out.with_suffix(".txt")
                ew,eh = dimensions(*im.size,opt["res"],False)
                out.write_text(render(im.resize((ew,eh),Image.Resampling.LANCZOS).tobytes(),ew,eh,opt,False),encoding="utf-8")
                print(f"Saved {out}")
            return True
    except (OSError,ValueError) as e:
        if isinstance(e,Image.UnidentifiedImageError):
            return False
        raise

def playback(path,opt):
    video,audio,iw,ih,duration = probe(path)
    w,h = dimensions(iw,ih,opt["res"])
    fps = opt["fps"]
    volume = opt["volume"]
    muted = False
    with tempfile.TemporaryDirectory(prefix="ascli-") as td:
        wav = Path(td)/"audio.wav"
        if audio:
            print("Preparing audio...")
            audio_file(path,wav)
            pygame.mixer.init(frequency=44100,size=-16,channels=2,buffer=1024)
            pygame.mixer.music.load(str(wav))
            pygame.mixer.music.set_volume(volume)
        try:
            while True:
                p = subprocess.Popen(cmd(frame_args(path,video,w,h,fps)),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS)
                stopped = False
                try:
                    frame = read_frame(p.stdout,w*h*3)
                    if frame is None:
                        raise RuntimeError("Decoder produced no frames.")
                    print(ESC+"2J"+ESC+"H"+ESC+"?25l",end="",flush=True)
                    if audio:
                        pygame.mixer.music.play()
                    start = time.monotonic()
                    paused = False
                    pause_at = 0.0
                    index = 0
                    while frame is not None:
                        target = index/fps
                        while True:
                            k = key()
                            now = time.monotonic()
                            if k in ("q","\x1b"):
                                stopped = True
                                break
                            if k == " ":
                                if paused:
                                    start += now-pause_at
                                    paused = False
                                    if audio: pygame.mixer.music.unpause()
                                else:
                                    pause_at = now
                                    paused = True
                                    if audio: pygame.mixer.music.pause()
                            if k in ("+","=","-"):
                                volume = max(0,min(1,volume+(0.05 if k!="-" else -0.05)))
                            if k=="m":
                                muted = not muted
                            if audio and k in ("+","=","-","m"):
                                pygame.mixer.music.set_volume(0 if muted else volume)
                            if not paused and now-start>=target:
                                break
                            time.sleep(0.008)
                        if stopped:
                            break
                        if time.monotonic()-start-target < max(0.1,2/fps) or index==0:
                            status = f"{target:.1f}s / {duration:.1f}s | {w*h} cells | SPACE pause Q quit M mute +/- volume"
                            width = shutil.get_terminal_size((100,35)).columns-1
                            sys.stdout.write(ESC+"H"+render(frame,w,h,opt)+ "\n"+ESC+"2K"+status[:max(1,width)])
                            sys.stdout.flush()
                        index += 1
                        frame = read_frame(p.stdout,w*h*3)
                    if frame is None and p.wait()!=0:
                        raise RuntimeError("Video decoder failed during playback.")
                finally:
                    if audio: pygame.mixer.music.stop()
                    if p.poll() is None:
                        p.terminate()
                        try: p.wait(timeout=3)
                        except subprocess.TimeoutExpired: p.kill(); p.wait()
                    p.stdout.close()
                    print(ESC+"0m"+ESC+"?25h")
                if stopped or not opt["loop"]:
                    break
        finally:
            if audio:
                pygame.mixer.music.unload()
                pygame.mixer.quit()


def fit_size(w,h,vw,vh):
    if min(w,h,vw,vh)<1:
        raise ValueError("Invalid display size")
    if vw*h <= vh*w:
        return vw,max(1,vw*h//w)
    return max(1,vh*w//h),vh

def dot_grid(w,h,vw,vh,budget=None):
    fw,fh=fit_size(w,h,vw,vh)
    if budget is None or budget>=fw*fh:
        return fw,fh
    budget=max(1,budget)
    step=math.isqrt((fw*fh+budget-1)//budget)
    step=max(1,step)
    while max(1,fw//step)*max(1,fh//step)>budget:
        step+=1
    return max(1,fw//step),max(1,fh//step)

def dot_mask(w,h,step):
    mask=pygame.Surface((w,h))
    mask.fill((0,0,0))
    if step<=2:
        mask.fill((255,255,255))
        return mask
    tile=pygame.Surface((step,step))
    tile.fill((0,0,0))
    pygame.draw.circle(tile,(255,255,255),(step//2,step//2),max(1,(step-1)//2))
    mask.blit(tile,(0,0))
    x=step
    while x<w:
        mask.blit(mask,(x,0),(0,0,min(x,w-x),min(step,h)))
        x*=2
    y=step
    while y<h:
        mask.blit(mask,(0,y),(0,0,w,min(y,h-y)))
        y*=2
    return mask

def dot_surface(frame,w,h,vw,vh,mask_cache):
    source=pygame.image.frombuffer(frame,(w,h),"RGB")
    fw,fh=fit_size(w,h,vw,vh)
    step=min(fw//w,fh//h)
    if step<1:
        return pygame.transform.smoothscale(source,(fw,fh))
    dw,dh=w*step,h*step
    result=pygame.transform.scale(source,(dw,dh))
    if step>2:
        tag=(dw,dh,step)
        if tag not in mask_cache:
            mask_cache.clear()
            mask_cache[tag]=dot_mask(dw,dh,step)
        result.blit(mask_cache[tag],(0,0),special_flags=pygame.BLEND_RGB_MULT)
    return result

def dot_view(path,auto=True):
    try:
        with Image.open(path) as im:
            is_still=getattr(im,"n_frames",1)==1
            if is_still:
                still_image=ImageOps.exif_transpose(im).convert("RGBA")
                bg=Image.new("RGBA",still_image.size,(0,0,0,255))
                bg.alpha_composite(still_image)
                still_image=bg.convert("RGB")
                iw,ih=still_image.size
    except (OSError,ValueError):
        is_still=False
    if not is_still:
        video,audio,iw,ih,duration=probe(path)
    else:
        video,audio,duration=True,False,0
    budget=None if auto else number("Requested dots (no fixed maximum)",250000,1,None)
    fps=30 if auto else number("FPS",30,1,60)
    pygame.display.init()
    pygame.font.init()
    desk=pygame.display.get_desktop_sizes()[0]
    initial=(max(320,int(desk[0]*.9)),max(240,int(desk[1]*.9)))
    screen=pygame.display.set_mode(initial,pygame.RESIZABLE)
    pygame.display.set_caption("ASCLI Media "+VERSION+" | "+("Auto" if auto else "Manual")+" dots")
    w,h=dot_grid(iw,ih,*desk,budget)
    print(f"Requested: {'Auto' if auto else format(budget,',')} | Render grid: {w:,} x {h:,} ({w*h:,} dots)")
    print("Space pause | M mute | +/- volume | F11 fullscreen | Esc quit")
    if is_still:
        first=still_image.resize((w,h),Image.Resampling.LANCZOS).tobytes()
    else:
        first=None
    cache={}
    font=pygame.font.Font(None,24)
    clock=pygame.time.Clock()
    p=None
    loaded=False
    fullscreen=False
    volume=.8
    muted=False
    paused=False
    start=0
    pause_at=0
    frame=first
    index=0
    done=is_still
    with tempfile.TemporaryDirectory(prefix="ascli-dots-") as td:
        try:
            if audio:
                wav=Path(td)/"audio.wav"
                print("Preparing audio...")
                audio_file(path,wav)
                pygame.mixer.init(frequency=44100,size=-16,channels=2,buffer=1024)
                pygame.mixer.music.load(str(wav))
                loaded=True
                pygame.mixer.music.set_volume(volume)
            if not is_still:
                p=subprocess.Popen(cmd(frame_args(path,video,w,h,fps)),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS)
                frame=read_frame(p.stdout,w*h*3)
                if frame is None:
                    raise RuntimeError("Decoder produced no frames.")
                if loaded:
                    pygame.mixer.music.play()
            start=time.monotonic()
            running=True
            while running:
                for event in pygame.event.get():
                    if event.type==pygame.QUIT:
                        running=False
                    elif event.type==pygame.KEYDOWN:
                        if event.key in (pygame.K_ESCAPE,pygame.K_q):
                            running=False
                        elif event.key==pygame.K_F11:
                            fullscreen=not fullscreen
                            screen=pygame.display.set_mode(desk if fullscreen else initial,pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE)
                        elif event.key==pygame.K_SPACE and not done:
                            paused=not paused
                            if paused:
                                pause_at=time.monotonic()
                                if loaded: pygame.mixer.music.pause()
                            else:
                                start+=time.monotonic()-pause_at
                                if loaded: pygame.mixer.music.unpause()
                        elif event.key==pygame.K_m:
                            muted=not muted
                        elif event.key in (pygame.K_PLUS,pygame.K_EQUALS,pygame.K_KP_PLUS,pygame.K_MINUS,pygame.K_KP_MINUS):
                            volume=max(0,min(1,volume+(-.05 if event.key in (pygame.K_MINUS,pygame.K_KP_MINUS) else .05)))
                        if loaded:
                            pygame.mixer.music.set_volume(0 if muted else volume)
                if not running:
                    break
                if not paused and not done:
                    target=int((time.monotonic()-start)*fps)
                    while index<target:
                        nxt=read_frame(p.stdout,w*h*3)
                        if nxt is None:
                            done=True
                            if p.wait()!=0:
                                raise RuntimeError("Video decoder failed during playback.")
                            break
                        frame=nxt
                        index+=1
                        if index%8==0:
                            break
                sw,sh=screen.get_size()
                image=dot_surface(frame,w,h,sw,sh,cache)
                screen.fill((0,0,0))
                screen.blit(image,image.get_rect(center=(sw//2,sh//2)))
                label=font.render(f"{w*h:,} samples | {'AUTO' if auto else 'MANUAL'} | {'Finished' if done and not is_still else 'Paused' if paused else 'F11 fullscreen'}",True,(220,220,220),(0,0,0))
                screen.blit(label,(8,8))
                pygame.display.flip()
                clock.tick(fps if not done else 20)
        finally:
            if p is not None:
                if p.poll() is None:
                    p.terminate()
                    try: p.wait(timeout=3)
                    except subprocess.TimeoutExpired: p.kill(); p.wait()
                p.stdout.close()
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
                if loaded: pygame.mixer.music.unload()
                pygame.mixer.quit()
            pygame.display.quit()
            pygame.font.quit()

def test_dots():
    assert dot_grid(1920,1080,1920,1080)==(1920,1080)
    assert dot_grid(3840,2160,3840,2160,100000000)==(3840,2160)
    dw,dh=dot_grid(1920,1080,1920,1080,10000)
    assert 0<dw*dh<=10000
    assert dot_grid(1920,1080,1920,1080,1)==(1,1)
    os.environ["SDL_VIDEODRIVER"]="dummy"
    pygame.display.init()
    try:
        pygame.display.set_mode((64,48))
        frame=bytes([255,0,0,0,255,0])
        result=dot_surface(frame,2,1,8,4,{})
        assert result.get_size()==(8,4)
        assert result.get_at((2,2))[:3]==(255,0,0)
        assert result.get_at((6,2))[:3]==(0,255,0)
        assert result.get_at((0,0))[:3]==(0,0,0)
        result=dot_surface(frame,2,1,2,1,{})
        assert result.get_at((1,0))[:3]==(0,255,0)
    finally:
        pygame.display.quit()

def self_test():
    test_dots()
    opt=dict(res=1000,mode="rgb",ramp=" .#",bright=1.0,contrast=1.0,fps=10,volume=0.2,loop=False)
    assert dimensions(1920,1080,1000,False)[0]*dimensions(1920,1080,1000,False)[1]<=1000
    assert render(bytes([0,0,0,255,255,255]),2,1,opt,False)==" #"
    assert "\x1b[38;2;255;0;0m" in render(bytes([255,0,0]),1,1,opt)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"test.mp4"
        checked(["-loglevel","error","-y","-f","lavfi","-i","testsrc=size=64x48:rate=10","-f","lavfi","-i","sine=frequency=440:sample_rate=44100","-t","1","-c:v","mpeg4","-pix_fmt","yuv420p","-c:a","aac",str(p)])
        v,a,w,h,d=probe(p)
        assert (v,a,w,h)==(True,True,64,48)
        raw=checked(frame_args(p,True,16,8,10))
        assert len(raw)==16*8*3*10
        wav=Path(td)/"a.wav"
        audio_file(p,wav)
        assert wav.stat().st_size>10000
        waveform=checked(frame_args(wav,False,16,8,10))
        assert len(waveform)>=16*8*3
        os.environ["SDL_AUDIODRIVER"]="dummy"
        pygame.mixer.init(frequency=44100,size=-16,channels=2)
        pygame.mixer.music.load(str(wav))
        pygame.mixer.music.play()
        assert pygame.mixer.music.get_busy()
        pygame.mixer.music.stop()
        pygame.mixer.music.unload()
        pygame.mixer.quit()
    print("ASCLI Media self-test passed (RGB, decoder, waveform, audio mixer).")

def main():
    if "--self-test" in sys.argv:
        self_test()
        from studio.presets import self_test as studio_test
        studio_test()
        return
    terminal()
    from studio.launcher import launch
    if "--legacy" not in sys.argv:
        launch(sys.modules[__name__])
        return
    print(f"{ESC}38;2;100;220;255mASCLI MEDIA {VERSION}{ESC}0m | By Zuzify")
    pending = next((x for x in sys.argv[1:] if not x.startswith("--")), "")
    while True:
        path = pending or input("\nDrop a photo, video or audio file here (Q to exit): ").strip().strip('"')
        pending=""
        if path.lower()=="q":
            break
        if not Path(path).is_file():
            print("File not found.")
            continue
        try:
            mode=choose("Mode",["auto","manual","terminal"],"auto")
            if mode in ("auto","manual"):
                dot_view(Path(path),mode=="auto")
            else:
                opt=settings()
                if not still(Path(path),opt):
                    playback(Path(path),opt)
        except KeyboardInterrupt:
            print("\nStopped.")
        except Exception as e:
            print(f"\nError: {e}")

if __name__=="__main__":
    main()
