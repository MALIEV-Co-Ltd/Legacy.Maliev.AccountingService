"""Source-only review checker. No path or input can provide execution or admission authority."""
import argparse,hashlib,json,pathlib,re,subprocess
def need(ok,msg):
 if not ok:raise ValueError(msg)
def pairs(pairs):
 result={}
 for k,v in pairs:
  need(k not in result,'duplicate JSON key');result[k]=v
 return result
def read(raw):return json.loads(raw,object_pairs_hook=pairs)
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def require_hex(x,n):need(type(x) is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',x) is not None,'invalid immutable object identity')
def verify_contract(raw,expected_sha):
 require_hex(expected_sha,64);need(sha(raw)==expected_sha,'external reviewed contract digest mismatch')
 c=read(raw)
 required={'schema','status','baseCommit','baseTree','actualGraph','actualGraphSHA256','originalControls','changedExistingFiles','addedReviewFiles','sourceGraphOnly','registrationAuthorized','executionAuthorized','admissionGranted','deploymentAuthorized','ownerStageA','ownerStageB'}
 need(set(c)==required and c['schema']=='legacy-security-successor-source-review-v2' and c['status']=='SOURCE_REVIEW_ONLY_NO_AUTHORITY','unexpected contract schema/status')
 for k in ('registrationAuthorized','executionAuthorized','admissionGranted','deploymentAuthorized'):need(c[k] is False,'contract attempts authorization')
 need(c['sourceGraphOnly'] is True and c['ownerStageA'] is None and c['ownerStageB'] is None,'approval not part of this draft')
 for x in (c['baseCommit'],c['baseTree']):require_hex(x,40)
 g=c['actualGraph']
 # SHA-256 of the exact externally reviewed public Git source graph, not a credential.
 need(sha(canonical(g))==c['actualGraphSHA256']=='7e0288cb3ac175893f617c4c97bbd257d3100c62c12725abbbf8d727e4116f8d','actual graph digest mismatch')
 need({x['path'] for x in c['changedExistingFiles']}=={'tooling/prepare-delegation-auth-proof.ps1','Legacy.Maliev.AccountingService.Tests/Legacy.Maliev.AccountingService.Tests.csproj'} and len(c['changedExistingFiles'])==2,'ordinary source delta scope changed')
 for x in c['changedExistingFiles']:require_hex(x['oldBlob'],40);require_hex(x['newBlob'],40)
 need(set(c['addedReviewFiles'])=={'scripts/verify_legacy_security_successor_v2_draft.py','scripts/test_legacy_security_successor_v2_draft.py','tools/AccountingLegacySecuritySuccessorV2/source-contract.json'} and len(c['addedReviewFiles'])==3,'review source path scope changed')
 need(set(c['originalControls'])=={'scripts/verify_atomic_producer_inputs.py','tools/CommerceAtomicProtocol.Tests/public-graph.json','.github/workflows/atomic-protocol-validation.yml','.github/workflows/_build-and-test.yml','.github/workflows/atomic-focused-validation.yml'},'original immutable control scope changed')
 for x in c['originalControls'].values():require_hex(x['blob'],40);require_hex(x['sha256'],64)
 need(g['historicalHarnessCommit']==c['baseCommit'] and g['historicalHarnessTree']==c['baseTree'] and g['protectedAccountingInputs']==122,'original graph identity changed')
 refs=g['references'];need(len(refs)==5 and len({x['repository'] for x in refs})==5,'unexpected peer graph')
 need({x['repository'] for x in refs}=={'Legacy.Maliev.AuthService','Legacy.Maliev.AccountingService','Legacy.Maliev.QuotationService','Legacy.Maliev.ServiceDefaults','Legacy.Maliev.CompatibilityContracts'},'unexpected peer repo')
 for x in refs:require_hex(x['commit'],40);require_hex(x['tree'],40)
 return c
def protected(t):
 import fnmatch
 projects=('Legacy.Maliev.AccountingService.Api','Legacy.Maliev.AccountingService.Application','Legacy.Maliev.AccountingService.Data','Legacy.Maliev.AccountingService.Domain')
 patterns=('directory.build.*','directory.packages.*','global.json','nuget.config','*.slnx')
 return {k:v for k,v in t.items() if any(k.startswith(x+'/') for x in projects) or ('/' not in k and any(fnmatch.fnmatchcase(k.lower(),p) for p in patterns))}
def verify_snapshot(c,base,candidate,peers,externally_reviewed_tree):
 require_hex(externally_reviewed_tree,40)
 need(base['commit']==c['baseCommit'] and base['tree']==c['baseTree'],'original base mismatch')
 need(candidate['parents']==[c['baseCommit']] and candidate['tree']==externally_reviewed_tree,'exact candidate direct child/tree mismatch')
 need(candidate['clean'] is True,'dirty candidate or ignored input injection')
 expected={x['path']:('M',x['oldBlob'],x['newBlob']) for x in c['changedExistingFiles']}
 expected.update({x:('A',None,None) for x in c['addedReviewFiles']})
 before=base['tracked'];after=candidate['tracked']
 diff={k:('M' if k in before and k in after else 'A' if k in after else 'D') for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}
 need(diff=={k:v[0] for k,v in expected.items()},'unexpected candidate source path delta')
 for k,(mode,old,new) in expected.items():
  if mode=='M':need(before[k]==['100644',old] and after[k]==['100644',new],'modified source bytes/mode mismatch')
  else:need(after[k][0]=='100644','new source file mode mismatch')
 need(len(protected(before))==122 and protected(before)==protected(after),'protected financial inputs changed')
 for path,identity in c['originalControls'].items():need(before.get(path)==after.get(path)==['100644',identity['blob']],'original immutable control changed')
 refs={x['repository']:x for x in c['actualGraph']['references']}
 need(set(peers)==set(refs),'peer set changed')
 for name,x in refs.items():
  p=peers[name];need(p['commit']==x['commit'] and p['tree']==x['tree'] and p['clean'] is True,'actual peer checkout mismatch')
 return {'status':'SOURCE_STRUCTURE_VERIFIED_REVIEW_ONLY_NOT_ADMITTED','actualGraphSHA256':c['actualGraphSHA256'],'candidateTree':candidate['tree'],'protectedAccountingInputs':122,'executionAuthorized':False,'admissionGranted':False,'deploymentAuthorized':False,'registrationAuthorized':False}
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
def tracked(root,ref):
 raw=subprocess.check_output(['git','-C',str(root),'ls-tree','-r','-z',ref])
 out={}
 for record in raw.split(b'\0'):
  if not record:continue
  meta,path=record.split(b'\t',1);mode,kind,sha=meta.decode().split()
  need(kind=='blob' and path.decode() not in out,'unexpected tracked object')
  out[path.decode()]=[mode,sha]
 return out
def clean(root):
 # Read-only, no deletion or repository change.
 return not git(root,'status','--porcelain=v1','--untracked-files=all') and not git(root,'clean','-ndx')
def live(contract,expected_contract_sha,candidate_root,peer_root,expected_tree):
 c=verify_contract(contract,expected_contract_sha)
 base={'commit':git(candidate_root,'rev-parse',c['baseCommit']),'tree':git(candidate_root,'rev-parse',c['baseCommit']+'^{tree}'),'tracked':tracked(candidate_root,c['baseCommit'])}
 candidate={'commit':git(candidate_root,'rev-parse','HEAD'),'parents':git(candidate_root,'show','-s','--format=%P','HEAD').split(),'tree':git(candidate_root,'rev-parse','HEAD^{tree}'),'clean':clean(candidate_root),'tracked':tracked(candidate_root,'HEAD')}
 peers={}
 for x in c['actualGraph']['references']:
  root=peer_root/x['repository']
  peers[x['repository']]={'commit':git(root,'rev-parse','HEAD'),'tree':git(root,'rev-parse','HEAD^{tree}'),'clean':clean(root)}
 return verify_snapshot(c,base,candidate,peers,expected_tree)
if __name__=='__main__':
 p=argparse.ArgumentParser(description='Review-only source checks; does not authorize execution.')
 p.add_argument('--contract',required=True,type=pathlib.Path);p.add_argument('--expected-contract-sha256',required=True);p.add_argument('--candidate-root',required=True,type=pathlib.Path);p.add_argument('--peer-root',required=True,type=pathlib.Path);p.add_argument('--externally-reviewed-tree',required=True)
 a=p.parse_args();print(json.dumps(live(a.contract.read_bytes(),a.expected_contract_sha256,a.candidate_root,a.peer_root,a.externally_reviewed_tree),sort_keys=True))
