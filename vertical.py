"""Height mapping for a single world or adjacent, independently offset worlds."""
from dataclasses import dataclass,asdict
import math
import numpy as np
from rasterio.windows import Window

SPAN=4046 # 4064 physical blocks minus foundation and tree/spawn clearance

@dataclass(frozen=True)
class Part:
    x:int
    z:int
    width:int
    length:int
    minimum:int
    maximum:int
    low:int
    top:int
    offset:int
    scale:float

    def y(self,elevation):
        if self.scale==1:
            return np.asarray(elevation,dtype='int32')+self.offset
        return np.rint((np.asarray(elevation,dtype='float64')-self.minimum)*self.scale).astype('int32')+self.minimum+self.offset

    def record(self):
        return asdict(self)

def requested(settings):
    if settings.get('vertical')=='split': return 1.
    n=float(settings.get('denominator',1))
    if not math.isfinite(n) or n<1: raise ValueError('The scale denominator must be a number of at least 1.')
    return n

def pixels(size,scale):
    return max(1,math.floor(size*scale+.5))

def mapping(x,z,w,h,a,b,water,target,denominator=1.):
    span=(max(b,0) if water else b)-a
    scale=min(1./denominator,SPAN/span if span>SPAN else 1.)
    used=round(span*scale)
    height=min(4064,((used+111)//16)*16)
    low=max(-2032,min(2032-height,((a-32)//16)*16))
    top=low+height
    shift=max(low+8-a,min(0,top-10-a-used))
    if target=='26.3':
        low,top=min(-64,low),max(320,top)
    return Part(x,z,w,h,a,b,low,top,shift,scale)

def plan(ds,water,target,mode,progress,denominator=1.):
    if mode not in ('fit','split'): raise ValueError('Check the elevation handling mode.')
    def visit(x,z,w,h):
        a,b=32767,-32768
        for j in range(z,z+h,1024):
            progress('Analyzing elevation',j-z,h)
            for i in range(x,x+w,1024):
                g=ds.read(1,window=Window(i,j,min(1024,x+w-i),min(1024,z+h-j)))
                a,b=min(a,int(g.min())),max(b,int(g.max()))
        part=mapping(x,z,w,h,a,b,water,target,denominator if mode=='fit' else 1.)
        if mode=='fit' or part.scale==1:
            yield part
            return
        # A water column deeper than the dimension cannot fit even after a horizontal split.
        if water and a < -SPAN:
            raise ValueError('Water depth exceeds the world height. Disable water filling or choose one-world scaling.')
        if max(w,h)<=32:
            raise ValueError("A 32 m area exceeds the game's height range. Choose one-world scaling.")
        if w>=h:
            n=(w//64)*32
            yield from visit(x,z,n,h)
            yield from visit(x+n,z,w-n,h)
        else:
            n=(h//64)*32
            yield from visit(x,z,w,n)
            yield from visit(x,z+n,w,h-n)
    return list(visit(0,0,ds.width,ds.height))

def reader(part,ds,blocks,plants,enabled,sea):
    def read(x,z,w,h):
        win=Window(part.x+x,part.z+z,w,h)
        area=Window(part.x+x-2,part.z+z-2,w+4,h+4)
        heights=part.y(ds.read(1,window=area,boundless=True))
        veg=None
        if enabled:
            veg=plants.read(1,window=area,boundless=True,fill_value=0)
            # Ignore trunks outside this world's bounds, even when another part adjoins it.
            rows,cols=np.ogrid[z-2:z+h+2,x-2:x+w+2]
            veg[(rows<0)|(rows>=part.length)|(cols<0)|(cols>=part.width)|
                ((rows-part.length//2)**2+(cols-part.width//2)**2<=16)|(heights<sea)]=0
        surface=blocks.read(1,window=win,boundless=True,fill_value=0)
        return heights,surface,veg
    return read
