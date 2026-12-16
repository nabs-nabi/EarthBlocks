from pathlib import Path
import io,json,time,zlib,struct,functools
import numpy as np
import nbtlib as n
C,S,I,B,L=n.Compound,n.String,n.Int,n.Byte,n.Long
def mc(s): return S('minecraft:'+s)
VERSIONS={'26.3':5023,'1.21.11':4671}

def legacy_pack(root,low,top):
    pack=root/'datapacks'/'Earth'
    path=pack/'data/minecraft/dimension_type'
    path.mkdir(parents=True)
    (pack/'pack.mcmeta').write_text(json.dumps(dict(pack=dict(min_format=[94,1],max_format=[94,1],description='EarthBlocks'))))
    import zipfile,os
    jar=Path(os.environ['APPDATA'])/'.minecraft/versions/1.21.11/1.21.11.jar'
    with zipfile.ZipFile(jar) as game:
        dim=json.loads(game.read('data/minecraft/dimension_type/overworld.json'))
    dim.update(height=top-low,logical_height=top-low,min_y=low)
    dim['attributes']['minecraft:visual/cloud_height']=top-8
    (path/'overworld.json').write_text(json.dumps(dim))

def meta(root,low,top,spawn,target='1.21.11',level_name=None):
    version=VERSIONS[target]
    packs=[S('vanilla')]
    if target=='26.3':
        # HeightSettings.read expects inclusive physical and placement limits.
        if low%16 or top%16 or not -2032<=low<=-64 or not 320<=top<=2032:
            raise ValueError('Check the Flexible Build Height range.')
        (root/'flexible-build-height.txt').write_text(
            f'{low} {top-1} {low} {top-1}\n',encoding='ascii')
    else:
        legacy_pack(root,low,top)
        packs.append(S('file/Earth'))
    flat=C(dict(type=mc('flat'),settings=C(dict(biome=mc('plains'),features=B(0),lakes=B(0),
        structure_overrides=n.List[S](),layers=n.List[C]([C(dict(block=mc('air'),height=I(1)))])))))
    dims=C({'minecraft:overworld':C(dict(type=mc('overworld'),generator=flat))})
    for key,preset in [('the_nether','nether'),('the_end','end')]:
        dims['minecraft:'+key]=C(dict(type=mc(key),generator=C(dict(type=mc('noise'),settings=mc(preset),
            biome_source=C(dict(type=mc('the_end'))) if preset=='end' else C(dict(type=mc('multi_noise'),preset=mc('nether')))))))
    data=C(dict(DataVersion=I(version),version=I(19133),Version=C(dict(Id=I(version),Name=S(target),Series=S('main'),Snapshot=B(0))),
        LevelName=S(level_name or root.parent.name),LastPlayed=L(int(time.time()*1000)),GameType=I(1),allowCommands=B(1),initialized=B(1),
        spawn=C(dict(pos=n.IntArray([0,spawn,0]),dimension=mc('overworld'),yaw=n.Float(0),pitch=n.Float(0))),game_rules=C({'minecraft:respawn_radius':I(0)}),
        DataPacks=C(dict(Enabled=n.List[S](packs),Disabled=n.List[S]())),
        WorldGenSettings=C(dict(seed=L(0),generate_features=B(0),bonus_chest=B(0),dimensions=dims))))
    if target=='26.3':
        data['version_history']=n.List[I]([I(version)])
        data['difficulty_settings']=C(dict(hardcore=B(0),locked=B(0),difficulty=S('normal')))
        folder=root/'data/minecraft'
        folder.mkdir(parents=True)
        generation=data.pop('WorldGenSettings')
        generation['generate_structures']=generation.pop('generate_features')
        for key,value in [('world_gen_settings',generation),('game_rules',data.pop('game_rules'))]:
            n.File(dict(DataVersion=I(version),data=value)).save(folder/(key+'.dat'),gzipped=True)
    n.File({'Data':data}).save(root/'level.dat',gzipped=True)

names='air stone bedrock dirt grass_block sand snow_block water andesite granite gravel coarse_dirt moss_block packed_ice sandstone tuff short_grass oak_log oak_leaves blackstone mud smooth_basalt basalt cobbled_deepslate deepslate dead_brain_coral_block'.split()
# Keep legacy raster and vegetation indices stable.
rock_ramp='blackstone mud smooth_basalt basalt cobbled_deepslate deepslate tuff dead_brain_coral_block stone andesite'.split()
rock_ids=np.array([names.index(k) for k in rock_ramp],dtype='uint8')
preview_colors='000000 898989 333333 94603e 80b153 ead698 f5fbff 447cca 999a9a ac7566 a79889 84613e 526f32 9acdec dbbf86 646866 89bf4c 704627 336a3e 28232c 393337 414145 48484c 505054 59595d 777477'.split()
snow_block=names.index('snow_block')
snow_layer_start=len(names)
max_snow_layers=6
assert len(preview_colors)==len(names) and snow_layer_start+max_snow_layers<=32
def state(key,version,layers=None):
    c=C(dict(Name=mc(key)))
    if key=='water': c['Properties']=C(dict(level=S('0')))
    if key=='grass_block': c['Properties']=C(dict(snowy=S('false')))
    if key in ('oak_log','basalt','deepslate'): c['Properties']=C(dict(axis=S('y')))
    if key=='oak_leaves': c['Properties']=C(dict(distance=S('7'),persistent=S('true'),waterlogged=S('false')))
    if layers is not None: c['Properties']=C(dict(layers=S(str(layers))))
    if version==5023:
        c['id']=c.pop('Name')
        if 'Properties' in c: c['properties']=c.pop('Properties')
    return c
palettes={v:n.List[C]([state(k,v) for k in names]) for v in VERSIONS.values()}
snow_palettes={v:n.List[C]([*p,*(state('snow',v,layers) for layers in range(1,max_snow_layers+1))])
               for v,p in palettes.items()}
@functools.lru_cache(None)
def section(y,key,version):
    return C(dict(Y=B(y),biomes=C(dict(palette=n.List[S]([mc('plains')]))),
        block_states=C(dict(palette=n.List[C]([palettes[version][key]])))))
compact={v:n.List[C](p[:16]) for v,p in palettes.items()}
def greenery(heights,plants):
    # Include trunks up to two blocks beyond this chunk so foliage crosses edges.
    result={}
    def put(y,z,x,k):
        result.setdefault(int(y)//16,[]).append((int(y)%16,int(z),int(x),k))
    j,i=np.where(plants[2:18,2:18]==1)
    for z,x in zip(j,i): put(heights[z+2,x+2]+1,z,x,16)
    for j,i in zip(*np.where(plants>=4)):
        z,x=int(j)-2,int(i)-2
        base=int(heights[j,i])
        top=base+int(plants[j,i])
        for dy,r in [(-2,2),(-1,2),(0,1),(1,1)]:
            for v in range(max(0,z-r),min(16,z+r+1)):
                for u in range(max(0,x-r),min(16,x+r+1)):
                    if abs(v-z)==r and abs(u-x)==r: continue
                    put(top+dy,v,u,18)
        if 0<=z<16 and 0<=x<16:
            for y in range(base+1,top+1): put(y,z,x,17)
    return result

def pack(ids,version):
    highest=int(ids.max())
    if highest>=16:
        flat=np.pad(ids.ravel(),(0,8)).reshape(-1,12).astype('uint64')
        words=(flat<<(5*np.arange(12,dtype='uint64'))).sum(axis=1)
        palette=(snow_palettes if highest>=snow_layer_start else palettes)[version]
    else:
        words=(ids.reshape(-1,16).astype('uint64')<<(4*np.arange(16,dtype='uint64'))).sum(axis=1)
        palette=compact[version]
    return C(dict(palette=palette,data=n.LongArray(words.view('int64'))))

def snow_depth(chunk_x,chunk_z,ground,halo):
    # Neighbors from the exporter's two-block margin keep slopes continuous across chunks.
    if halo is None:
        halo=np.pad(ground,2,mode='edge')
    west,east=halo[2:-2,1:-3],halo[2:-2,3:-1]
    north,south=halo[1:-3,2:-2],halo[3:-1,2:-2]
    slope=np.hypot((east-west)*.5,(south-north)*.5)
    hollow=(west+east+north+south)*.25-ground
    rows,cols=np.ogrid[16*chunk_z:16*(chunk_z+1),16*chunk_x:16*(chunk_x+1)]
    drift=np.sin(.16*cols+.11*rows)+.7*np.sin(.09*rows-.21*cols)
    depth=3.5+drift+np.clip(hollow,-1,2)-np.minimum(slope,3)
    return np.clip(np.rint(depth),1,max_snow_layers).astype('int32')

subsoil=np.array([0,1,2,3,3,5,1,10,8,9,10,3,3,13,14,15,*range(16,len(names))])
def chunk(x,z,h,m,lo,sea,soil=None,core=1,decor=None,version=4671,*,height_halo=None,snow_layers=True):
    decor=decor or {}
    under=subsoil[m] if soil is None else soil
    sections=n.List[C]()
    outside=m==0
    partial=outside.any()
    if partial:
        h=np.where(outside,lo,h)
    mn,mx=int(h.min()),int(h.max())
    snow=(m==snow_block)&(h>=sea) if snow_layers else None
    top=max(mx,sea)
    if snow is not None and snow.any():
        depth=snow_depth(x,z,h,height_halo)
        snow_y=h[snow]+1
        snow_low,snow_high=int(snow_y.min()),int(snow_y.max())
        top=max(top,snow_high)
    else:
        snow_low,snow_high=0,-16
    for y in range(lo//16,max(top//16,max(decor,default=lo//16))+1):
        base=y*16
        if base!=lo and base+15<mn-3:
            sections.append(section(y,core,version))
            continue
        if not partial and base>mx and base+15<=sea:
            sections.append(section(y,7,version))
            continue
        a=np.arange(base,base+16)[:,None,None]
        d=h-a
        ids=np.where(d<0,np.where(a<=sea,7,0),np.where(d==0,m,
            np.where(d<=3,under,core)))
        if base==lo: ids[0]=2
        if base<=snow_high and base+15>=snow_low:
            rows,cols=np.where(snow&(h+1>=base)&(h+1<base+16))
            ids[h[rows,cols]+1-base,rows,cols]=snow_layer_start+depth[rows,cols]-1
        for dy,j,i,k in decor.get(y,()):
            if ids[dy,j,i]==0 or (k==17 and 16<=ids[dy,j,i]<=18):
                ids[dy,j,i]=k
        if partial: ids[:,outside]=0
        s=section(y,1,version).copy()
        s['block_states']=pack(ids,version)
        sections.append(C(s))
    f=n.File(dict(DataVersion=I(version),xPos=I(x),zPos=I(z),yPos=I(lo//16),Status=mc('full'),
        LastUpdate=L(0),InhabitedTime=L(0),isLightOn=B(0),sections=sections,block_entities=n.List[C](),
        structures=C(dict(starts=C(),References=C()))))
    buf=io.BytesIO()
    f.write(buf)
    return zlib.compress(buf.getvalue(),2)
def regions(root,w,h,read,lo,sea,progress,soil=None,core=1,target='1.21.11',*,snow_layers=True):
    folder=root/('dimensions/minecraft/overworld/region' if target=='26.3' else 'region')
    folder.mkdir(parents=True)
    # Centre the logical terrain at (0,0). Only the edge chunks have void padding.
    left,north=-(w//2)//16,-(h//2)//16
    right,south=(w-w//2+15)//16,(h-h//2+15)//16
    done=0
    for rz in range(north//32,(south-1)//32+1):
        for rx in range(left//32,(right-1)//32+1):
            x0,x1=max(left,rx*32),min(right,rx*32+32)
            z0,z1=max(north,rz*32),min(south,rz*32+32)
            heights,materials,plants=read(x0*16+w//2,z0*16+h//2,(x1-x0)*16,(z1-z0)*16)
            ground=heights[2:-2,2:-2]
            header=bytearray(8192)
            with (folder/f'r.{rx}.{rz}.mca').open('wb') as out:
                out.write(header)
                for z in range(z0,z1):
                    progress('Writing chunks',done,(right-left)*(south-north))
                    for x in range(x0,x1):
                        i,j=(z-z0)*16,(x-x0)*16
                        halo=heights[i:i+20,j:j+20]
                        decor=greenery(halo,plants[i:i+20,j:j+20]) if plants is not None else None
                        b=chunk(x,z,ground[i:i+16,j:j+16],materials[i:i+16,j:j+16],
                                lo,sea,soil,core,decor,VERSIONS[target],
                                height_halo=halo,snow_layers=snow_layers)
                        k=4*(x%32+32*(z%32))
                        struct.pack_into('>I',header,k,(out.tell()//4096)*256+(len(b)+4100)//4096)
                        struct.pack_into('>I',header,k+4096,int(time.time()))
                        out.write(struct.pack('>IB',len(b)+1,2)+b+bytes(-(len(b)+5)%4096))
                        done+=1
                out.seek(0)
                out.write(header)

