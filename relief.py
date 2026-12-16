import ecology
"""Local, bounded terrain filters. Coordinates are relative to the world centre."""
import numpy as np
import rasterio
from rasterio.windows import Window
from world import names,rock_ids

HALO=24
def options(d):
    strength=int(d.get('strength',55))
    if not 0<=strength<=100: raise ValueError('Refinement strength must be between 0 and 100.')
    result=dict(strength=strength,mode=d.get('mode','natural'),cover=bool(d.get('cover',True)),plants=bool(d.get('plants',True)))
    result.update(rockShading=bool(d.get('rockShading',True)),rockMin=int(d.get('rockMin',1)),rockMax=int(d.get('rockMax',10)))
    if not 1<=result['rockMin']<=result['rockMax']<=10: raise ValueError('Check the rock shade range.')
    if result['mode'] not in ('natural','custom','single'): raise ValueError('Check the block placement mode.')
    for key,default in [('surface','grass_block'),('soil','dirt'),('core','stone')]:
        v=d.get(key,default)
        if v not in names or v in ('air','bedrock','water','short_grass','oak_log','oak_leaves'): raise ValueError('Check the selected block.')
        result[key]=v
    if result['mode']=='single': result.update(soil=result['surface'],core=result['surface'])
    if result['mode']=='natural': result['core']='stone'
    return result

def noise(x,z,scale,seed):
    # Interpolate a hashed lattice, including negative coordinates.
    ix,fx=np.divmod(x,scale)
    iz,fz=np.divmod(z,scale)
    fx=fx.astype('f')/scale
    fz=fz.astype('f')/scale
    u,v=fx*fx*(3-2*fx),fz*fz*(3-2*fz)
    def sample(i,j):
        a=(ix+i).astype('uint32')*1597334677 ^ (iz+j).astype('uint32')*3812015801 ^ seed
        a=(a^(a>>16))*2246822519
        a=(a^(a>>13))*3266489917
        return (a^(a>>16)).astype('f')/2147483648.-1
    return (1-v)*((1-u)*sample(0,0)+u*sample(1,0))+v*((1-u)*sample(0,1)+u*sample(1,1))

def gradient(a,step=1):
    return np.hypot(*(np.roll(a,step,k)-np.roll(a,-step,k) for k in (0,1)))/(2*step)

def erosion(h):
    # Route rainfall and suspended sediment downhill. Each iteration only
    # consults neighbours; the overlap is discarded before writing a tile.
    water=np.ones_like(h)
    load=np.zeros_like(h)
    directions=((1,0),(-1,0),(1,1),(-1,1))
    for _ in range(5):
        head=h+water*.12
        drops=[np.maximum(head-np.roll(head,d,k),0) for d,k in directions]
        total=sum(drops)
        capacity=np.minimum(1.2,water*total*.19)
        exchange=(capacity-load)*.42
        h-=exchange
        load+=exchange
        flow=np.zeros_like(h)
        sediment=np.zeros_like(h)
        for drop,(d,k) in zip(drops,directions):
            fraction=drop/(total+.001)
            flow+=np.roll(water*fraction,-d,k)
            sediment+=np.roll(load*fraction,-d,k)
        h+=load*(.001/(total+.001))
        water=.42+flow*.74
        load=sediment
    h+=load
    rubble=np.zeros_like(h)
    for _ in range(3):
        delta=np.zeros_like(h)
        for d,k in directions:
            diff=np.roll(h,d,k)-h
            delta+=np.sign(diff)*np.maximum(abs(diff)-1.15,0)*.105
        rubble+=np.maximum(delta,0)
        h+=delta
    return h,water,rubble

def shade_rock(h,broad,patches,opts):
    # Normal facing northwest is bright. Bound the contribution of sharp cliffs.
    east=(np.roll(h,-3,1)-np.roll(h,3,1))/6
    south=(np.roll(h,-3,0)-np.roll(h,3,0))/6
    facing=(east+south)/np.sqrt(2*(1+east*east+south*south))
    light=.5+.48*facing+.27*broad+.14*patches
    low,high=opts['rockMin']-1,opts['rockMax']-1
    return rock_ids[np.clip(np.floor(light*10),low,high).astype('uint8')]

def process(raw,x0,z0,lat,water,opts):
    z,x=np.ogrid[z0:z0+raw.shape[0],x0:x0+raw.shape[1]]
    broad=noise(x,z,31,17)
    detail=noise(x,z,9,71)
    fine=noise(x,z,3,193)
    slope=gradient(raw,5)
    power=opts['strength']/100
    if power:
        relief=np.clip(slope*2,0,1)
        offset=(broad*2.6+detail*1.35+fine*.64)*(.15+relief)
        offset+=np.clip(slope-.55,0,1)*(np.tanh(4*detail)-detail)*2.7
        eroded,flow,rubble=erosion(raw+offset)
        gain=np.clip(abs(raw)/4,0,1) if water else 1
        h=raw+np.clip(eroded-raw,-6,6)*power*gain
    else:
        h=raw
        flow=rubble=np.zeros_like(raw)
    g=np.rint(h).astype('int16')
    if opts['mode']=='natural':
        steep=gradient(h,2)
        patches=detail*.62+fine*.38
        if opts['rockShading']:
            rock=shade_rock(h,broad,patches,opts)
        else:
            rock=np.select([broad>.39,broad<-.42,patches>.28],[9,15,8],default=1)
        snowline=5200-abs(lat)*58+150*broad+90*patches
        mat=np.select([
            (g<=2)&water,
            (g>snowline+400)&(steep<.32)&(broad<-.12),
            (g>snowline)&(steep<.93+patches*.2),
            steep>.67+patches*.18,
            (rubble>.075)|(flow>3.3),
            (steep>.41+patches*.16)|(patches<-.39),
            (flow>1.42)|(patches>.32)],
            [np.where(patches<-.24,10,5),13,6,rock,10,11,12],default=4)
    else:
        mat=np.full(g.shape,names.index(opts['surface']))
    sl=np.s_[HALO:-HALO,HALO:-HALO]
    return g[sl],mat[sl].astype('uint8')

def tile_windows(w,h):
    # Finish one land-cover window before loading another.
    for top in range(0,h,8192):
        for left in range(0,w,8192):
            for z in range(top,min(top+8192,h),512):
                for x in range(left,min(left+8192,w),512):
                    yield x,z

def refine(folder,lat,water,opts,progress):
    with rasterio.open(folder/'Source.tif') as src:
        w,h=src.width,src.height
        cover=None
        cover_origin=None
        profile=dict(src.profile,dtype='int16',BIGTIFF='IF_SAFER')
        with rasterio.open(folder/'DEM.tif','w',**profile) as dst, rasterio.open(
                folder/'Blocks.tif','w',**dict(profile,dtype='uint8')) as blocks, rasterio.open(
                folder/'Plants.tif','w',**dict(profile,dtype='uint8')) as plants:
            counts=np.zeros(len(names),dtype='int64')
            done=0
            for x,z in tile_windows(w,h):
                progress('Refining terrain and selecting blocks',done,w*h)
                dx,dz=min(512,w-x),min(512,h-z)
                done+=dx*dz
                pad=HALO
                l,t=max(0,x-pad),max(0,z-pad)
                r,b=min(w,x+dx+pad),min(h,z+dz+pad)
                raw=src.read(1,window=Window(l,t,r-l,b-t))
                raw=np.pad(raw,((t-z+pad,z+dz+pad-b),(l-x+pad,x+dx+pad-r)),mode='edge')
                g,m=process(raw,x-w//2-pad,z-h//2-pad,lat,water,opts)
                win=Window(x,z,dx,dz)
                c=None
                if opts['cover']:
                    cx,cz=x//8192*8192,z//8192*8192
                    if cover_origin!=(cx,cz):
                        box=Window(cx,cz,min(8192,w-cx),min(8192,h-cz))
                        cover=ecology.Cover(src.crs,src.window_transform(box),box.width,box.height,progress)
                        cover_origin=cx,cz
                    c=cover.window(Window(x-cx,z-cz,dx,dz))
                m,vegetation=ecology.distribute(g,m,c,x-w//2,z-h//2,water,opts)
                plants.write(vegetation,1,window=win)
                dst.write(g,1,window=win)
                blocks.write(m,1,window=win)
                counts+=np.bincount(m.ravel(),minlength=len(names))
    return {names[i]:int(v) for i,v in enumerate(counts) if v}
