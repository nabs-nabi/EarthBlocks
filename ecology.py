"""Read native WorldCover COG tiles by HTTP range, then sample in world coordinates."""
from world import rock_ids,preview_colors
import io,math,time,threading,hashlib,json,zlib,os
from pathlib import Path
import requests,tifffile,numpy as np
from rasterio.warp import transform_bounds,reproject,Resampling
from rasterio.transform import from_origin,array_bounds
from rasterio.windows import transform
from rasterio.crs import CRS

credit='© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium, CC BY 4.0. https://esa-worldcover.org/en/data-access'
cache=Path(__file__).resolve().parent/'tiles'/'cover'
cache.mkdir(parents=True,exist_ok=True)
search_lock=threading.Lock()
last=0
def search(query):
    global last
    q=' '.join(query.split())
    if not 1<=len(q)<=120: raise ValueError('Enter a place name with 1 to 120 characters.')
    key=cache/(hashlib.sha256(("en:"+q).encode()).hexdigest()+'.json')
    with search_lock:
        if key.exists(): return json.loads(key.read_text(encoding='utf8'))
        time.sleep(max(0,1.1-(time.monotonic()-last)))
        last=time.monotonic()
        url=os.getenv('EARTHBLOCKS_SEARCH_URL','https://nominatim.openstreetmap.org/search')
        r=requests.get(url,params=dict(q=q,format='jsonv2',limit=6,**{'accept-language':'en'}),
                       headers={'User-Agent':'EarthBlocks-Desktop/1.1 (Minecraft terrain editor)'},timeout=12)
        r.raise_for_status()
        items=[dict(name=a['display_name'],lat=float(a['lat']),lon=float(a['lon'])) for a in r.json()]
        key.write_text(json.dumps(items),encoding='utf8')
        return items

def read_range(session,key,start,size):
    path=cache/f'{key}-{start}-{size}.bin'
    if path.exists() and path.stat().st_size==size: return path.read_bytes()
    url=f'https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{key}_Map.tif'
    for attempt in range(3):
        try:
            r=session.get(url,headers={'Range':f'bytes={start}-{start+size-1}'},timeout=20)
            r.raise_for_status()
            if r.status_code!=206 or len(r.content)!=size: raise ValueError('Could not download the land-cover data range.')
            path.write_bytes(r.content)
            return r.content
        except requests.RequestException:
            if attempt==2: raise
            time.sleep(1)

class Cover:
    def __init__(self,crs,affine,w,h,progress):
        self.crs,self.affine=crs,affine
        l,b,r,t=transform_bounds(crs,'EPSG:4326',*array_bounds(h,w,affine))
        if b< -60 or t>84: raise ValueError('This area is outside the land-cover coverage. Disable real-world land cover.')
        left,bottom=math.floor(l*12000)-2,math.floor(b*12000)-2
        right,top=math.ceil(r*12000)+2,math.ceil(t*12000)+2
        self.src=from_origin(left/12000,top/12000,1/12000,1/12000)
        self.data=np.zeros((top-bottom,right-left),dtype='uint8')
        with requests.Session() as session:
            for y in range(bottom//36000,(top-1)//36000+1):
                for x in range(left//36000,(right-1)//36000+1):
                    key=f'{"N" if y>=0 else "S"}{abs(y*3):02}{"E" if x>=0 else "W"}{abs(x*3):03}'
                    progress('ESA land cover '+key,0,1)
                    header=read_range(session,key,0,65536)
                    with tifffile.TiffFile(io.BytesIO(header)) as tif:
                        p=tif.pages[0]
                        if p.shape!=(36000,36000) or p.compression not in (8,32946) or p.predictor!=1:
                            raise ValueError('Unsupported WorldCover format.')
                        n=p.tilewidth
                        tx,ty=x*36000-left,top-(y+1)*36000
                        for row in range(max(0,-ty)//n,(min(36000,top-bottom-ty)-1)//n+1):
                            progress('ESA land cover '+key,row+1,math.ceil(36000/n))
                            for col in range(max(0,-tx)//n,(min(36000,right-left-tx)-1)//n+1):
                                i=row*math.ceil(36000/n)+col
                                if not p.databytecounts[i]: continue
                                raw=read_range(session,key,p.dataoffsets[i],p.databytecounts[i])
                                a=np.frombuffer(zlib.decompress(raw),dtype='uint8').reshape(n,n)
                                u,v=tx+col*n,ty+row*n
                                x0,x1=max(0,u),min(right-left,u+n,tx+36000)
                                y0,y1=max(0,v),min(top-bottom,v+n,ty+36000)
                                self.data[y0:y1,x0:x1]=a[y0-v:y1-v,x0-u:x1-u]
    def window(self,win):
        dst=np.zeros((int(win.height),int(win.width)),dtype='uint8')
        reproject(self.data,dst,src_transform=self.src,src_crs=CRS.from_epsg(4326),
                  dst_transform=transform(win,self.affine),dst_crs=self.crs,resampling=Resampling.nearest)
        return dst

def distribute(g,m,cover,x,z,water,opts):
    # WorldCover 10 forest, 20 shrub, 30 grass, 40 crop, 50 built,
    # 60 bare, 70 snow, 80 water, 90 wetland, 95 mangrove, 100 moss.
    j,i=np.ogrid[z:z+g.shape[0],x:x+g.shape[1]]
    def rand(a,b):
        k=a.astype('uint32')*73856093 ^ b.astype('uint32')*19349663 ^ 77213
        k=(k^(k>>16))*2246822519
        return k^(k>>13)
    rnd=rand(i,j)
    if cover is not None and opts['mode']=='natural':
        m=np.select([cover==10,cover==20,cover==30,cover==40,cover==50,cover==60,cover==70,cover==80,
                     cover==90,cover==95,cover==100],
                    [np.where(m==11,11,np.where(m==12,12,4)),np.where(m==11,11,4),4,3,8,
                     np.where(m==5,5,np.where(np.isin(m,rock_ids if opts["rockShading"] else [1,8,9,15]),m,10)),np.where(m==13,13,6),
                     7 if water else 10,12,12,12],default=m).astype('uint8')
    plants=np.zeros_like(m)
    if not opts['plants']: return m,plants
    ok=np.isin(m,[3,4,11,12]) & ((g>0)| (not water)) & (i*i+j*j>16)
    if cover is None:
        forest=np.isin(m,[12,11])
        tree_rate=np.where(forest,62,12)
        grass_rate=np.where(forest,12,21)
    else:
        tree_rate=np.select([cover==10,cover==95,cover==20,cover==30],[94,68,9,1],default=0)
        grass_rate=np.select([cover==10,cover==20,cover==30,cover==40,cover==90,cover==95,cover==100],
                             [11,20,29,18,26,14,5],default=0)
    cell=rand(i//6,j//6)
    tree=ok & (i%6==1+cell%4) & (j%6==1+(cell>>5)%4) & ((cell>>10)%100<tree_rate)
    plants[ok & (rnd%100<grass_rate)]=1
    plants[tree]=4+(rnd[tree]%3)
    return m,plants

def overview(ds,blocks,plants,water,folder):
    from PIL import Image,ImageDraw
    w,h=ds.width,ds.height
    scale=min(1,1536/max(w,h))
    shape=(max(2,round(h*scale)),max(2,round(w*scale)))
    g=ds.read(1,out_shape=shape).astype('f')
    m=blocks.read(1,out_shape=shape)
    v=plants.read(1,out_shape=shape,resampling=Resampling.nearest)
    colors=np.array([[int(c[i:i+2],16) for i in (0,2,4)] for c in preview_colors])
    rgb=colors[m].astype('f')
    if water: rgb[g<0]=colors[7]
    rgb[v==1]=[112,162,58]
    dz,dx=np.gradient(g)
    rgb*=np.clip(1+(dx+dz)[:,:,None]*scale*.32,.48,1.32)
    img=Image.fromarray(np.clip(rgb,0,255).astype('uint8'))
    draw=ImageDraw.Draw(img)
    radius=max(1,round(scale*2))
    for y,x in zip(*np.where(v>=4)):
        draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill='#356235')
    img.save(folder/'Overview.png')
