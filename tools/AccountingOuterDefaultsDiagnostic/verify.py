import hashlib,json,pathlib,subprocess,sys
D='7edcd961024868513fd5f373cab3dcb261197f77'
C='78e48ffc4ee000df0510cba5e7c7a3c4c4d539d7'
P='src/Legacy.Maliev.ServiceDefaults/Legacy.Maliev.ServiceDefaults.csproj'
T='tests/Legacy.Maliev.ServiceDefaults.Tests/Legacy.Maliev.ServiceDefaults.Tests.csproj'
B='2ee01f0ae21206add1f6ee39931362e1346c4a6f'
A='98d8fa0199fe06f2c1b46ffeec22bb9a497b782c'
LINE=b'    <PackageReference Include="Microsoft.Bcl.Cryptography" Version="10.0.16" />\n'
ANCHOR=b'    <PackageReference Include="Microsoft.AspNetCore.Authentication.JwtBearer" Version="10.0.12" />\n'
def need(ok,why):
    if not ok: raise RuntimeError(why)
def blob(x):return hashlib.sha1(b'blob '+str(len(x)).encode()+b'\0'+x).hexdigest()
def git(r,*args):return subprocess.check_output(['git','-C',str(r),*args],text=True).strip()
def overlay(raw):
    need(blob(raw)==B and raw.count(ANCHOR)==1 and LINE not in raw,'wrong original blob')
    after=raw.replace(ANCHOR,LINE+ANCHOR)
    need(blob(after)==A and after.replace(LINE,b'')==raw,'wrong modified blob')
    return after
def prepare(root):
    d=root/'Legacy.Maliev.ServiceDefaults';c=root/'Legacy.Maliev.CompatibilityContracts'
    for path,ref in [(d,D),(c,C)]:
        need(git(path,'rev-parse','HEAD')==ref,'unexpected dependency')
        need(not git(path,'status','--porcelain','--untracked-files=all'),'dirty source')
    need(blob((d/'Directory.Build.props').read_bytes())=='b02c403ec61e48967e53191ad422c616acc76e5c','root build props changed')
    need(blob((d/T).read_bytes())=='fbcf89757d18a756dd33cc8a94f09d39996a9b95','tests project changed')
    f=d/P;f.write_bytes(overlay(f.read_bytes()))
    need(git(d,'diff','HEAD','--name-only')==P,'extra tracked source change')
    return {'defaults':D,'contracts':C,'before':B,'after':A,'noOtherChanges':True,'admission':False,'deployment':False}
def audit(root,ev):
    d=root/'Legacy.Maliev.ServiceDefaults';c=root/'Legacy.Maliev.CompatibilityContracts'
    need(git(d,'rev-parse','HEAD')==D and git(c,'rev-parse','HEAD')==C,'wrong heads after build')
    need(git(d,'diff','HEAD','--name-only')==P and blob((d/P).read_bytes())==A and not git(c,'diff','HEAD','--name-only'),'extra changes after build')
    out={}
    for label,path in [('production',P),('tests',T)]:
        f=d/pathlib.Path(path).parent/'obj/project.assets.json'
        asset=json.loads(f.read_text())
        libs={x.lower() for x in asset['libraries']}
        need({x for x in libs if x.startswith('microsoft.bcl.cryptography/')}=={'microsoft.bcl.cryptography/10.0.16'},'wrong restored BCL')
        inv=json.loads((ev/(label+'-inventory.json')).read_text());v=json.loads((ev/(label+'-vulnerabilities.json')).read_text())
        need(len(inv['projects'])==len(v['projects'])==1,'wrong project audit')
        packages=[x for p in inv['projects'] for fw in p['frameworks'] for x in fw.get('topLevelPackages',[])+fw.get('transitivePackages',[])]
        need(any(x['id'].lower()=='microsoft.bcl.cryptography' and x['resolvedVersion']=='10.0.16' for x in packages),'inventory BCL absent')
        need(all(not x.get('vulnerabilities') for p in v['projects'] for fw in p.get('frameworks',[]) for x in fw.get('topLevelPackages',[])+fw.get('transitivePackages',[])),'reported vulnerability')
        out[label]={'packages':len(packages),'bcl':'10.0.16','assetSHA256':hashlib.sha256(f.read_bytes()).hexdigest(),'reportedVulnerabilities':0}
    return {'scope':'standalone source and build only; no tests or database executed','projects':out,'admission':False,'deployment':False}
if __name__=='__main__':
    root=pathlib.Path(sys.argv[2])
    print(json.dumps(prepare(root) if sys.argv[1]=='prepare' else audit(root,pathlib.Path(sys.argv[3])),sort_keys=True))
