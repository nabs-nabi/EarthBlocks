from app import *
import tempfile
def test_overlap():
    z,x=np.mgrid[:120,:800].astype('f')
    a=33+np.sin(x*.11)*8+z*.31
    opts=relief.options(dict(strength=100))
    args=(37,True,opts)
    expected=relief.process(a,-400,-60,*args)
    left=relief.process(a[:,:560],-400,-60,*args)
    right=relief.process(a[:,512:],112,-60,*args)
    for i,grid in enumerate(expected):
        assert np.array_equal(grid,np.hstack((left[i],right[i])))
    opts['strength']=0
    assert np.array_equal(relief.process(a,-400,-60,*args)[0],np.rint(a[24:-24,24:-24]))
    print('overlap and zero strength OK')

def test_blocks():
    for mode in ['custom','single','natural']:
        opts=relief.options(dict(mode=mode,surface='granite',soil='tuff',core='sandstone'))
        a=np.full((64,64),31,dtype='f')
        g,m=relief.process(a,-32,-32,37,True,opts)
        b=chunk(0,0,g,m,-16,-17,None if mode=='natural' else names.index(opts['soil']),names.index(opts['core']))
        ch=n.File.parse(io.BytesIO(zlib.decompress(b)))
        layers=[]
        for sec in ch['sections']:
            states=sec['block_states']
            if 'data' in states:
                words=np.asarray(states['data'],dtype='uint64')
                ids=((words[:,None]>>(np.arange(16,dtype='uint64')*4))&15).reshape(16,16,16)
            else:
                ids=np.full((16,16,16),names.index(str(states['palette'][0]['Name'])[10:]))
            layers.append(ids)
        volume=np.concatenate(layers)
        assert (volume[0]==2).all()
        if mode=='custom':
            assert (volume[-1]==9).all() and (volume[-4:-1]==15).all() and (volume[1:-4]==14).all()
        if mode=='single': assert (volume[1:]==9).all()
        if mode=='natural': assert (volume[-1]==m).all() and len(np.unique(m))>1
        print(mode,'OK')
test_overlap()
test_blocks()
