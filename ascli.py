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
from dataclasses import dataclass

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame
import imageio_ffmpeg
from PIL import Image, ImageOps

VERSION = "2.2.0"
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
        select = ["-map","0:V:0","-vf",filters]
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

def export_ascii(path, text):
    """Create a new text export; never replace an existing file."""
    with path.open("x", encoding="utf-8") as stream:
        stream.write(text)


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
                name = input("Output .txt path: ").strip().strip('"')
                if not name:
                    raise ValueError("Choose an output filename.")
                out = Path(name)
                if out.suffix.lower()!=".txt":
                    out = out.with_suffix(".txt")
                ew,eh = dimensions(*im.size,opt["res"],False)
                export_ascii(out, render(im.resize((ew,eh),Image.Resampling.LANCZOS).tobytes(),ew,eh,opt,False))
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

PALETTES = ("source", "mono", "ice", "amber")
TINTS = {"ice": (104, 201, 255), "amber": (255, 174, 72)}


@dataclass
class DotStyle:
    size: int = 90
    palette: str = "source"
    angle: int = 0
    spin: bool = False
    shaped: bool = False


def dot_mask(w,h,step,style,phase):
    mask=pygame.Surface((w,h),depth=32)
    mask.fill((0,0,0))
    # Four phase-offset marks repeat in a tile: the media and dot grid stay put.
    tile=pygame.Surface((step*2,step*2),depth=32)
    tile.fill((0,0,0))
    for j in range(4):
        radius=(step-1)*max(10,style.size)/200
        cx=(j%2)*step+(step-1)/2
        cy=(j//2)*step+(step-1)/2
        theta=math.radians(style.angle if not style.spin else style.angle+(phase if j%2==0 else -phase)+j*45)
        a,b=math.cos(theta),math.sin(theta)
        points=[]
        for k in range(24):
            t=k*math.tau/24
            x,y=radius*math.cos(t),radius*(.54 if style.shaped else 1)*math.sin(t)
            points.append((round(cx+a*x-b*y),round(cy+b*x+a*y)))
        pygame.draw.polygon(tile,(255,255,255),points)
    n=step*2
    mask.blit(tile,(0,0))
    x=n
    while x<w:
        mask.blit(mask,(x,0),(0,0,min(x,w-x),min(n,h)))
        x*=2
    y=n
    while y<h:
        mask.blit(mask,(0,y),(0,0,w,min(y,h-y)))
        y*=2
    return mask


def draw_dots(source,w,h,step,style,seconds,cache):
    if style.palette!="source":
        source=pygame.transform.grayscale(source)
        if style.palette in TINTS:
            source.fill(TINTS[style.palette],special_flags=pygame.BLEND_RGB_MULT)
    dw,dh=w*step,h*step
    result=pygame.transform.scale(source,(dw,dh)) if step>1 else source.copy()
    if step>2:
        phase=int(seconds*24)%24*15 if style.spin else 0
        tag=(dw,dh,step,style.size,style.angle,style.spin,style.shaped,phase)
        if tag not in cache:
            cache.clear()
            cache[tag]=dot_mask(dw,dh,step,style,phase)
        result.blit(cache[tag],(0,0),special_flags=pygame.BLEND_RGB_MULT)
    return result


def dot_surface(frame,w,h,vw,vh,mask_cache,style=None,seconds=0,budget=None):
    style=style or DotStyle()
    source=pygame.image.frombuffer(frame,(w,h),"RGB")
    fw,fh=fit_size(w,h,vw,vh)
    dw,dh=dot_grid(w,h,fw,fh,budget)
    step=max(1,min(fw//dw,fh//dh))
    if (dw,dh)!=(w,h):
        source=pygame.transform.smoothscale(source,(dw,dh))
    return draw_dots(source,dw,dh,step,style,seconds,mask_cache)


def rgba_on_black(source):
    source=ImageOps.exif_transpose(source).convert("RGBA")
    background=Image.new("RGBA",source.size,(0,0,0,255))
    background.alpha_composite(source)
    return background.convert("RGB")


def export_layout(w,h,columns,pitch,available=None):
    rows=max(1,(columns*h+w//2)//w)
    width,height=columns*pitch,rows*pitch
    # SDL takes signed int dimensions and pitch; protect the conversion before allocating.
    if width>536870911 or height>2147483647:
        raise ValueError("This image exceeds the renderer's addressable dimensions.")
    if available is not None and (32*width*height+16*columns*rows)>available*3//4:
        raise ValueError("Not enough available memory for that render. Reduce columns or cell size.")
    return columns,rows,width,height


def available_memory():
    if os.name=="nt":
        class Status(ctypes.Structure):
            _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(key,ctypes.c_ulonglong) for key in
                ("total","available","page_total","page_available","virtual_total","virtual_available","extended")]
        info=Status()
        info.length=ctypes.sizeof(info)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
            return int(info.available)
    else:
        values=[]
        try:
            values.append(os.sysconf("SC_AVPHYS_PAGES")*os.sysconf("SC_PAGE_SIZE"))
        except (OSError,ValueError,AttributeError):
            pass
        try:
            limit=Path("/sys/fs/cgroup/memory.max").read_text().strip()
            if limit!="max":
                values.append(max(0,int(limit)-int(Path("/sys/fs/cgroup/memory.current").read_text())))
        except (OSError,ValueError):
            pass
        if values:
            return min(values)


def export_dots(path):
    still_file=False
    try:
        with Image.open(path) as im:
            still_file=getattr(im,"n_frames",1)==1
            if still_file:
                still_image=rgba_on_black(im)
                iw,ih=still_image.size
    except (OSError,ValueError):
        pass
    if not still_file:
        video,audio,iw,ih,duration=probe(path)
    columns=number("Dot columns (no fixed maximum)", min(iw,1920), 1,None)
    pitch=number("Cell size in output pixels", 1,1,None)
    style=DotStyle(size=number("Dot diameter %",90,10,100),
        palette=choose("Color palette",list(PALETTES),"source"),
        angle=number("Dot angle",0,0,359))
    style.spin=not still_file and choose("Spin individual dots",["y","n"],"n")=="y"
    style.shaped=bool(style.angle or style.spin)
    cols,rows,ow,oh=export_layout(iw,ih,columns,pitch,available_memory())
    ext=".png" if still_file else ".mp4"
    target=Path(input(f"Output path [{path.stem}-dots{ext}]: ").strip().strip('"') or str(path.with_name(path.stem+"-dots"+ext)))
    if target.suffix.lower()!=ext:
        raise ValueError(f"Choose a {ext} output path.")
    if target.exists():
        raise FileExistsError("That output already exists. Choose another name.")
    print(f"Exporting {cols:,} × {rows:,} ({cols*rows:,} samples) as {ow:,} × {oh:,} pixels")
    with tempfile.TemporaryDirectory(prefix=".ascli-export-",dir=target.parent) as td:
        out=Path(td)/("render"+ext)
        if still_file:
            rgba=still_image.resize((cols,rows),Image.Resampling.LANCZOS)
            source=pygame.image.frombuffer(rgba.tobytes(),(cols,rows),"RGB")
            pygame.image.save(draw_dots(source,cols,rows,pitch,style,0,{}),str(out))
        else:
            fps=number("Export FPS",30,1,60)
            encode_video(path,out,video,audio,cols,rows,pitch,fps,style)
        # Open exclusively so another process cannot silently replace an existing file.
        with out.open("rb") as source, target.open("xb") as dest:
            try:
                shutil.copyfileobj(source,dest)
                dest.flush()
            except BaseException:
                dest.close()
                target.unlink(missing_ok=True)
                raise
    print(f"Saved {target.resolve()}")


def encode_video(path,out,video,audio,cols,rows,pitch,fps,style):
    width,height=cols*pitch,rows*pitch
    args=["-loglevel","error","-y","-f","rawvideo","-pixel_format","rgb24",
          "-video_size",f"{width}x{height}","-framerate",str(fps),"-i","pipe:0"]
    if audio:
        args+=["-i",str(path),"-map","0:v:0","-map","1:a:0","-c:a","aac","-shortest"]
    else:
        args+=["-map","0:v:0"]
    args+=["-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2","-c:v","libx264","-preset","fast",
           "-crf","15","-pix_fmt","yuv420p","-movflags","+faststart",str(out)]
    cache={}
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(cmd(frame_args(path,video,cols,rows,fps)),stdout=subprocess.PIPE,
                              stderr=errors,creationflags=FLAGS) as reader:
            with subprocess.Popen(cmd(args),stdin=subprocess.PIPE,stderr=errors,creationflags=FLAGS) as writer:
                count=0
                try:
                    while True:
                        frame=read_frame(reader.stdout,cols*rows*3)
                        if frame is None:
                            break
                        source=pygame.image.frombuffer(frame,(cols,rows),"RGB")
                        image=draw_dots(source,cols,rows,pitch,style,count/fps,cache)
                        writer.stdin.write(pygame.image.tobytes(image,"RGB"))
                        count+=1
                    writer.stdin.close()
                    if reader.wait() or writer.wait() or not count:
                        raise RuntimeError("No complete video export was produced.")
                except (BrokenPipeError,RuntimeError):
                    errors.seek(0)
                    details=errors.read(4096).decode("utf-8","replace").strip()
                    # Context exit may close an input pipe which already failed.
                    try:
                        writer.stdin.close()
                    except BrokenPipeError:
                        pass
                    raise RuntimeError(details or "FFmpeg could not encode this export.") from None
                finally:
                    for process in (reader,writer):
                        if process.poll() is None:
                            process.terminate()

def dot_view(path,auto=True):
    try:
        with Image.open(path) as im:
            is_still=getattr(im,"n_frames",1)==1
            if is_still:
                still_image=rgba_on_black(im)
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
    w,h=fit_size(iw,ih,*desk)
    live_w,live_h=dot_grid(w,h,*screen.get_size(),budget)
    print(f"Requested: {'Auto' if auto else format(budget,',')} | Visible grid: {live_w:,} x {live_h:,} ({live_w*live_h:,} dots)")
    print("Space pause | M mute | +/- volume | F11 fullscreen | Esc quit")
    print("Left/Right density | Up/Down dot size | C color | [ / ] angle | R spin | D reset")
    if is_still:
        first=still_image.resize((w,h),Image.Resampling.LANCZOS).tobytes()
    else:
        first=None
    cache={}
    style=DotStyle()
    live_budget=budget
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
                try:
                    audio_file(path,wav)
                    pygame.mixer.init(frequency=44100,size=-16,channels=2,buffer=1024)
                    pygame.mixer.music.load(str(wav))
                    pygame.mixer.music.set_volume(volume)
                    loaded=True
                except (RuntimeError,OSError,pygame.error) as exc:
                    print(f"Audio unavailable; continuing silently: {exc}")
                    pygame.mixer.quit()
            if not is_still:
                p=subprocess.Popen(cmd(frame_args(path,video,w,h,fps)),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS)
                frame=read_frame(p.stdout,w*h*3)
                if frame is None:
                    raise RuntimeError("Decoder produced no frames.")
                if loaded:
                    pygame.mixer.music.play()
            start=time.monotonic()
            running=True
            prior_key=None
            image=None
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
                        elif event.key in (pygame.K_LEFT,pygame.K_RIGHT):
                            full=math.prod(fit_size(w,h,*screen.get_size()))
                            current=min(full,live_budget if live_budget is not None else full)
                            live_budget=max(1,current//2) if event.key==pygame.K_LEFT else min(full,current*2)
                        elif event.key in (pygame.K_UP,pygame.K_DOWN):
                            style.size=max(10,min(100,style.size+(5 if event.key==pygame.K_UP else -5)))
                            if live_budget is None or live_budget>=math.prod(fit_size(w,h,*screen.get_size()))//4:
                                live_budget=max(1,math.prod(fit_size(w,h,*screen.get_size()))//16)
                        elif event.key==pygame.K_c:
                            style.palette=PALETTES[(PALETTES.index(style.palette)+1)%len(PALETTES)]
                        elif event.key in (pygame.K_LEFTBRACKET,pygame.K_RIGHTBRACKET,pygame.K_r):
                            style.shaped=True
                            if event.key==pygame.K_r:
                                style.spin=not style.spin
                            else:
                                style.angle=(style.angle+(15 if event.key==pygame.K_RIGHTBRACKET else -15))%360
                            if live_budget is None or live_budget>=math.prod(fit_size(w,h,*screen.get_size()))//4:
                                live_budget=max(1,math.prod(fit_size(w,h,*screen.get_size()))//16)
                        elif event.key==pygame.K_d:
                            live_budget=budget
                            style=DotStyle()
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
                fx_time=(pause_at if paused else time.monotonic())-start
                draw_key=(sw,sh,index,live_budget,style.size,style.palette,style.angle,style.spin,style.shaped,
                          int(fx_time*24) if style.spin else 0)
                if draw_key!=prior_key:
                    image=dot_surface(frame,w,h,sw,sh,cache,style,fx_time,live_budget)
                    prior_key=draw_key
                shown=math.prod(dot_grid(w,h,sw,sh,live_budget))
                screen.fill((0,0,0))
                screen.blit(image,image.get_rect(center=(sw//2,sh//2)))
                label=font.render(f"{shown:,} dots | Size {style.size}% | {style.palette} | {style.angle}° {'spin' if style.spin else ''}",True,(220,220,220),(0,0,0))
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
        result=dot_surface(frame,2,1,8,4,{},budget=2)
        assert result.get_size()==(8,4)
        assert result.get_at((2,2))[:3]==(255,0,0)
        assert result.get_at((6,2))[:3]==(0,255,0)
        assert result.get_at((0,0))[:3]==(0,0,0)
        result=dot_surface(frame,2,1,2,1,{})
        assert result.get_at((1,0))[:3]==(0,255,0)
        assert dot_surface(frame,2,1,2,1,{},DotStyle(palette="mono")).get_at((0,0)).r > 0
        tint=dot_surface(frame,2,1,2,1,{},DotStyle(palette="ice")).get_at((0,0))
        assert tint.r<tint.g<tint.b
        plain=bytes([255]*6)
        spin=DotStyle(spin=True,shaped=True)
        rgba=lambda surf:pygame.image.tobytes(surf,"RGB")
        cache={}
        before=dot_surface(plain,2,1,32,16,cache,spin,0,2)
        after=dot_surface(plain,2,1,32,16,cache,spin,.25,2)
        assert rgba(before)!=rgba(after) and len(cache)==1
        assert rgba(before.subsurface((0,0,16,16)))!=rgba(before.subsurface((16,0,16,16)))
        small=dot_surface(plain,2,1,32,16,{},DotStyle(size=25),0,2)
        assert rgba(small).count(255)<rgba(before).count(255)
        assert export_layout(4096,2160,8192,1)==(8192,4320,8192,4320)
        try:
            export_layout(1920,1080,50000,4,64*1024**2)
        except ValueError as exc:
            assert "memory" in str(exc)
        else:
            raise AssertionError("A clearly unsafe export should be refused")
        with tempfile.TemporaryDirectory() as td:
            high=pygame.Surface((4097,2049),depth=24)
            high.fill((20,90,180))
            high_png=Path(td)/"above-4k.png"
            pygame.image.save(draw_dots(high,*high.get_size(),1,DotStyle(),0,{}),str(high_png))
            with Image.open(high_png) as im:
                assert im.size==(4097,2049) and im.getpixel((4096,2048))==(20,90,180)
    finally:
        pygame.display.quit()

def self_test():
    test_dots()
    with tempfile.TemporaryDirectory() as td:
        text_path=Path(td)/'export.txt'
        export_ascii(text_path,'first')
        try:
            export_ascii(text_path,'second')
        except FileExistsError:
            pass
        else:
            raise AssertionError('Existing ASCII export must be preserved')
        assert text_path.read_text(encoding='utf-8')=='first'
    assert '0:V:0' in frame_args('input.mp4',True,16,8,10)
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
        cover=Path(td)/"cover.jpg"
        covered=Path(td)/"covered.mp4"
        checked(["-loglevel","error","-f","lavfi","-i","color=red:size=16x16","-frames:v","1","-threads","1",str(cover)])
        checked(["-loglevel","error","-f","lavfi","-i","color=blue:size=32x24:rate=5:duration=1","-i",str(cover),"-map","0:v:0","-map","1:v:0","-c:v:0","mpeg4","-c:v:1","mjpeg","-disposition:v:1","attached_pic",str(covered)])
        assert probe(covered)[:4]==(True,False,32,24)
        motion=checked(frame_args(covered,True,16,8,5))
        assert len(motion)==16*8*3*5 and motion[2]>150 and motion[0]<50
        wav=Path(td)/"a.wav"
        audio_file(p,wav)
        assert wav.stat().st_size>10000
        waveform=checked(frame_args(wav,False,16,8,10))
        assert len(waveform)>=16*8*3
        export=Path(td)/"styled.mp4"
        encode_video(p,export,True,True,17,9,3,10,DotStyle(palette="amber",spin=True,shaped=True))
        assert probe(export)[:4]==(True,True,52,28)
        frames=checked(frame_args(export,True,52,28,10))
        assert len(frames)==52*28*3*10
        os.environ["SDL_AUDIODRIVER"]="dummy"
        pygame.mixer.init(frequency=44100,size=-16,channels=2)
        pygame.mixer.music.load(str(wav))
        pygame.mixer.music.play()
        assert pygame.mixer.music.get_busy()
        pygame.mixer.music.stop()
        pygame.mixer.music.unload()
        pygame.mixer.quit()
    print("ASCLI Media self-test passed (dot effects, above-4K PNG, MP4 export, decoder, waveform, audio mixer).")

def main():
    if "--self-test" in sys.argv:
        self_test()
        return
    terminal()
    print(f"{ESC}38;2;100;220;255mASCLI MEDIA {VERSION}{ESC}0m | By Zuzify")
    pending = sys.argv[1] if len(sys.argv)>1 else ""
    while True:
        path = pending or input("\nDrop a photo, video or audio file here (Q to exit): ").strip().strip('"')
        pending=""
        if path.lower()=="q":
            break
        if not Path(path).is_file():
            print("File not found.")
            continue
        try:
            mode=choose("Mode",["auto","manual","terminal","export"],"auto")
            if mode in ("auto","manual"):
                dot_view(Path(path),mode=="auto")
            elif mode=="export":
                export_dots(Path(path))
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
