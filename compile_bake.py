import voxy_env as e, subprocess, zipfile, json, tempfile
from pathlib import Path
from voxy_bake import dependencies
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)
    subprocess.run(['C:/Program Files/Java/jdk-25.0.2/bin/javac.exe','-proc:none','-cp',e.cp+';'+str(e.p.parent/'profiles/Build/mods/voxy-0.2.21-beta.jar')+';../NabsVoxyHeightCompat-26.3/build/libs/nabs-voxy-height-compat-1.3.0+26.3.jar','-d',tmp,'Baker.java','MeshProbe.java'],check=True)
    with zipfile.ZipFile('earthblocks-bake.jar','w') as jar:
        jar.writestr('fabric.mod.json',json.dumps(dict(schemaVersion=1,id='earthblocks_bake',version='1.0.0',entrypoints=dict(preLaunch=['earthblocks.Baker']))))
        for f in out.rglob('*.class'): jar.write(f,f.relative_to(out))
