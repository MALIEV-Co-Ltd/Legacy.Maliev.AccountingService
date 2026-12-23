"""Disposable exact legacy DIAGNOSTIC package-only overlay; never changes source refs."""
import hashlib,json,pathlib,subprocess,sys
STUB="4d785f9478c045d451b6bb7b285cf5c9dcacef2c"
STUB_TREE="a27a41aa0074fc5b65818e6019500aa0710fb1e6"
OLD_DEFAULTS="7edcd961024868513fd5f373cab3dcb261197f77"
DEFAULTS_PATH="src/Legacy.Maliev.ServiceDefaults/Legacy.Maliev.ServiceDefaults.csproj"
TESTS_PATH="Legacy.Maliev.AccountingService.Tests/Legacy.Maliev.AccountingService.Tests.csproj"
SPECS=(
 ("defaults",DEFAULTS_PATH,"2ee01f0ae21206add1f6ee39931362e1346c4a6f","98d8fa0199fe06f2c1b46ffeec22bb9a497b782c",b'    <PackageReference Include="Microsoft.AspNetCore.Authentication.JwtBearer" Version="10.0.12" />\n',b'    <PackageReference Include="Microsoft.Bcl.Cryptography" Version="10.0.16" />\n    <PackageReference Include="Microsoft.AspNetCore.Authentication.JwtBearer" Version="10.0.12" />\n'),
 ("accounting",TESTS_PATH,"a14eec9b9ba5fc94ec291015c97f9e90bd14fc48","6a906608d39452ec5d054ed1639fd1deff7abf79",b'    <PackageReference Include="YamlDotNet" Version="16.3.0" />',b'    <PackageReference Include="YamlDotNet" Version="18.1.2" />'),
)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def blob(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def replace_exact(raw,old,before,after,new):
    need(blob(raw)==before and raw.count(old)==1,"fixture original package bytes mismatch")
    result=raw.replace(old,new)
    need(blob(result)==after and result.count(new)==1 and result.replace(new,old)==raw,"fixture transformed package bytes mismatch")
    return result
def prepare(root):
    roots={"accounting":root,"defaults":root/".dependencies/Legacy.Maliev.ServiceDefaults"}
    need(git(root,"rev-parse","HEAD")==STUB and git(root,"rev-parse","HEAD^{tree}")==STUB_TREE,"wrong inert registration source")
    need(git(roots["defaults"],"rev-parse","HEAD")==OLD_DEFAULTS,"wrong frozen defaults source")
    for r in roots.values():need(not git(r,"diff","HEAD","--name-only"),"fixture source dirty")
    receipts=[]
    for role,p,b,a,old,new in SPECS:
        f=roots[role]/p;raw=f.read_bytes();f.write_bytes(replace_exact(raw,old,b,a,new))
        need(git(roots[role],"diff","HEAD","--name-only").splitlines()==[p],"foreign source mutation")
        receipts.append({"role":role,"path":p,"beforeBlob":b,"afterBlob":a})
    return {"status":"DISPOSABLE_LEGACY_SECURITY_PACKAGE_FIXTURE_NOT_REGISTRATION","stub":STUB,"defaults":OLD_DEFAULTS,"packageOnlyOverlays":receipts,"suppressedAudit":False,"admissionGranted":False,"deploymentAuthorized":False}
def audit(root,evidence):
    projects={"api":root/"Legacy.Maliev.AccountingService.Api/obj/project.assets.json","tests":root/"Legacy.Maliev.AccountingService.Tests/obj/project.assets.json","defaults":root/".dependencies/Legacy.Maliev.ServiceDefaults/src/Legacy.Maliev.ServiceDefaults/obj/project.assets.json"}
    out={}
    for label,path in projects.items():
        m=json.loads(path.read_text());libs=m["libraries"]
        bcl=[x for x in libs if x.startswith("Microsoft.Bcl.Cryptography/")]
        need(bcl==["Microsoft.Bcl.Cryptography/10.0.16"],"actual restored BCL fixed pin differs "+label)
        if label=="tests":need([x for x in libs if x.startswith("YamlDotNet/")]==["YamlDotNet/18.1.2"],"actual restored YAML fixed pin differs")
        v=json.loads((evidence/(label+"-vulnerabilities.json")).read_text())
        need(len(v["projects"])==1,"vulnerability report project missing")
        for proj in v["projects"]:
            for f in proj.get("frameworks",[]):
                for pkg in f.get("topLevelPackages",[])+f.get("transitivePackages",[]):
                    need(not pkg.get("vulnerabilities"),"actual vulnerability remains")
        out[label]={"actualBcl":bcl[0],"actualYaml":"YamlDotNet/18.1.2" if label=="tests" else None,"assetSha256":hashlib.sha256(path.read_bytes()).hexdigest(),"vulnerabilities":0}
    return {"status":"DISPOSABLE_LEGACY_SECURITY_AUDIT_ZERO_REPORTED_VULNERABILITIES_NOT_REGISTRATION","projects":out,"admissionGranted":False,"deploymentAuthorized":False}
if __name__=="__main__":
    root=pathlib.Path(sys.argv[2]).resolve()
    result=prepare(root) if sys.argv[1]=="prepare" else audit(root,pathlib.Path(sys.argv[3]))
    print(json.dumps(result,sort_keys=True))
