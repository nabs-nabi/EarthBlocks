from contextlib import ExitStack
import scale_grid
import vertical
import ecology
import relief,tempfile
import subprocess,math,os,shutil,threading,webbrowser,traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from world import *
import requests,rasterio
from rasterio.warp import transform_bounds,reproject,Resampling
from rasterio.transform import from_origin
from rasterio.windows import Window
from PIL import Image
from flask import Flask,request,send_from_directory,abort
os.chdir(Path(__file__).parent)
out=Path('Worlds').resolve()
out.mkdir(exist_ok=True)
cache=Path('tiles')
cache.mkdir(exist_ok=True)
def tile(pair):
    x,y=pair
    p=cache/f'{x}-{y}.png'
    for attempt in range(3):
        try:
            if not p.exists():
                r=requests.get(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{x}/{y}.png',timeout=25)
                r.raise_for_status()
                p.write_bytes(r.content)
            rgb=np.array(Image.open(p).convert('RGB'),dtype='float32')
            return rgb[:,:,0]*256+rgb[:,:,1]+rgb[:,:,2]/256-32768
        except Exception:
            p.unlink(missing_ok=True)
            if attempt==2: raise
            time.sleep(1)
def terrain(lat,lon,w,h,folder,progress):
    crs=rasterio.crs.CRS.from_string(f'+proj=tmerc +lat_0={lat} +lon_0={lon} +k=1 +datum=WGS84 +units=m')
    l,b,r,t=transform_bounds(crs,'EPSG:3857',-w/2,-h/2,w/2,h/2)
    half=math.pi*6378137
    size=half/2048
    x0,x1=math.floor((l+half)/size)-1,math.ceil((r+half)/size)+1
    y0,y1=math.floor((half-t)/size)-1,math.ceil((half-b)/size)+1
    if x0<0 or x1>4096: raise ValueError('Select an area farther from the antimeridian.')
    if y0<0 or y1>4096: raise ValueError('The area exceeds the latitude coverage of the elevation tiles.')
    # Store the tile mosaic on disk. Bound outstanding futures even on very large maps.
    nx,ny=x1-x0,y1-y0
    mosaic=from_origin(x0*size-half,half-y0*size,size/256,size/256)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        with rasterio.open(Path(tmp)/'tiles.tif','w+',driver='GTiff',width=nx*256,height=ny*256,
                           count=1,dtype='float32',crs='EPSG:3857',transform=mosaic,
                           tiled=True,BIGTIFF='IF_SAFER') as src:
            with ThreadPoolExecutor(6) as pool:
                for first in range(0,nx*ny,24):
                    batch=[(x0+i%nx,y0+i//nx) for i in range(first,min(first+24,nx*ny))]
                    for i,a in enumerate(pool.map(tile,batch),first):
                        progress('Downloading elevation data',i+1,nx*ny)
                        src.write(a,1,window=Window(i%nx*256,i//nx*256,256,256))
            with rasterio.open(folder/'Source.tif','w',driver='GTiff',width=w,height=h,count=1,dtype='float32',
                       tiled=True,compress='deflate',BIGTIFF='IF_SAFER',crs=crs,transform=from_origin(-w/2,h/2,1,1)) as ds:
                for z in range(0,h,4096):
                    for x in range(0,w,4096):
                        dx,dz=min(4096,w-x),min(4096,h-z)
                        progress('Resampling to a 1 m grid with GDAL',z*w+x*dz,w*h)
                        win=Window(x,z,dx,dz)
                        dest=np.empty((dz,dx),'float32')
                        reproject(rasterio.band(src,1),dest,dst_transform=ds.window_transform(win),dst_crs=crs,
                                  resampling=Resampling.bilinear,warp_mem_limit=128)
                        ds.write(dest,1,window=win)

def storage(w,h,scale=1.):
    # Region files allocate one or more 4096-byte sectors per chunk, plus two header sectors.
    width,length=vertical.pixels(w,scale),vertical.pixels(h,scale)
    def units(n,k): return ((n//2+k-1)//k)+((n-n//2+k-1)//k)
    chunks=units(width,16)*units(length,16)
    regions=units(width,512)*units(length,512)
    base=chunks*4096+regions*8192
    return dict(w=w,h=h,width=width,length=length,scale=scale,chunks=chunks,minimum=base,world=base+16384,
                total=base+16384+4*w*h+(width*length if scale<1 else 0),free=shutil.disk_usage(out).free,
                warn=w*h>8000*8000)

def dimensions(w,h):
    if not all(k>=32 and k%32==0 for k in (w,h)):
        raise ValueError('Width and length must be positive multiples of 32 m.')

def bounds(a,b,target='1.21.11'):
    part=vertical.mapping(0,0,0,0,a,b,False,target)
    return part.low,part.top,part.offset

def build(lat,lon,w,h,water,progress,settings=None):
    target=(settings or {}).get('target','26.3')
    if target not in VERSIONS: raise ValueError('Unsupported Minecraft version.')
    bake_lod=(settings or {}).get('voxy') is True
    snow_layers=(settings or {}).get('snowLayers') is not False
    if bake_lod:
        if target!='26.3': raise ValueError('Voxy pregeneration is available only for 26.3.')
        import voxy_bake
        voxy_bake.dependencies()
    source=None
    if settings and settings.get('project'):
        source=saved_projects().get(settings['project'])
        if not source: raise ValueError('Saved project not found.')
        prior=json.loads((source/'info.json').read_text())
        lat,lon,w,h,water=(prior[k] for k in ('lat','lon','width','length','water'))
        opts=relief.options(dict({'rockShading':False},**prior['settings']))
    else:
        opts=relief.options(settings or {})
    if not (-80<=lat<=80 and -180<=lon<=180):
        raise ValueError('Enter latitude within ±80° and longitude within ±180°.')
    dimensions(w,h)
    denominator=vertical.requested(settings or {})
    estimate=storage(w,h,1/denominator)
    if estimate['free']<estimate['minimum'] and (settings or {}).get('vertical')=='split':
        raise ValueError(f"World files alone require at least {estimate['minimum']/1e9:,.2f} GB. Available space: {estimate['free']/1e9:,.2f} GB")
    folder=out.parent/'Projects'/datetime.now().strftime('Earth_'+target+'_%Y%m%d_%H%M%S_%f')
    folder.mkdir(parents=True)
    root=folder/'Minecraft'
    with rasterio.Env(GDAL_CACHEMAX=128*1024**2):
        if source:
            progress('Loading saved terrain and vegetation',0,1)
            for name in ['Source.tif','DEM.tif','Blocks.tif','Plants.tif']:
                if (source/name).is_file(): shutil.copyfile(source/name,folder/name)
            counts=prior['materials']
        else:
            terrain(lat,lon,w,h,folder,progress)
            counts=relief.refine(folder,lat,water,opts,progress)
        with ExitStack() as stack, rasterio.open(folder/'DEM.tif') as ds, rasterio.open(folder/'Blocks.tif') as blocks, rasterio.open(folder/'Plants.tif') as plants:
            mode=(settings or {}).get('vertical','fit')
            parts=vertical.plan(ds,water,target,mode,progress,denominator)
            factor=parts[0].scale
            estimate=storage(w,h,factor)
            if estimate['free']<estimate['minimum']:
                raise ValueError('There is insufficient disk space for the final scale.')
            if factor<1:
                parts=[scale_grid.grid(folder,(ds,blocks,plants),parts[0],progress)]
                ds,blocks,plants=[stack.enter_context(rasterio.open(folder/'Output'/name))
                                  for name in ('DEM.tif','Blocks.tif','Plants.tif')]
                hist=np.zeros(len(names),dtype='int64')
                for _,win in blocks.block_windows():
                    hist+=np.bincount(blocks.read(1,window=win).ravel(),minlength=len(names))
                counts={names[i]:int(n) for i,n in enumerate(hist) if n}
            a=min(p.minimum for p in parts)
            b=max(p.maximum for p in parts)
            overall=vertical.mapping(0,0,w,h,a,b,water,target,denominator)
            multi=len(parts)>1
            info=dict(voxy=bake_lod,snowLayers=snow_layers,target=target,lat=lat,lon=lon,width=w,length=h,
                min_y=min(p.low for p in parts),max_y=max(p.top for p in parts)-1,
                vertical=mode,verticalScale=factor,uniformScale=factor,requestedDenominator=denominator,
                outputWidth=ds.width,outputLength=ds.height,offset=None if multi else overall.offset,
                parts=[],minimum=a,maximum=b,
                cover_source=ecology.credit if opts["cover"] else None,settings=opts,materials=counts,water=water,source='Mapzen Terrain Tiles https://github.com/tilezen/joerd/blob/master/docs/attribution.md',
                png='elevation in metres = pixel - 32768',painterScale=overall.scale)
            for i,part in enumerate(parts,1):
                name=folder.name+(f'_P{i:03d}' if multi else '')
                info['parts'].append(dict(part.record(),name=name))
            (folder/'info.json').write_text(json.dumps(info,indent=2))
            if ds.width*ds.height<=67108864 and min(ds.width,ds.height)>=2:
                Image.fromarray((ds.read(1).astype('int32')+32768).astype('uint16')).save(folder/'Heightmap.png')
                painter=Path('WP/WorldPainter/wpscript.exe')
                if painter.is_file():
                    progress('Creating the WorldPainter project',0,1)
                    cmd=[str(painter),'terrain.js',str(folder/'Heightmap.png'),str(a+32768),str(max(a+1,b)+32768),str(folder/'terrain.world'),str(max(1,round((b-a)*overall.scale)))]
                    with (folder/'Painter.log').open('wb') as log:
                        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            info['painter']=(folder/'terrain.world').exists()
            soil=None if opts['mode']=='natural' else names.index(opts['soil'])
            done=0
            for i,part in enumerate(parts):
                item=info['parts'][i]
                dest=root/item['name'] if multi else root
                sea=int(part.y(0)) if water else part.low-1
                read=vertical.reader(part,ds,blocks,plants,opts['plants'],sea)
                center=Window(part.x+part.width//2,part.z+part.length//2,1,1)
                spawn=max(int(part.y(ds.read(1,window=center)[0,0])),sea)+1
                def report(msg,n,total):
                    label=f'{msg} {i+1}/{len(parts)}' if multi else msg
                    progress(label,done+n,estimate['chunks'])
                regions(dest,part.width,part.length,read,part.low,sea,report,
                        soil,names.index(opts['core']),target,snow_layers=snow_layers)
                meta(dest,part.low,part.top,spawn,target,item['name'])
                if bake_lod:
                    voxy_bake.bake(dest,part.low,part.top,progress)
                done+=part.width*part.length//256
            progress('Creating the world overview',0,1)
            ecology.overview(ds,blocks,plants,water,folder)
    actual=sum(f.stat().st_size for f in root.rglob('*') if f.is_file())
    if multi:
        for item in info['parts']:
            (root/item['name']).rename(out/item['name'])
        root.rmdir()
    else:
        root.rename(out/folder.name)
    return dict(info,path=str(out if multi else out/folder.name),projectName=folder.name,actual=actual)

PORT=int(os.environ.get('EARTHBLOCKS_PORT','18764'))
app=Flask(__name__)
status={'busy':False}
lock=threading.Lock()
stop=threading.Event()
def progress(msg,n,total):
    if stop.is_set(): raise ValueError('Export canceled. Partial output remains in the project folder.')
    status.update(msg=msg,n=n,total=total)
def run(args):
    try: status.update(result=build(*args[:-1],progress,args[-1]),msg='Done')
    except Exception as e:
        traceback.print_exc()
        status.update(error=str(e))
    finally: status.update(busy=False)
@app.before_request
def local():
    if request.host!=f'127.0.0.1:{PORT}' or (request.method=='POST' and request.headers.get('Origin')!=f'http://127.0.0.1:{PORT}'): abort(403)
@app.get('/')
def home():
    return Path('index.html').read_text(encoding='utf8').replace('__EARTH_PALETTE__',json.dumps(palette_data()))
@app.get('/leaf/<path:name>')
def leaf(name): return send_from_directory('node_modules/leaflet/dist',name)
@app.get('/three/<name>')
def three(name): return send_from_directory('node_modules/three/build',name)
def palette_data():
    return dict(colors=preview_colors,ramp=rock_ids.tolist(),blocks=names)
@app.get('/view.js')
def view(): return send_from_directory('.','view.js')
def saved_projects():
    location=out.parent/'Projects'
    return {p.name:p for p in sorted(location.glob('Earth_*'),reverse=True)
            if (p/'Overview.png').is_file() and (p/'Plants.tif').is_file() and not (p/'Minecraft').exists()}

@app.get('/projects')
def projects(): return list(saved_projects())

def saved_folder():
    return saved_folder_by_name(request.args.get('name'))

def saved_folder_by_name(name):
    folder=saved_projects().get(name)
    if folder is None: abort(404)
    return folder

@app.get('/overview')
def overview(): return send_from_directory(saved_folder(),'Overview.png')

@app.get('/saved')
def saved():
    folder=saved_folder()
    info=json.loads((folder/'info.json').read_text())
    if (folder/'Output').is_dir(): folder=folder/'Output'
    ow,oh=info.get('outputWidth',info['width']),info.get('outputLength',info['length'])
    w,h=min(ow,320),min(oh,320)
    win=Window((ow-w)//2,(oh-h)//2,w,h)
    arrays=[]
    for filename in ('DEM.tif','Blocks.tif','Plants.tif'):
        with rasterio.open(folder/filename) as src: arrays.append(src.read(1,window=win))
    g,m,_=arrays
    if info['water']:
        m[g<0]=7
        g[g<0]=0
    scale=info.get('verticalScale',1)
    if scale!=1:
        g[:]=np.rint((g.astype('float64')-info['minimum'])*scale)
    return dict(w=w,h=h,denominator=1/info.get('uniformScale',1),saved=True,after=[a.ravel().tolist() for a in arrays])
@app.post('/search')
def search():
    try: return {'results':ecology.search(request.json.get('q',''))}
    except Exception as e: return {'error':str(e)},400
@app.post('/preview')
def preview():
    with lock:
        if status['busy']: return {'error':'Wait for the current export to finish.'},409
        try:
            d=request.json
            lat,lon=float(d['lat']),float(d['lon'])
            w,h=min(int(d['w']),320),min(int(d['h']),320)
            if not (-80<=lat<=80 and -180<=lon<=180 and min(w,h)>=32): raise ValueError('Check the coordinates and dimensions.')
            with tempfile.TemporaryDirectory() as tmp:
                folder=Path(tmp)
                pad=relief.HALO
                terrain(lat,lon,w+2*pad,h+2*pad,folder,lambda *a:None)
                with rasterio.open(folder/'Source.tif') as src:
                    raw=src.read(1)
                    cover=ecology.Cover(src.crs,src.transform,src.width,src.height,lambda *a:None).window(Window(pad,pad,w,h)) if d.get('cover',True) else None
                if w==int(d['w']): raw=np.pad(raw[:,pad:-pad],((0,0),(pad,pad)),mode='edge')
                if h==int(d['h']): raw=np.pad(raw[pad:-pad,:],((pad,pad),(0,0)),mode='edge')
                ratio=vertical.requested(d)
                result=dict(w=w,h=h,denominator=ratio,provisional=True)
                for key,opts in [('before',dict(d,strength=0)),('after',d)]:
                    g,m=relief.process(raw,-w//2-pad,-h//2-pad,lat,d['water'],relief.options(opts))
                    m,v=ecology.distribute(g,m,cover,-w//2,-h//2,d['water'],relief.options(opts))
                    if d['water']:
                        m[g<0]=7
                        g=np.maximum(g,0)
                    if ratio>1:
                        result['w'],result['h']=vertical.pixels(w,1/ratio),vertical.pixels(h,1/ratio)
                        def axis(n,k):
                            return np.clip((n/2+(np.arange(k)+.5-k/2)*ratio).astype(int),0,n-1)
                        pick=np.ix_(axis(h,result['h']),axis(w,result['w']))
                        g,m,v=np.rint(g[pick]/ratio).astype('int32'),m[pick],v[pick]
                    result[key]=[g.ravel().tolist(),m.ravel().tolist(),v.ravel().tolist()]
                return result
        except Exception as e: return {'error':str(e)},400
@app.get('/status')
def poll(): return dict(status)
@app.post('/estimate')
def estimate_size():
    d=request.json
    if d.get('project'):
        prior=json.loads((saved_folder_by_name(d['project'])/'info.json').read_text())
        w,h=prior['width'],prior['length']
    else:
        w,h=int(d['w']),int(d['h'])
    if not all(k>=32 and k%32==0 for k in (w,h)): return {'error':'Enter dimensions in multiples of 32 m.'},400
    try: factor=1/vertical.requested(d)
    except (ValueError,TypeError): return {'error':'The scale denominator must be at least 1.'},400
    if d.get('project') and d.get('vertical','fit')=='fit':
        span=max(prior['maximum'],0 if prior['water'] else prior['maximum'])-prior['minimum']
        factor=min(factor,vertical.SPAN/max(span,1))
    return storage(w,h,factor)

@app.post('/start')
def start():
    with lock:
        if status['busy']: return {},409
        d=request.json
        if d.get('project'):
            args=0,0,0,0,False,d
        else:
            args=float(d['lat']),float(d['lon']),int(d['w']),int(d['h']),bool(d['water']),d
        stop.clear()
        status.clear()
        status.update(busy=True,msg='Starting')
        threading.Thread(target=run,args=(args,),daemon=True).start()
    return {}
@app.post('/cancel')
def cancel():
    stop.set()
    return {}
@app.post('/painter')
def painter():
    f=out.parent/'Projects'/status['result']['projectName']/'terrain.world'
    subprocess.Popen(['WP/WorldPainter/worldpainter.exe',str(f)])
    return {}
@app.post('/open')
def show():
    os.startfile(out)
    return {}
if __name__=='__main__':
    threading.Timer(1,lambda:webbrowser.open(f'http://127.0.0.1:{PORT}')).start()
    app.run(port=PORT)
