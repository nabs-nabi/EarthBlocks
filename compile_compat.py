from pathlib import Path
import tempfile,subprocess,zipfile,os
import voxy_env as env
project=Path('../NabsVoxyHeightCompat-26.3').resolve()
mods=env.p.parent/'profiles/Build/mods'
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'classes'
    for dep in [next(mods.glob('fabric-api-*.jar')),next(x for x in env.libraries if x.name.startswith('fabric-loader-'))]:
        with zipfile.ZipFile(dep) as z:
            for file in z.namelist():
                if file.endswith('.jar'): z.extract(file,tmp)
    cp=env.cp+';'+str(mods/'voxy-0.2.21-beta.jar')+';'+str(Path(tmp)/'META-INF/jars/*')
    subprocess.run(['C:/Program Files/Java/jdk-25.0.2/bin/javac.exe','-proc:none','-cp',cp,'-d',out,*(project/'src/main/java').rglob('*.java')],check=True)
    with zipfile.ZipFile(project/'build/libs/nabs-voxy-height-compat-1.3.0+26.3.jar','w') as jar:
        for root in [out,project/'src/main/resources']:
            for f in root.rglob('*'):
                if f.is_file(): jar.write(f,f.relative_to(root))
