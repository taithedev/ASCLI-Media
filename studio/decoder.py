import queue
import threading
import subprocess
from PIL import Image, ImageOps

def inspect(core,path):
    try:
        with Image.open(path) as img:
            if getattr(img,"n_frames",1)==1:
                img=ImageOps.exif_transpose(img).convert("RGBA")
                bg=Image.new("RGBA",img.size,(0,0,0,255))
                bg.alpha_composite(img)
                return True,False,*img.size,0,bg.convert("RGB")
    except OSError:
        pass
    v,a,w,h,d=core.probe(path)
    return v,a,w,h,d,None

def prepare_audio(core,path,target,speed):
    core.checked(["-loglevel","error","-y","-i",str(path),"-map","0:a:0","-vn","-af",f"atempo={speed}","-ac","2","-ar","44100","-c:a","libvorbis",str(target)])

class Decoder:
    def __init__(self,core,path,video,w,h,fps,offset):
        args=core.frame_args(path,video,w,h,fps)
        if offset:
            at=args.index("-i")
            args[at:at]=["-ss",str(offset)]
        self.process=subprocess.Popen(core.cmd(args),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=core.FLAGS)
        self.frames=queue.Queue(maxsize=4)
        self.stop=threading.Event()
        self.ended=False
        self.error=None
        self.thread=threading.Thread(target=self.read,args=(core,w*h*3),daemon=True)
        self.thread.start()

    def read(self,core,size):
        try:
            while not self.stop.is_set():
                data=core.read_frame(self.process.stdout,size)
                if data is None:
                    if self.process.wait()!=0 and not self.stop.is_set():
                        self.error="FFmpeg decoder failed."
                    break
                while not self.stop.is_set():
                    try:
                        self.frames.put(data,timeout=.05)
                        break
                    except queue.Full:
                        pass
        except (OSError,ValueError) as e:
            if not self.stop.is_set(): self.error=str(e)
        finally:
            self.ended=True

    def close(self):
        self.stop.set()
        if self.process.poll() is None:
            self.process.terminate()
            try: self.process.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.thread.join(timeout=1)
        self.process.stdout.close()
