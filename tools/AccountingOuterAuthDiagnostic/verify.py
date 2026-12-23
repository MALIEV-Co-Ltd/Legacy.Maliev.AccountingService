import hashlib,json,pathlib,subprocess,sys
A='74e5c9eda8696ebe9cf5c2dcd30321148b32ff0b'
D='7edcd961024868513fd5f373cab3dcb261197f77'
C='78e48ffc4ee000df0510cba5e7c7a3c4c4d539d7'
I='Legacy.Maliev.AuthService.Infrastructure/Legacy.Maliev.AuthService.Infrastructure.csproj'
P='Legacy.Maliev.AuthService.Api/Legacy.Maliev.AuthService.Api.csproj'
T='Legacy.Maliev.AuthService.Tests/Legacy.Maliev.AuthService.Tests.csproj'
DD='src/Legacy.Maliev.ServiceDefaults/Legacy.Maliev.ServiceDefaults.csproj'
BEFORE='9f86c182f2dd65f05d09a46feec26b80be515894'
AFTER='4050539aed2a39a48082362f1a90b8596f522a3f'
D_BEFORE='2ee01f0ae21206add1f6ee39931362e1346c4a6f'
D_AFTER='98d8fa0199fe06f2c1b46ffeec22bb9a497b782c'
LINE=b'    <PackageReference Include="Microsoft.Bcl.Cryptography" Version="10.0.16" />\n'
ANCHOR=b'    <PackageReference Include="Google.Apis.Auth" Version="1.77.0" />\n'
D_ANCHOR=b'    <PackageReference Include="Microsoft.AspNetCore.Authentication.JwtBearer" Version="10.0.12" />\n'
ROOTFILES={'Directory.Build.props':'c7be7cf87de7272c7e389e40f81751c509e194d6','Legacy.Maliev.AuthService.Application/Legacy.Maliev.AuthService.Application.csproj':'849e69dea6b51334e26c5bcf51d02f2d679e7a98','Legacy.Maliev.AuthService.Domain/Legacy.Maliev.AuthService.Domain.csproj':'cf189747ea3de7ac1eb7e606c53e8faf6165dce9',P:'8d10a9c6181ba5a1119d4eb846f94c56bb41067d',T:'1c9ec453a16e4932c882cfdd220cf27dff7b95fb'}
def need(ok,why):
    if not ok:raise RuntimeError(why)
def blob(x):return hashlib.sha1(b'blob '+str(len(x)).encode()+b'\0'+x).hexdigest()
def git(r,*args):return subprocess.check_output(['git','-C',str(r),*args],text=True).strip()
def overlay(raw,before,after,anchor):
    need(blob(raw)==before and raw.count(anchor)==1 and LINE not in raw,'wrong original package project')
    corrected=raw.replace(anchor,LINE+anchor)
    need(blob(corrected)==after and corrected.replace(LINE,b'')==raw,'incorrect new package project bytes')
    return corrected
def roots(root):
    return root/'Legacy.Maliev.AuthService',root/'Legacy.Maliev.ServiceDefaults',root/'Legacy.Maliev.CompatibilityContracts'
def heads(a,d,c):
    for r,ref in [(a,A),(d,D),(c,C)]:need(git(r,'rev-parse','HEAD')==ref,'wrong exact dependency head')
def pristine(a,d,c):
    for r in (a,d,c):need(not git(r,'status','--porcelain','--untracked-files=all'),'unexpected dirty checkout')
def verify_after(a,d,c):
    heads(a,d,c)
    need(git(a,'diff','HEAD','--name-only')==I and blob((a/I).read_bytes())==AFTER,'unexpected Auth source delta')
    need(git(d,'diff','HEAD','--name-only')==DD and blob((d/DD).read_bytes())==D_AFTER,'unexpected Defaults source delta')
    need(not git(c,'diff','HEAD','--name-only'),'Contracts changed')
    for f,b in ROOTFILES.items():need(blob((a/f).read_bytes())==b,'foreign Auth input '+f)
def prepare(root):
    a,d,c=roots(root)
    heads(a,d,c);pristine(a,d,c)
    for f,b in ROOTFILES.items():need(blob((a/f).read_bytes())==b,'foreign Auth input '+f)
    need(blob((d/'Directory.Build.props').read_bytes())=='b02c403ec61e48967e53191ad422c616acc76e5c','Defaults root build props changed')
    (a/I).write_bytes(overlay((a/I).read_bytes(),BEFORE,AFTER,ANCHOR))
    (d/DD).write_bytes(overlay((d/DD).read_bytes(),D_BEFORE,D_AFTER,D_ANCHOR))
    verify_after(a,d,c)
    return {'auth':A,'defaults':D,'contracts':C,'authBefore':BEFORE,'authAfter':AFTER,'defaultsBefore':D_BEFORE,'defaultsAfter':D_AFTER,'noOtherTrackedChanges':True,'admission':False,'deployment':False}
def audit(root,ev):
    a,d,c=roots(root);verify_after(a,d,c)
    out={}
    for label,path in [('infrastructure',I),('api',P),('tests',T)]:
        f=a/pathlib.Path(path).parent/'obj/project.assets.json'
        m=json.loads(f.read_text());libs={x.lower() for x in m['libraries']}
        need({x for x in libs if x.startswith('microsoft.bcl.cryptography/')}=={'microsoft.bcl.cryptography/10.0.16'},'fixed BCL not restored')
        inv=json.loads((ev/(label+'-inventory.json')).read_text());v=json.loads((ev/(label+'-vulnerabilities.json')).read_text())
        need(len(inv['projects'])==len(v['projects'])==1,'audit project mismatch')
        packages=[x for p in inv['projects'] for fw in p['frameworks'] for x in fw.get('topLevelPackages',[])+fw.get('transitivePackages',[])]
        need(any(x['id'].lower()=='microsoft.bcl.cryptography' and x['resolvedVersion']=='10.0.16' for x in packages),'fixed BCL not in inventory')
        need(all(not x.get('vulnerabilities') for p in v['projects'] for fw in p.get('frameworks',[]) for x in fw.get('topLevelPackages',[])+fw.get('transitivePackages',[])),'reported vulnerability')
        out[label]={'packages':len(packages),'bcl':'10.0.16','assetSHA256':hashlib.sha256(f.read_bytes()).hexdigest(),'reportedVulnerabilities':0}
    return {'scope':'standalone Auth exact source dependency audit and compile only; no tests or database executed','projects':out,'admission':False,'deployment':False}
if __name__=='__main__':
    root=pathlib.Path(sys.argv[2]);print(json.dumps(prepare(root) if sys.argv[1]=='prepare' else audit(root,pathlib.Path(sys.argv[3])),sort_keys=True))
