from pathlib import Path
import tempfile, numpy as np, rasterio, app
from unittest.mock import patch
from rasterio.transform import from_origin

def fixture(lat,lon,w,h,folder,progress):
    with rasterio.open(folder/'Source.tif','w',driver='GTiff',width=w,height=h,count=1,dtype='float32',
                       crs='EPSG:3857',transform=from_origin(-w/2,h/2,1,1),tiled=True) as ds:
        ds.write(np.tile(np.linspace(0,8849,w,dtype='float32'),(h,1)),1)

def test_export():
    with tempfile.TemporaryDirectory(dir='.') as tmp,patch.object(app,'terrain',fixture),patch.object(app,'out',Path(tmp).resolve()/'Worlds'):
        app.out.mkdir()
        for enabled in (False,True):
            opts=dict(target='26.3',voxy=enabled,cover=False,plants=False,strength=0,mode='single',surface='stone')
            if enabled: opts['project']=r['projectName']
            r=app.build(0,0,128,32,False,lambda *a:None,opts)
            dest=Path(r['path'])
            if not r['painter']: print((app.out.parent/'Projects'/r['projectName']/'Painter.log').read_bytes()[-600:])
            assert (dest/'level.dat').exists()
            assert (dest/'voxy/config.json').exists()==enabled==r['voxy']
            assert bool(list(dest.glob('voxy/*/storage/CURRENT')))==enabled
            print('Voxy',enabled,r['actual'],r['min_y'],r['max_y'],'WorldPainter',r['painter'])
        opts.update(vertical='split',voxy=True)
        split=app.build(0,0,128,32,False,lambda *a:None,opts)
        assert len(split['parts'])==4
        for part in split['parts']:
            assert list((app.out/part['name']).glob('voxy/*/storage/CURRENT'))
        print('split caches',len(split['parts']))
if __name__=='__main__': test_export()
