"""Verify exact successor source only; NEVER grant owner, financial or deployment authority."""
import hashlib,json,pathlib,subprocess,sys,fnmatch,re,os
PIN='696d633693441b551a1de480bb07cf71c85cf8ae'
TREE='2013c07b00b9d8965ccc8e4f12d62f05d3b26ad5'
V3='23684ae704fe65bec744eeaa4ee35cecfaae89ae69c4ef5195bde4f95283dab6'
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(x):return hashlib.sha256(x).hexdigest()
def read(p):
 def pairs(xs):
  d={}
  for k,v in xs:
   need(k not in d,'duplicate JSON field');d[k]=v
  return d
 return json.loads(p,object_pairs_hook=pairs)
def git(p,*args):return subprocess.check_output(['git','-C',str(p),*args])
def gs(p,*args):return git(p,*args).decode().strip()
def entries(p,ref):
 result={}
 for item in git(p,'ls-tree','-r','-z',ref).split(b'\0'):
  if not item:continue
  meta,path=item.decode().split('\t',1)
  mode,kind,blob=meta.split()
  need(kind=='blob' and path not in result,'non-blob or duplicate entry')
  result[path]=(mode,blob)
 return result
def selected(x):
 projects=('Legacy.Maliev.AccountingService.Api','Legacy.Maliev.AccountingService.Application','Legacy.Maliev.AccountingService.Data','Legacy.Maliev.AccountingService.Domain')
 patterns=('directory.build.*','directory.packages.*','global.json','nuget.config','*.slnx')
 return {k:v for k,v in x.items() if any(k.startswith(p+'/') for p in projects) or ('/' not in k and any(fnmatch.fnmatchcase(k.lower(),p) for p in patterns))}
def check_snapshot(p,head,tree,allowed_dirs=()):
 need(gs(p,'rev-parse','HEAD')==head and gs(p,'rev-parse','HEAD^{tree}')==tree,'source commit/tree mismatch')
 need(not gs(p,'diff','--name-only','HEAD'),'working tracked source changed')
 # Enumerate actual filesystem, not merely git clean (which can omit nested repos).
 allowed=set(allowed_dirs)|{'.git'}
 tracked=set(entries(p,'HEAD'))
 seen=set()
 for root,dirs,files in os.walk(p,followlinks=False):
  here=pathlib.Path(root)
  if here==p:
   dirs[:]=[d for d in dirs if d not in allowed]
   files=[f for f in files if f not in allowed]
  for d in dirs:
   q=here/d
   need(not q.is_symlink(),'unexpected directory symlink')
  for f in files:
   q=here/f;rel=q.relative_to(p).as_posix()
   need(rel in tracked,'untracked/ignored file injection: '+rel)
   seen.add(rel)
 need(seen==tracked,'missing tracked file')

def compare_graph(m,candidate,frozen,peers):
 g=m['securitySuccessorGraph'];need(sha(json.dumps(g['actualGraph'],sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())==g['actualGraphSHA256'],'exact graph digest mismatch')
 need(g['actualGraph']['protectedAccountingInputs']==122 and len(selected(candidate))==122 and selected(candidate)==selected(frozen),'protected producer drift')
 refs={x['repository']:x for x in g['actualGraph']['references']}
 need(set(peers)==set(refs),'peer inventory mismatch')
 for name,x in refs.items():
  p=peers[name];need((p['commit'],p['tree'])==(x['commit'],x['tree']),'peer ref/tree drift: '+name)
 for x in g['exactDirectChildPackageOnlyBackports']:
  p=peers[x['repository']];need(p['parents']==[x['oldCommit']],'backport parent mismatch')
  need(p['delta']==[(x['path'],('100644',x['oldBlob']),('100644',x['newBlob']))],'backport changed more than exact package blob')
 return True
def verify(c,r,out):
 raw=(pathlib.Path(__file__).parent/'versioned-security-successor-v3-proposal.json').read_bytes()
 need(sha(raw)==V3,'reviewed V3 bytes differ')
 m=read(raw);g=m['securitySuccessorGraph'];refs=g['actualGraph']['references']
 check_snapshot(c,PIN,TREE,('.joined-public','.preregistration-control','successor-source-results'))
 need(set(p.name for p in r.iterdir())=={x['repository'] for x in refs},'unexpected joined directory')
 for path,x in m['historicalGuard']['controlFiles'].items():
  need(sha((c/path).read_bytes())==x['sha256'],'historical control bytes drift: '+path)
 need((out/'original-guard.exit').read_text().strip()=='1','original historical guard exit not preserved')
 log=(out/'original-guard.log').read_bytes()
 need(log.decode().splitlines()[-1]=='ValueError: '+m['historicalGuard']['currentOriginalGuardExpectedRefusal'],'unexpected historical refusal')
 peers={};byref={x['repository']:x for x in refs}
 for x in refs:
  name=x['repository'];p=r/name;check_snapshot(p,x['commit'],x['tree'])
  peers[name]={'commit':x['commit'],'tree':x['tree']}
 for x in g['exactDirectChildPackageOnlyBackports']:
  p=r/x['repository'];before=entries(p,x['oldCommit']);after=entries(p,x['newCommit'])
  peers[x['repository']].update({'parents':gs(p,'show','-s','--format=%P','HEAD').split(),'delta':[(k,before.get(k),after.get(k)) for k in sorted(before.keys()|after.keys()) if before.get(k)!=after.get(k)]})
 frozen=r/'Legacy.Maliev.AccountingService'
 compare_graph(m,entries(c,'HEAD'),entries(frozen,'HEAD'),peers)
 # There are two exact changed ordinary pin files checked by the historical gate; also retain the other 19 original focused workflow snapshots under the pinned candidate tree.
 for p in ('_build-and-test.yml','atomic-focused-validation.yml'):
  actual=dict(re.findall(r'(?m)^\s+repository: MALIEV-Co-Ltd/(\S+)\s*\n\s+ref: ([^\s]+)\s*$',(c/'.github/workflows'/p).read_text()))
  expected={x:byref[x]['commit'] for x in ('Legacy.Maliev.ServiceDefaults','Legacy.Maliev.CompatibilityContracts')}
  need(actual==expected,'successor ordinary pin mismatch')
 receipt={'status':'EXACT_SUCCESSOR_SOURCE_VERIFIED_ONLY','candidate':PIN,'tree':TREE,'graphSHA256':g['actualGraphSHA256'],'historicalGuardExit':1,'historicalGuardLogSHA256':sha(log),'protectedInputs':122,'actualPeers':refs,'originalCacheVerifierRemainsHistorical':True,'financialExecutionAuthorized':False,'registrationAuthorized':False,'admissionGranted':False,'deploymentAuthorized':False}
 (out/'actual-successor-source.json').write_text(json.dumps(receipt,indent=2)+'\n')
 print('Exact successor source only; historical refusal preserved; no admission')
if __name__=='__main__':
 verify(*(pathlib.Path(x).resolve() for x in sys.argv[1:]))
