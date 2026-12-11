import pygame
from PIL import Image, ImageEnhance, ImageOps
from studio.presets import preset

def adjust(data,w,h,settings):
    p=preset(settings.preset)
    im=Image.frombytes("RGB",(w,h),data)
    if settings.brightness!=1: im=ImageEnhance.Brightness(im).enhance(settings.brightness)
    if settings.contrast!=1: im=ImageEnhance.Contrast(im).enhance(settings.contrast)
    colors={"mono":"#ffffff","amber":"#ffbc65","ice":"#75cfff","green":"#6fff92","violet":"#c79cff","rose":"#ff7eae"}
    if p["palette"]=="invert": im=ImageOps.invert(im)
    elif p["palette"] in colors: im=ImageOps.colorize(im.convert("L"),"#000000",colors[p["palette"]])
    return im

def render(core,data,w,h,area,settings,cache):
    im=adjust(data,w,h,settings)
    if settings.style=="dots":
        return core.dot_surface(im.tobytes(),w,h,*area,cache)
    fw,fh=core.fit_size(w,h,*area)
    if settings.style=="pixels":
        return pygame.transform.scale(pygame.image.fromstring(im.tobytes(),(w,h),"RGB"),(fw,fh))
    ramp=settings.custom_ramp or preset(settings.preset)["ramp"]
    font_size=max(8,min(28,fw//max(1,min(w,120))*2))
    font=pygame.font.SysFont("consolas",font_size)
    cw,ch=font.size("M")
    cols,rows=max(1,fw//cw),max(1,fh//ch)
    small=im.resize((cols,rows),Image.Resampling.BOX)
    result=pygame.Surface((cols*cw,rows*ch))
    result.fill((0,0,0))
    glyphs={}
    for i,(r,g,b) in enumerate(small.getdata()):
        lum=(54*r+183*g+19*b)//256
        char=ramp[lum*(len(ramp)-1)//255]
        rgb=(r//32*32,g//32*32,b//32*32)
        key=(char,rgb)
        if key not in glyphs: glyphs[key]=font.render(char,True,rgb)
        result.blit(glyphs[key],(i%cols*cw,i//cols*ch))
    return result

def export_text(data,w,h,settings,target):
    im=adjust(data,w,h,settings)
    cols=min(240,w)
    rows=max(1,int(h*cols/w*.5))
    im=im.resize((cols,rows)).convert("L")
    ramp=settings.custom_ramp or preset(settings.preset)["ramp"]
    px=list(im.getdata())
    target.write_text("\n".join("".join(ramp[v*(len(ramp)-1)//255] for v in px[y*cols:(y+1)*cols]) for y in range(rows)),encoding="utf-8")
