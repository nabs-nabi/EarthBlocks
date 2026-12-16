"""Exercise the complete exporter with a synthetic high-relief DEM."""
import tempfile,os,io,zlib
from pathlib import Path
from unittest.mock import patch
import app,numpy as np,rasterio,nbtlib
from rasterio.transform import from_origin

def fixture(lat,lon,w,h,folder,progress):
    with rasterio.open(folder/'Source.tif','w',driver='GTiff',width=w,height=h,count=1,dtype='float32',
                       crs='EPSG:3857',transform=from_origin(-w/2,h/2,1,1),tiled=True) as ds:
        ds.write(dem.astype('float32'),1)

def check(result):
    if result['uniformScale']!=1:
        with rasterio.open(app.out.parent/'Projects'/result['projectName']/'Output'/'DEM.tif') as src:
            grid=src.read(1).astype('int32')
            assert abs(src.transform.a*result['uniformScale']-1)<1e-8
            assert grid.min()==dem.min() and grid.max()==dem.max()
    else: grid=dem
    seen=np.zeros_like(grid)
    for p in result['parts']:
        dest=app.out/p['name']
        data=nbtlib.load(dest/'level.dat')['Data']
        assert data['LevelName']==p['name']
        if result['target']=='26.3':
            assert list(map(int,(dest/'flexible-build-height.txt').read_text().split()))==[p['low'],p['top']-1]*2
        for f in dest.rglob('*.mca'):
            raw=f.read_bytes()
            for k in range(0,4096,4):
                addr=int.from_bytes(raw[k:k+3],'big')*4096
                if not addr: continue
                ch=nbtlib.File.parse(io.BytesIO(zlib.decompress(raw[addr+5:])))
                z=p['z']+p['length']//2+16*int(ch['zPos'])
                x=p['x']+p['width']//2+16*int(ch['xPos'])
                high=np.full((16,16),-9999)
                for s in ch['sections']:
                    y=int(s['Y'])*16
                    assert p['low']<=y<p['top']
                    states=s['block_states']
                    if 'data' not in states: high[:]=y+15
                    else:
                        words=np.asarray(states['data'],dtype='uint64')
                        blocks=((words[:,None]>>(np.arange(16,dtype='uint64')*4))&15).reshape(16,16,16)
                        high=np.maximum(high,np.where(blocks>0,y+np.arange(16)[:,None,None],-9999).max(axis=0))
                x0,x1=max(x,0),min(x+16,grid.shape[1])
                z0,z1=max(z,0),min(z+16,grid.shape[0])
                orig=grid[z0:z1,x0:x1]
                mask=np.ones_like(high,dtype=bool)
                mask[z0-z:z1-z,x0-x:x1-x]=False
                assert (high[mask]==-9999).all()
                high=high[z0-z:z1-z,x0-x:x1-x]
                expected=np.rint((orig-p['minimum'])*p['scale'])+p['minimum']+p['offset']
                assert np.array_equal(high,expected)
                seen[z0:z1,x0:x1]+=1
    assert np.all(seen==1)

dem=np.tile(np.rint(np.linspace(0,8849,128)).astype('int32'),(32,1))
with tempfile.TemporaryDirectory(dir='.') as tmp,patch.object(app,'terrain',fixture):
    app.out=Path(tmp).resolve()/'Worlds'
    app.out.mkdir()
    for target in app.VERSIONS:
        for mode,denom in [('fit',1),('fit',3),('split',1)]:
            r=app.build(0,0,128,32,False,lambda *a:None,dict(target=target,vertical=mode,denominator=denom,cover=False,plants=False,strength=0,mode='single',surface='stone'))
            print(target,mode,len(r['parts']),r['verticalScale'],'WorldPainter',r['painter'])
            if not r['painter']: print((app.out.parent/'Projects'/r['projectName']/'Painter.log').read_bytes()[-450:])
            assert r['painter']
            assert len(r['parts'])==(1 if mode=='fit' else 4)
            factor=min(1/denom,4046/8849) if mode=='fit' else 1
            assert r['uniformScale']==factor
            assert (r['outputWidth'],r['outputLength'])==(round(128*factor),round(32*factor))
            check(r)
for a,b in [(0,4046),(0,4047),(-11000,8849),(-7200,-4900),(1200,8849)]:
    m=app.vertical.mapping(0,0,32,32,a,b,True,'26.3')
    assert m.low+8<=m.y(a)<m.y(max(0,b))<=m.top-10
print('OK')
