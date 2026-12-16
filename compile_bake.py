import os, shutil, subprocess, zipfile, json, tempfile
from pathlib import Path
import voxy_env as e

mods=Path(os.environ.get('EARTHBLOCKS_MODS',e.p.parent/'profiles/Build/mods'))
javac=shutil.which('javac')
if javac is None:
    raise RuntimeError('Add the JDK 25 bin directory to PATH.')
dependencies=[mods/'voxy-0.2.21-beta.jar',mods/'nabs-voxy-height-compat-1.3.0+26.3.jar']
for jar in dependencies:
    if not jar.is_file():
        raise FileNotFoundError(jar)
classpath=os.pathsep.join([e.cp,*map(str,dependencies)])
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)
    subprocess.run([javac,'-proc:none','-cp',classpath,'-d',tmp,'Baker.java','MeshProbe.java'],check=True)
    with zipfile.ZipFile('earthblocks-bake.jar','w') as jar:
        jar.writestr('fabric.mod.json',json.dumps(dict(schemaVersion=1,id='earthblocks_bake',version='1.0.0',entrypoints=dict(preLaunch=['earthblocks.Baker']))))
        for f in out.rglob('*.class'): jar.write(f,f.relative_to(out))
