import json, os, shutil, subprocess, tempfile
from pathlib import Path

def dependencies():
    import voxy_env as env
    mods=Path(os.environ.get('EARTHBLOCKS_MODS',env.p.parent/'profiles/Build/mods'))
    files=[mods/'voxy-0.2.21-beta.jar']
    for pattern in ['fabric-api-*+26.3.jar','sodium-fabric-*+mc26.3.jar']:
        matches=list(mods.glob(pattern))
        if len(matches)!=1: raise FileNotFoundError(str(mods/pattern))
        files.extend(matches)
    for f in [*files,env.java,Path(__file__).with_name('earthblocks-bake.jar')]:
        if not f.is_file(): raise FileNotFoundError(str(f))
    return env,files

def bake(dest,low,top,progress):
    env,files=dependencies()
    project=dest.parent.parent if dest.parent.name=='Minecraft' else dest.parent
    log=project/(dest.name+'-voxy.log')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        work=Path(tmp).resolve()
        mods=work/'mods'
        mods.mkdir()
        for src in [*files,Path(__file__).with_name('earthblocks-bake.jar')]:
            shutil.copyfile(src,mods/src.name)
        args=[str(env.java),'-Xmx3G','-XX:StackShadowPages=32','-Djava.library.path='+str(env.native),
              '-Dearth.source='+str(dest.resolve()),'-Dearth.low='+str(low//16),'-Dearth.high='+str(top//16-1),
              '-cp',env.cp,env.v['mainClass'],'--gameDir',str(work),'--version','26.3','--accessToken','0']
        with log.open('wb') as stream:
            proc=subprocess.Popen(args,cwd=work,stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                while proc.poll() is None:
                    marker=work/'progress'
                    line=marker.read_text().split() if marker.exists() else []
                    n,total=map(int,line) if len(line)==2 else (0,1)
                    progress('Prebuilding Voxy LODs',n,total)
                    try: proc.wait(timeout=.5)
                    except subprocess.TimeoutExpired: pass
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        if proc.returncode or not (work/'verified').exists():
            raise RuntimeError('Voxy LOD generation failed · '+str(log))
        cache=work/'baked'
        config=dict(version=1,disabled=False,sectionStorageConfig=dict(TYPE='Serializer',storage=dict(
            TYPE='CompressionAdaptor',compressor=dict(TYPE='ZSTD',compressionLevel=1),delegate=dict(TYPE='RocksDB'))))
        (cache/'config.json').write_text(json.dumps(config))
        cache.rename(dest/'voxy')
