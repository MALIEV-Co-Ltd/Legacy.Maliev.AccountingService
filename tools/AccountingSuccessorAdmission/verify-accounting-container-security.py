"""Verify actual restored/image package graphs and independent full inventory; never publish."""
import json
import hashlib
from pathlib import Path
import sys

API = "Legacy.Maliev.AccountingService.Api/Legacy.Maliev.AccountingService.Api.csproj"

def need(condition, label):
    if not condition:
        raise ValueError(label)

def package_graph(doc):
    libs=doc.get("libraries")
    need(isinstance(libs,dict),"missing library graph")
    result={}
    for name, meta in libs.items():
        if meta.get("type") != "package":
            continue
        need("/" in name,"malformed package identity")
        package, version = name.rsplit("/",1)
        key=package.casefold()
        need(key and version and key not in result,"duplicate package version: "+package)
        sha=meta.get("sha512")
        need(isinstance(sha,str) and sha,"empty package digest: "+package)
        if sha.startswith("sha512-"):sha=sha[7:]
        result[key]=(version,sha)
    need(result,"empty package graph")
    return result

def audited_project(data):
    need(data.get("version")==1 and not data.get("problems"),"NuGet report diagnostic")
    projects=data.get("projects")
    need(isinstance(projects,list) and len(projects)==1,"single exact API project required")
    p=projects[0]
    need(str(p.get("path","")).endswith(API) and not p.get("problems"),"wrong API project or diagnostics")
    return p

def inventory_graph(p):
    frames=p.get("frameworks")
    need(isinstance(frames,list) and len(frames)==1,"single complete target required")
    frame=frames[0]
    need(str(frame.get("framework","")).startswith("net11.0"),"target must be net11.0")
    packages={}
    for k in ("topLevelPackages","transitivePackages"):
        for row in frame.get(k,[]):
            key=str(row.get("id","")).casefold()
            version=row.get("resolvedVersion")
            need(key and isinstance(version,str) and version and key not in packages,"duplicate or malformed inventory package")
            packages[key]=version
    need(packages,"empty complete package inventory")
    return packages

def verify(assets,audited_assets,inventory,vulnerabilities,runtime):
    deployed=package_graph(assets)
    audited=package_graph(audited_assets)
    need(deployed==audited,"audit restore changed exact package graph")
    full=audited_project(inventory)
    report=audited_project(vulnerabilities)
    need(full["path"]==report["path"],"inventory/report project mismatch")
    complete=inventory_graph(full)
    expected={k:v[0] for k,v in deployed.items()}
    need(complete==expected,"complete inventory and actual restored package set differ: missing="+str(sorted(set(expected)-set(complete)))+" surplus="+str(sorted(set(complete)-set(expected))))
    frames=report.get("frameworks",[])
    need(isinstance(frames,list),"malformed vulnerability report")
    findings=[]
    for frame in frames:
        for k in ("topLevelPackages","transitivePackages"):
            for row in frame.get(k,[]):
                for advisory in row.get("vulnerabilities",[]):
                    findings.append((row.get("id"),advisory.get("advisoryUrl")))
    need(not findings,"vulnerable packages: "+repr(findings))
    runtime_graph=package_graph(runtime)
    need(all(k in deployed and deployed[k]==v for k,v in runtime_graph.items()),"runtime package graph not exact subset of audited restored package graph")
    need(str(runtime.get("runtimeTarget",{}).get("name","")).startswith(".NETCoreApp,Version=v11.0"),"published app runtime target not net11.0")
    return {"restoredPackageCount": len(deployed),"runtimePackageCount":len(runtime_graph),"vulnerabilityCount":0,"published":False,"packages":[{"package":k,"version":v[0],"sha512":v[1],"runtime":k in runtime_graph} for k,v in sorted(deployed.items())]}

def main():
    paths=[Path(x) for x in sys.argv[1:6]]
    need(len(paths)==5 and len(sys.argv)==7,"need five input files and output")
    result=verify(*(json.loads(x.read_text()) for x in paths))
    result["inputDigests"]=[{"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]
    Path(sys.argv[6]).write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("packages","inputDigests")},sort_keys=True))

if __name__=="__main__":main()
