#!/usr/bin/env python3
"""Render a native 64x64 RGB PNG using only the Python standard library."""
import argparse
import math
import os
import struct
import tempfile
import zlib
from pathlib import Path

# 3x5 bitmap glyphs, including Cyrillic; 1 bit per pixel.
GLYPHS = {
 '0':'75557','1':'26227','2':'71747','3':'71717','4':'55711','5':'74717','6':'74757','7':'71111','8':'75757','9':'75717',
 '+':'02720','-':'00700','.':'00002',':':'02020','/':'11244','%':'51245','°':'32000','?':'71202',' ':'00000','↑':'27222','↓':'22272','→':'02172',
 'А':'25755','Б':'74657','В':'65656','Г':'74444','Д':'35577','Е':'74747','Ж':'55755','З':'71717','И':'55775','Й':'27575','К':'55655','Л':'35555','М':'57755','Н':'55755','О':'75557','П':'75555','Р':'75744','С':'74447','Т':'72222','У':'55717','Ф':'27772','Х':'55255','Ц':'55573','Ч':'55711','Ш':'55557','Щ':'55573','Ы':'55775','Ь':'44657','Э':'71717','Ю':'55655','Я':'75735',
 'C':'74447','N':'57755','S':'74717','E':'74747','W':'55577','H':'55755','P':'75744','A':'25755','B':'65656','M':'57755','F':'74744','R':'75655','I':'72227','L':'44447','T':'72222','U':'55557','D':'65556','G':'74557','K':'55655','V':'55552','X':'55255','Y':'55222','Z':'71247',
 'h':'44655','P':'75744','a':'00757','m':'00775','s':'00727','c':'00747',
}
BLACK=(0,0,0); CYAN=(0,220,220); DIM=(0,80,85); YELLOW=(255,218,25); WHITE=(230,241,245); BLUE=(35,143,245); ORANGE=(255,142,24); RED=(255,75,60); GREEN=(95,235,93); GRAY=(104,127,148)

class Canvas:
    def __init__(self): self.buf=bytearray(64*64*3)
    def pixel(self,x,y,color):
        if 0<=x<64 and 0<=y<64:
            i=(y*64+x)*3; self.buf[i:i+3]=bytes(color)
    def rect(self,x,y,w,h,color):
        for yy in range(y,y+h):
            for xx in range(x,x+w): self.pixel(xx,yy,color)
    def line(self,x,y,x2,y2,color):
        dx=abs(x2-x); sx=1 if x<x2 else -1; dy=-abs(y2-y); sy=1 if y<y2 else -1; err=dx+dy
        while True:
            self.pixel(x,y,color)
            if (x,y)==(x2,y2): break
            e=2*err
            if e>=dy: err+=dy; x+=sx
            if e<=dx: err+=dx; y+=sy
    def text(self,x,y,text,color,scale=1):
        for ch in text:
            for j,row in enumerate(GLYPHS.get(ch,GLYPHS['?'])):
                for i in range(3):
                    if int(row)&(4>>i): self.rect(x+i*scale,y+j*scale,scale,scale,color)
            x+=4*scale
    def center(self,y,text,color,scale=1): self.text((64-(len(text)*4-1)*scale)//2,y,text,color,scale)
    def sprite(self,x,y,rows,palette):
        for j,row in enumerate(rows):
            for i,ch in enumerate(row):
                if ch in palette:self.pixel(x+i,y+j,palette[ch])
    def png(self):
        def chunk(tag,data): return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
        raw=b''.join(b'\0'+self.buf[y*192:(y+1)*192] for y in range(64))
        return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',64,64,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')

def sun(c,x,y):
    for dx,dy in [(6,0),(6,12),(0,6),(12,6),(2,2),(10,2),(2,10),(10,10)]: c.pixel(x+dx,y+dy,YELLOW)
    for j in range(3,10):
        for i in range(3,10):
            if (i-6)**2+(j-6)**2<=12:c.pixel(x+i,y+j,YELLOW if j<7 else ORANGE)

def cloud(c,x,y,rain=False):
    c.sprite(x,y,['....wwww....','...wwwwww...','.wwwwwwwwww.','wwwwwwwwwwww','wwwwwwwwwwww','.bbbbbbbbbb.'],{'w':WHITE,'b':GRAY})
    if rain:
        for dx in (2,6,10):c.line(x+dx,y+7,x+dx-1,y+9,BLUE)

def icon(c,x,y,code,status):
    if status not in ('Ready','Degraded') or code=='?':
        c.text(x+4,y+2,'?',GRAY,2); return
    if code<='C':sun(c,x,y)
    elif code<='G':sun(c,x+2,y);cloud(c,x,y+7)
    elif code<='M':cloud(c,x,y+3)
    else:cloud(c,x,y+1,True)

def number(v,lo,hi):return v if math.isfinite(v) and lo<=v<=hi else None

def render(temp,humidity,pressure,wind,bearing,trend,code,status):
    c=Canvas()
    c.line(1,1,62,1,CYAN);c.line(1,62,62,62,CYAN);c.line(1,1,1,62,CYAN);c.line(62,1,62,62,CYAN)
    c.center(3,'МЕТЕОСТАНЦИЯ',YELLOW);c.line(2,10,61,10,DIM)
    t=number(temp,-60,60); h=number(humidity,0,100); p=number(pressure,300,1100); w=number(wind,0,100); b=number(bearing,0,360); tr=number(trend,-100,100)
    # thermometer (current reading); icon on right is explicitly the forecast.
    c.rect(4,13,3,8,WHITE);c.rect(5,14,1,8,BLUE);c.rect(3,21,5,4,WHITE);c.rect(4,22,3,2,BLUE)
    ts=f'{t:+.1f}' if t is not None else '--.-'
    # 5 chars at 2x = 38 px; icon starts at 49.
    c.text(9,14,ts,YELLOW,2);c.text(10,25,'°C',WHITE)
    icon(c,48,13,code,status)
    c.line(2,31,61,31,DIM)
    c.sprite(4,33,['..b..','.bbb.','bbbbb','bwbbb','.bbb.'],{'b':BLUE,'w':WHITE})
    c.text(11,34,f'{h:.0f}%' if h is not None else '--%',WHITE)
    c.line(29,32,29,39,DIM)
    c.text(31,34,f'{p:.0f}' if p is not None else '----',WHITE)
    arrow='?' if tr is None else '↑' if tr>=1.5 else '↓' if tr<=-1.5 else '→'
    c.text(47,34,arrow,GRAY if tr is None else GREEN if tr>=1.5 else ORANGE if tr<=-1.5 else CYAN)
    c.text(51,34,'hPa',CYAN)
    c.line(2,40,61,40,DIM)
    c.sprite(4,42,['wwwwww.','wyywwy.','wywwy..','w......','w......'],{'w':WHITE,'y':YELLOW})
    c.text(13,42,(f'{w:.1f}' if w<100 else '100') if w is not None else '--.-',WHITE);c.text(33,42,'m/s',CYAN)
    direction='--' if b is None or w is None or w<0.5 else ('С','СВ','В','ЮВ','Ю','ЮЗ','З','СЗ')[int((b+22.5)//45)%8]
    c.text(49,42,direction,YELLOW)
    c.line(2,49,61,49,CYAN)
    if status=='Collecting': top,bottom,color='НАКОПЛЕНИЕ','ДАННЫХ',CYAN
    elif status=='Unavailable' or status not in ('Ready','Degraded'): top,bottom,color='ПРОГНОЗ','НЕТ ДАННЫХ',RED
    elif code=='?':top,bottom,color='ПРОГНОЗ','НЕТ ДАННЫХ',GRAY
    else:
        top='ПРОГНОЗ 6-12Ч'; color=YELLOW if status=='Ready' else ORANGE
        bottom='ЯСНО / ЛУЧШЕ' if code<='C' else 'ПРЕИМ. ЯСНО' if code<='G' else 'ВОЗМ. ЛИВНИ' if code<='M' else 'НЕУСТОЙЧИВО'
    c.center(51,top,color);c.center(57,bottom,WHITE)
    return c.png()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('temp','humidity','pressure','wind','bearing','trend'):p.add_argument('--'+name,type=float,default=float('nan'))
    p.add_argument('--code',default='?');p.add_argument('--status',default='Unavailable',choices=('Collecting','Ready','Degraded','Unavailable'))
    p.add_argument('--output',type=Path,default=Path('/config/www/pixoo/weather.png'))
    a=p.parse_args();code=a.code if len(a.code)==1 and a.code in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' else '?'
    out=render(a.temp,a.humidity,a.pressure,a.wind,a.bearing,a.trend,code,a.status)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.output.exists() and a.output.read_bytes()==out:return
    with tempfile.NamedTemporaryFile(dir=a.output.parent,delete=False) as f:
        f.write(out);name=f.name
    try:os.chmod(name,0o644);os.replace(name,a.output)
    finally:
        if os.path.exists(name):os.unlink(name)

if __name__=='__main__':main()
