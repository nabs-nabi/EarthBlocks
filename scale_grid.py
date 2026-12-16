"""Build a block grid at one isotropic scale. Keep source elevations in metres."""
from dataclasses import replace
import numpy as np
import rasterio
from rasterio.windows import Window
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
from vertical import pixels

def grid(folder,inputs,part,progress):
    scale=part.scale
    width,height=pixels(part.width,scale),pixels(part.length,scale)
    dst=folder/'Output'
    dst.mkdir()
    step=1/scale
    affine=from_origin(-width*step/2,height*step/2,step,step)
    for src,filename in zip(inputs,['DEM.tif','Blocks.tif','Plants.tif']):
        profile=dict(src.profile,width=width,height=height,transform=affine,BIGTIFF='IF_SAFER')
        with rasterio.open(dst/filename,'w',**profile) as out:
            for z in range(0,height,1024):
                for x in range(0,width,1024):
                    dx,dz=min(width-x,1024),min(height-z,1024)
                    win=Window(x,z,dx,dz)
                    progress('Applying uniform XYZ scale · '+filename,z*width+x*dz,width*height)
                    a=np.empty((dz,dx),src.dtypes[0])
                    reproject(rasterio.band(src,1),a,dst_transform=out.window_transform(win),dst_crs=src.crs,
                              resampling=Resampling.bilinear if filename=='DEM.tif' else Resampling.nearest,
                              warp_mem_limit=64)
                    if filename=='Plants.tif':
                        j,i=np.ogrid[z:z+dz,x:x+dx]
                        a[(j-height//2)**2+(i-width//2)**2<=16]=0
                    out.write(a,1,window=win)
    # Preserve the summit and valley if the averaging filter would erase them.
    if part.minimum!=part.maximum and width*height>1:
        src=inputs[0]
        pending={part.minimum,part.maximum}
        points=[]
        for _,win in src.block_windows():
            data=src.read(1,window=win)
            for value in sorted(pending):
                if not np.any(data==value): continue
                j,i=np.unravel_index(np.argmax(data==value),data.shape)
                x=int(np.clip((win.col_off+i+.5-src.width/2)*scale+width/2,0,width-1))
                z=int(np.clip((win.row_off+j+.5-src.height/2)*scale+height/2,0,height-1))
                if points and (x,z)==points[0][:2]:
                    if width>1: x=x+1 if x+1<width else x-1
                    else: z=z+1 if z+1<height else z-1
                points.append((x,z,value,win.col_off+i,win.row_off+j))
                pending.remove(value)
            if not pending: break
        with rasterio.open(dst/'DEM.tif','r+') as elevations,rasterio.open(dst/'Blocks.tif','r+') as material,rasterio.open(dst/'Plants.tif','r+') as veg:
            for x,z,value,i,j in points:
                win=Window(x,z,1,1)
                elevations.write(np.array([[value]],'int16'),1,window=win)
                material.write(inputs[1].read(1,window=Window(i,j,1,1)),1,window=win)
                veg.write(np.zeros((1,1),'uint8'),1,window=win)
    return replace(part,width=width,length=height)
