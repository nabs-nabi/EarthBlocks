from app import *
import zipfile
assert rock_ramp==['blackstone','mud','smooth_basalt','basalt','cobbled_deepslate','deepslate','tuff','dead_brain_coral_block','stone','andesite']
for version in VERSIONS:
    jar=Path(os.environ['APPDATA'])/f'.minecraft/versions/{version}/{version}.jar'
    with zipfile.ZipFile(jar) as game:
        for key in rock_ramp:
            game.getinfo(f'assets/minecraft/blockstates/{key}.json')
z,x=np.mgrid[-32:32,-32:32].astype('f')
raw=500+x*2
for i,key in enumerate(rock_ramp,1):
    opts=relief.options(dict(strength=0,rockMin=i,rockMax=i))
    g,m=relief.process(raw,-32,-32,37,False,opts)
    m,_=ecology.distribute(g,m,np.full(m.shape,60),-8,-8,False,opts)
    assert (m==names.index(key)).all(),key
for version in VERSIONS.values():
    g=np.full((16,16),24)
    m=np.resize(rock_ids,(16,16))
    for decor in [None,{1:[(10,1,1,17)]}]:
        b=chunk(0,0,g,m,0,-1,decor=decor,version=version)
        ch=n.File.parse(io.BytesIO(zlib.decompress(b)))
        states=ch['sections'][1]['block_states']
        words=np.asarray(states['data'],dtype='uint64')
        ids=((words[:,None]>>(np.arange(12,dtype='uint64')*5))&31).ravel()[:4096].reshape(16,16,16)
        assert (ids[5:9]==m).all()
        for i in range(10):
            assert str(states['palette'][int(ids[8,0,i])]['id' if version==5023 else 'Name'])=='minecraft:'+rock_ramp[i]
        if decor: assert ids[10,1,1]==17
print('10 shades passed, both versions')
raw=500+30*np.sin(np.arange(512,dtype='f')[:,None]/10)+30*np.cos(np.arange(512,dtype='f')[None,:]/10)
g,m=relief.process(raw,-256,-256,37,False,relief.options({}))
print([int((m==k).sum()) for k in rock_ids])
assert set(rock_ids)<=set(np.unique(m))
