import json, os, pathlib, subprocess, time
p=pathlib.Path(os.environ["APPDATA"])/"ModrinthApp"/"meta"
vid="26.3-0.20.1"
version=p/"versions"/vid
v=json.loads((version/(vid+".json")).read_text(encoding="utf-8-sig"))
def allowed(lib):
    if "rules" not in lib: return True
    ok=False
    for rule in lib["rules"]:
        osrule=rule.get("os",{})
        if osrule.get("name","windows")!="windows": continue
        if osrule.get("arch") not in (None,"x86_64","amd64"): continue
        if rule.get("features"): continue
        ok=rule["action"]=="allow"
    return ok
libraries=[]
for lib in v["libraries"]:
    if not allowed(lib): continue
    artifact=lib.get("downloads",{}).get("artifact")
    if artifact: name=artifact["path"]
    else:
        group,module,rev,*classifier=lib["name"].split(":")
        name=f"{group.replace('.','/')}/{module}/{rev}/{module}-{rev}{('-'+classifier[0]) if classifier else ''}.jar"
    path=p/"libraries"/name
    if not path.exists(): raise FileNotFoundError(path)
    libraries.append(path)
cp=os.pathsep.join(str(x) for x in [*libraries,version/(vid+".jar")])
java=p/"java_versions"/"zulu25.34.17-ca-jre25.0.3-win_x64"/"bin"/"java.exe"
native=p/"natives"/vid
