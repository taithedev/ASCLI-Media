import time
import tempfile
import queue
import threading
from pathlib import Path
import pygame
from studio.decoder import inspect, prepare_audio, Decoder
from studio.renderer import render, export_text
from studio.state import clamp, stamp
from studio.presets import preset

BG=(12,14,18)
PANEL=(24,28,35)
FG=(232,236,243)
DIM=(148,158,175)
ACC=(108,218,190)

class Player:
    def __init__(self,core,files,settings):
        self.core,self.files,self.s=core,files,settings
        self.index=0
        self.full=False
        self.muted=False
        self.paused=False
        self.running=True
        self.dec=None
        self.frame=None
        self.image=None
        self.cache={}
        self.pos=0.
        self.started=0.
        self.waiting=True
        self.finished=False
        self.drag=None
        self.message=""
        self.audio=False
        self.info=None
        self.pending=None
        self.generation=0
        self.overlay=True
        self.last_input=time.monotonic()
        self.workers=[]
        self.buttons={}
        self.timeline=pygame.Rect(0,0,0,0)
        self.volume=pygame.Rect(0,0,0,0)

    def stop_decoder(self):
        if self.dec: self.dec.close()
        self.dec=None
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()

    def load(self):
        self.stop_decoder()
        self.generation+=1
        token=self.generation
        self.info=None
        self.frame=self.image=None
        self.pos=0.
        self.finished=False
        self.paused=False
        self.waiting=True
        self.message="Analyzing media..."
        path=self.files[self.index]
        speed=self.s.speed
        dest=Path(self.tmp.name)/f"audio-{token}.ogg"
        self.pending=queue.Queue()
        out=self.pending
        def work():
            try:
                info=inspect(self.core,path)
                if info[1]: prepare_audio(self.core,path,dest,speed)
                out.put((info,dest,None))
            except Exception as e: out.put((None,None,str(e)))
        t=threading.Thread(target=work,daemon=True)
        self.workers.append(t)
        t.start()

    def prepared(self):
        if self.pending is None: return
        try: info,audio,error=self.pending.get_nowait()
        except queue.Empty: return
        self.pending=None
        if error:
            self.message=error
            self.waiting=False
            return
        self.info=info
        self.audio_path=audio
        self.audio=info[1]
        if self.audio and not pygame.mixer.get_init():
            try: pygame.mixer.init(frequency=44100,size=-16,channels=2,buffer=1024)
            except pygame.error:
                self.audio=False
                self.message="Audio device unavailable; playing silently."
        self.seek(0)

    def seek(self,value):
        if self.info is None: return
        self.stop_decoder()
        video,a,iw,ih,duration,still=self.info
        self.pos=clamp(value,0,max(0,duration-.05)) if duration else max(0,value)
        self.offset=self.pos
        desk=pygame.display.get_desktop_sizes()[0]
        budget=self.s.custom_budget or preset(self.s.preset)["budget"]
        if self.s.style=="glyphs": budget=min(budget or 24000,24000)
        self.w,self.h=self.core.dot_grid(iw,ih,*desk,budget)
        self.cache.clear()
        self.image=None
        self.frame=None
        self.frame_index=-1
        self.finished=False
        if still is not None:
            self.frame=still.resize((self.w,self.h)).tobytes()
            self.waiting=False
            return
        self.dec=Decoder(self.core,self.files[self.index],video,self.w,self.h,self.s.fps,self.pos)
        self.waiting=True

    def current(self):
        if not self.waiting and not self.paused and not self.finished and self.dec:
            return self.offset+(time.monotonic()-self.started)*self.s.speed
        return self.pos

    def set_volume(self,v):
        self.s.volume=clamp(v,0,1)
        if pygame.mixer.get_init(): pygame.mixer.music.set_volume(0 if self.muted else self.s.volume)

    def toggle(self):
        if self.info is None or self.info[-1] is not None: return
        if self.finished:
            self.paused=False
            self.seek(0)
            return
        if self.waiting: self.paused=not self.paused; return
        self.pos=self.current()
        self.paused=not self.paused
        if self.paused:
            if self.audio: pygame.mixer.music.pause()
        else:
            self.started=time.monotonic()-(self.pos-self.offset)/self.s.speed
            if self.audio: pygame.mixer.music.unpause()

    def update(self):
        self.prepared()
        if not self.dec: return
        if self.waiting:
            try: data=self.dec.frames.get_nowait()
            except queue.Empty:
                if self.dec.ended:
                    self.message=self.dec.error or "No frames decoded."
                    self.waiting=False
                    self.finished=True
                return
            self.frame=data
            self.image=None
            self.frame_index=0
            self.started=time.monotonic()
            self.waiting=False
            if self.audio:
                try:
                    pygame.mixer.music.load(str(self.audio_path))
                    self.set_volume(self.s.volume)
                    pygame.mixer.music.play(start=self.offset/self.s.speed)
                    if self.paused: pygame.mixer.music.pause()
                except pygame.error as e:
                    self.audio=False
                    self.message=str(e)
            return
        if self.paused or self.finished: return
        self.pos=self.current()
        target=int((self.pos-self.offset)*self.s.fps)
        for _ in range(min(12,max(0,target-self.frame_index))):
            try: data=self.dec.frames.get_nowait()
            except queue.Empty: break
            self.frame=data
            self.image=None
            self.frame_index+=1
        if self.dec.ended and self.dec.frames.empty():
            duration=self.info[4]
            if self.dec.error or not duration or self.pos>=duration-.08:
                self.pos=duration or self.pos
                self.finished=True
                if self.audio: pygame.mixer.music.stop()
                if self.dec.error: self.message=self.dec.error
                elif self.s.loop: self.seek(0)
                elif self.index+1<len(self.files):
                    self.index+=1
                    self.load()

    def change_style(self):
        self.s.style=["dots","glyphs","pixels"][(["dots","glyphs","pixels"].index(self.s.style)+1)%3]
        self.seek(self.current())

    def next_preset(self,step=1):
        self.s.preset=(self.s.preset+step)%512
        self.s.style=preset(self.s.preset)["style"]
        self.s.custom_budget=0
        self.s.custom_ramp=""
        self.seek(self.current())

    def fullscreen(self):
        self.full=not self.full
        if self.full:
            self.window=self.screen.get_size()
            self.screen=pygame.display.set_mode((0,0),pygame.FULLSCREEN)
        else:
            self.screen=pygame.display.set_mode(self.window,pygame.RESIZABLE)
        self.image=None
        self.cache.clear()

    def export(self,text=False):
        if self.frame is None: return
        dest=Path.home()/"ASCLI Exports"
        dest.mkdir(exist_ok=True)
        target=dest/(f"ascli-{time.time_ns()}"+(".txt" if text else ".png"))
        if text: export_text(self.frame,self.w,self.h,self.s,target)
        else:
            if self.image is None: self.draw()
            pygame.image.save(self.image,str(target))
        self.message=f"Saved {target.name}"

    def go(self,step):
        if self.files:
            self.index=(self.index+step)%len(self.files)
            self.load()

    def event(self,e):
        if e.type==pygame.QUIT: self.running=False
        if e.type in (pygame.MOUSEMOTION,pygame.MOUSEBUTTONDOWN,pygame.KEYDOWN):
            self.last_input=time.monotonic()
        if e.type==pygame.VIDEORESIZE: self.image=None
        if e.type==pygame.DROPFILE:
            p=Path(e.file)
            if p.is_file():
                self.files.append(p)
                self.index=len(self.files)-1
                self.load()
        if e.type==pygame.KEYDOWN:
            k=e.key
            if k==pygame.K_ESCAPE:
                if self.full: self.fullscreen()
                else: self.running=False
            elif k==pygame.K_F11: self.fullscreen()
            elif k==pygame.K_SPACE: self.toggle()
            elif k==pygame.K_LEFT: self.seek(self.current()-5)
            elif k==pygame.K_RIGHT: self.seek(self.current()+5)
            elif k in (pygame.K_UP,pygame.K_EQUALS,pygame.K_KP_PLUS): self.set_volume(self.s.volume+.05)
            elif k in (pygame.K_DOWN,pygame.K_MINUS,pygame.K_KP_MINUS): self.set_volume(self.s.volume-.05)
            elif k==pygame.K_m: self.muted=not self.muted; self.set_volume(self.s.volume)
            elif k==pygame.K_p: self.next_preset()
            elif k==pygame.K_o: self.next_preset(-1)
            elif k==pygame.K_r: self.change_style()
            elif k==pygame.K_l: self.s.loop=not self.s.loop
            elif k==pygame.K_h: self.overlay=not self.overlay; self.image=None
            elif k==pygame.K_n: self.go(1)
            elif k==pygame.K_b: self.go(-1)
            elif k==pygame.K_s: self.export()
            elif k==pygame.K_t: self.export(True)
            elif k in (pygame.K_1,pygame.K_2):
                self.s.brightness=clamp(self.s.brightness+(.1 if k==pygame.K_2 else -.1),.1,3)
                self.image=None
            elif k in (pygame.K_3,pygame.K_4):
                self.s.contrast=clamp(self.s.contrast+(.1 if k==pygame.K_4 else -.1),.1,3)
                self.image=None
        if e.type==pygame.MOUSEBUTTONDOWN and e.button==1:
            if self.timeline.inflate(0,16).collidepoint(e.pos) and self.info and self.info[4]:
                self.drag="seek"
                self.drag_pos=e.pos[0]
            elif self.volume.inflate(0,16).collidepoint(e.pos):
                self.drag="volume"
                self.set_volume((e.pos[0]-self.volume.x)/max(1,self.volume.w))
            else:
                for rect,fn in self.buttons.values():
                    if rect.collidepoint(e.pos): fn(); break
        if e.type==pygame.MOUSEMOTION:
            if self.drag=="seek": self.drag_pos=e.pos[0]
            elif self.drag=="volume": self.set_volume((e.pos[0]-self.volume.x)/max(1,self.volume.w))
        if e.type==pygame.MOUSEBUTTONUP and e.button==1:
            if self.drag=="seek" and self.info:
                self.seek(clamp((e.pos[0]-self.timeline.x)/max(1,self.timeline.w),0,1)*self.info[4])
            self.drag=None

    def label(self,t,x,y,color=FG,large=False):
        img=(self.big if large else self.font).render(str(t),True,color)
        self.screen.blit(img,(x,y))

    def button(self,name,x,y,w,fn):
        rect=pygame.Rect(x,y,w,30)
        pygame.draw.rect(self.screen,ACC if rect.collidepoint(pygame.mouse.get_pos()) else PANEL,rect,border_radius=5)
        color=BG if rect.collidepoint(pygame.mouse.get_pos()) else FG
        self.label(name,x+8,y+6,color)
        self.buttons[name]=(rect,fn)

    def bar(self,rect,fraction):
        pygame.draw.rect(self.screen,(56,65,79),rect,border_radius=3)
        f=clamp(fraction,0,1)
        pygame.draw.rect(self.screen,ACC,(rect.x,rect.y,int(rect.w*f),rect.h),border_radius=3)
        pygame.draw.circle(self.screen,FG,(rect.x+int(rect.w*f),rect.centery),5)

    def draw(self):
        w,h=self.screen.get_size()
        controls=self.overlay and (not self.full or self.paused or self.waiting or time.monotonic()-self.last_input<3)
        top=56 if controls else 0
        bottom=122 if controls else 0
        area=(max(1,w-16),max(1,h-top-bottom))
        self.screen.fill(BG)
        if self.frame is not None:
            key=(area,self.s.style,self.s.preset,self.s.brightness,self.s.contrast)
            if self.image is None or key!=getattr(self,"image_key",None):
                self.image=render(self.core,self.frame,self.w,self.h,area,self.s,self.cache)
                self.image_key=key
            self.screen.blit(self.image,self.image.get_rect(center=(w//2,top+area[1]//2)))
        if self.waiting or self.frame is None:
            msg=self.message or "Loading..."
            self.label(msg[:100],16,h//2,FG,True)
        self.buttons={}
        self.timeline=pygame.Rect(0,0,0,0)
        self.volume=pygame.Rect(0,0,0,0)
        if not controls: return
        pygame.draw.rect(self.screen,PANEL,(0,0,w,52))
        self.label("ASCLI / STUDIO",16,7,ACC,True)
        self.label(self.files[self.index].name[:max(8,(w-32)//9)],16,32,DIM)
        pygame.draw.rect(self.screen,BG,(0,h-bottom,w,bottom))
        duration=self.info[4] if self.info else 0
        current=self.current()
        if self.drag=="seek": current=clamp((self.drag_pos-16)/max(1,w-32),0,1)*duration
        self.timeline=pygame.Rect(16,h-105,max(1,w-32),6)
        self.bar(self.timeline,current/duration if duration else 0)
        self.label(f"{stamp(current)} / {stamp(duration)}",16,h-91,DIM)
        self.label(f"Preset {self.s.preset:03}  |  {self.s.style.upper()}  |  {preset(self.s.preset)['palette']}  |  {self.index+1}/{len(self.files)}",16,h-71,DIM)
        y=h-43
        items=[("Play" if self.paused or self.finished else "Pause",65,self.toggle),("-5s",47,lambda:self.seek(self.current()-5)),("+5s",47,lambda:self.seek(self.current()+5)),("Mute" if not self.muted else "Sound",60,lambda:self.event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_m))),("Style",56,self.change_style),("Preset",62,self.next_preset),("Full",49,self.fullscreen),("Save",50,self.export)]
        x=16
        for name,width,fn in items:
            if x+width>w-8: break
            self.button(name,x,y,width,fn)
            x+=width+5
        if w>=660:
            self.volume=pygame.Rect(w-125,h-26,90,6)
            self.label(f"{round(self.s.volume*100)}%",w-125,h-45,DIM)
            self.bar(self.volume,0 if self.muted else self.s.volume)
        if self.message and not self.waiting: self.label(self.message[:max(8,(w-32)//9)],16,60,ACC)

    def run(self):
        pygame.display.init()
        pygame.font.init()
        self.screen=pygame.display.set_mode((1000,650),pygame.RESIZABLE)
        self.font=pygame.font.SysFont("segoeui",14)
        self.big=pygame.font.SysFont("segoeui",20,bold=True)
        pygame.display.set_caption("ASCLI Media Studio 3.0")
        self.tmp=tempfile.TemporaryDirectory(prefix="ascli-studio-")
        clock=pygame.time.Clock()
        try:
            self.load()
            while self.running:
                for e in pygame.event.get(): self.event(e)
                self.update()
                self.draw()
                pygame.display.flip()
                clock.tick(60)
        finally:
            self.stop_decoder()
            if pygame.mixer.get_init(): pygame.mixer.quit()
            pygame.display.quit()
            pygame.font.quit()
            if not any(t.is_alive() for t in self.workers): self.tmp.cleanup()
            else:
                tmp=self.tmp
                workers=self.workers[:]
                def cleanup():
                    for t in workers: t.join()
                    tmp.cleanup()
                threading.Thread(target=cleanup,daemon=True).start()
