from app import *
for a,b in [(-500,800),(3000,6800),(0,4046),(-6000,-4500)]:
    l,t,s=bounds(a,b)
    assert -2032<=l<=a+s-8 and b+s+10<=t<=2032
target=os.environ.get('EARTH_TEST_TARGET','26.3')
r=build(33.3617,126.5292,512,512,False,lambda *a:None,dict(target=target))
print(r)
p=Path(r['path'])
d=n.load(p/'level.dat')['Data']
assert d['DataVersion']==VERSIONS[target]
cnt=0
with rasterio.open(out.parent/'Projects'/p.name/'DEM.tif') as ds:
    terrain=ds.read(1)+r['offset']
with rasterio.open(out.parent/'Projects'/p.name/'Plants.tif') as ds:
    vegetation=ds.read(1)
assert (out.parent/'Projects'/p.name/'Overview.png').exists()
totals=np.zeros(len(names),dtype='int64')
if target=='26.3':
    assert not (p/'datapacks/Earth').exists()
    assert list(map(int,(p/'flexible-build-height.txt').read_text().split()))==[r['min_y'],r['max_y']]*2
    for key in ('world_gen_settings','game_rules'):
        assert n.load(p/'data/minecraft'/(key+'.dat'))['DataVersion']==5023
    region=p/'dimensions/minecraft/overworld/region'
else:
    assert (p/'datapacks/Earth/pack.mcmeta').exists()
    region=p/'region'
for f in region.glob('*.mca'):
    data=f.read_bytes()
    for off in range(0,4096,4):
        start=int.from_bytes(data[off:off+3],'big')*4096
        if not start: continue
        length=int.from_bytes(data[start:start+4],'big')
        ch=n.File.parse(io.BytesIO(zlib.decompress(data[start+5:start+4+length])))
        assert ch['DataVersion']==VERSIONS[target]
        assert int(ch['yPos'])*16==r['min_y']
        x,z=int(ch['xPos'])*16+256,int(ch['zPos'])*16+256
        top=np.full((16,16),-3000)
        trunks=np.zeros_like(top)
        grasses=np.zeros_like(top)
        for sec in ch['sections']:
            states=sec['block_states']
            y=int(sec['Y'])*16
            if 'data' not in states: top[:]=y+15
            else:
                words=np.asarray(states['data'],dtype='uint64')
                bits=max(4,(len(states['palette'])-1).bit_length())
                ids=((words[:,None]>>(np.arange(64//bits,dtype='uint64')*bits))&((1<<bits)-1)).ravel()[:4096].reshape(16,16,16)
                totals+=np.bincount(ids.ravel().astype(int),minlength=len(names))
                trunks+=(ids==17).sum(axis=0)
                grasses+=(ids==16).sum(axis=0)
                top=np.maximum(top,np.where((ids>0)&((ids<16)|(ids>=19)),np.arange(16)[:,None,None]+y,-3000).max(axis=0))
        assert np.array_equal(top,terrain[z:z+16,x:x+16])
        v=vegetation[z:z+16,x:x+16]
        assert np.array_equal(trunks,np.where(v>=4,v,0))
        assert np.array_equal(grasses,v==1)
        cnt+=1
assert cnt==1024
print('passed',cnt,totals[16:19],(vegetation>=4).sum()); assert min(totals[16:19])>0
assert r['painter']

