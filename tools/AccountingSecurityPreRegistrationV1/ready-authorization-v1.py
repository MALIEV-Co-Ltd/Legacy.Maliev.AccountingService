"""Private proposal: exact GitHub-observed authorization for synthetic native qualification only.
No activation envelope is shipped. Never grants registration/admission/production permission.
Private chat, effective inherited rules and provider incident review are externally authenticated
by the root before the owner personally marks the exact draft PR ready; their digests are bound
by the final owner comment, not independently authenticated by this read-only runner.
"""
import datetime as dt,hashlib,json,os,pathlib,re,subprocess,sys,urllib.request
HERE=pathlib.Path(__file__).resolve().parent
PIN='d5b269eea10f036c232b9b35d5e271d8b8b43c6da4fb2a962995a701ff97636e'
def need(v,msg):
 if not v:raise ValueError(msg)
def strict(raw):
 def pairs(xs):
  d={}
  for k,v in xs:
   need(k not in d,'duplicate JSON key');d[k]=v
  return d
 return json.loads(raw,object_pairs_hook=pairs)
def sha(x):return hashlib.sha256(x).hexdigest()
def keys(x,names):need(type(x)is dict and set(x)==set(names.split()),'unexpected record fields')
def pos(x):return type(x)is int and x>0
def hx(x,n=40):return type(x)is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',x) is not None
def utc(x):
 v=dt.datetime.fromisoformat(x.replace('Z','+00:00'))
 need(v.tzinfo is not None,'timestamp timezone missing')
 return v
def fresh(x,now,mins):need(dt.timedelta(0)<=now-utc(x)<=dt.timedelta(minutes=mins),'stale or future timestamp')
def read_pin():
 raw=(HERE/'ready-authorization-contract-v1.json').read_bytes()
 need(sha(raw)==PIN,'contract bytes drift')
 p=strict(raw);need(p['status']=='PRIVATE_PROPOSAL_NO_ACTIVATION' and all(x is None for x in p['future'].values()) and all(x is False for x in p['grants'].values()),'unexpected source authority')
 return p
class Git:
 def run(self,*args):return subprocess.check_output(['git',*args],stderr=subprocess.DEVNULL)
 def text(self,*args):return self.run(*args).decode().strip()
 def tree(self,ref):return self.text('rev-parse',ref+'^{tree}')
 def parents(self,ref):return self.text('show','-s','--format=%P',ref).split()
 def delta(self,old,new):
  rows=[]
  for x in self.text('diff','--name-status','--no-renames',old,new).splitlines():
   status,path=x.split('\t',1)
   mode=self.text('ls-tree',new,'--',path).split()[0] if status!='D' else None
   rows.append({'status':status,'path':path,'mode':mode})
  return rows
 def manifest(self,old,new):
  rows=[{'path':x['path'],'sha256':sha(self.run('show',new+':'+x['path']))} for x in self.delta(old,new)]
  need(all(x['status']=='A' or x['status']=='M' for x in self.delta(old,new)),'unexpected template deletion')
  return sha(json.dumps(sorted(rows,key=lambda x:x['path']),sort_keys=True,separators=(',',':')).encode())
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise ValueError('API redirect refused')
class GitHub:
 def __init__(self,p,token):
  need(type(token)is str and bool(token),'missing ephemeral read-only token')
  self.root='/repos/'+p['repository'];self.token=token
  self.opener=urllib.request.build_opener(NoRedirect())
 def get(self,path):
  need(path.startswith('/') and '://' not in path and '..' not in path,'unexpected API path')
  request=urllib.request.Request('https://api.github.com'+self.root+path,headers={'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'},method='GET')
  with self.opener.open(request,timeout=20) as r:
   need(r.status==200,'API request failed')
   need(not r.headers.get('Link') or 'rel="next"' not in r.headers['Link'],'incomplete paginated API evidence')
   raw=r.read(2_000_001);need(len(raw)<=2_000_000,'API response too large')
   return strict(raw)
def repo(v,p):return v['id']==p['repositoryId'] and v['full_name']==p['repository']
def check_pr(api,p,n,base,base_sha,headref,head,tree,draft):
 v=api.get('/pulls/'+str(n));need(v['number']==n and v['state']=='open' and v['merged'] is False and v['draft'] is draft,'PR state mismatch')
 need(repo(v['base']['repo'],p) and repo(v['head']['repo'],p),'cross-repository PR')
 need((v['base']['ref'],v['base']['sha'],v['head']['ref'],v['head']['sha'])==(base,base_sha,headref,head),'PR exact refs disagree')
 need(api.get('/git/commits/'+head)['tree']['sha']==tree,'PR head tree disagreement')
 need(not v.get('requested_reviewers') and not v.get('requested_teams'),'unresolved review request')
 reviews=api.get('/pulls/'+str(n)+'/reviews?per_page=100')
 need(type(reviews)is list and len(reviews)<100,'review inventory incomplete')
 latest={}
 for z in reviews:
  if z['state'] in ('CHANGES_REQUESTED','APPROVED','DISMISSED'):latest[z['user']['id']]=z['state']
 need('CHANGES_REQUESTED' not in latest.values(),'unresolved change request')
 return v
def exact_scan(api,p,head,tree,expected_id,now,after=None):
 doc=api.get('/commits/'+head+'/check-runs?filter=latest&per_page=100')
 runs=doc['check_runs'];need(doc['total_count']==len(runs) and len(runs)<100,'scanner inventory incomplete')
 v=[z for z in runs if z.get('app',{}).get('id')==p['provider']['appId'] and z.get('app',{}).get('slug')==p['provider']['slug'] and z.get('name')==p['provider']['checkName']]
 need(len(v)==1,'exact unique provider latest check required')
 a=v[0];need(a['id']==expected_id and a['head_sha']==head and a['status']=='completed' and a['conclusion']=='success','scanner not exact green')
 completed=utc(a['completed_at']);need(completed<=now,'scanner timestamp future')
 if after is not None:need(completed>=after,'scanner predates required authorization')
 need(api.get('/git/commits/'+head)['tree']['sha']==tree,'scan head tree drift')
 return completed
def owner_comments(api,p,n,phase,now):
 vs=api.get('/issues/'+str(n)+'/comments?per_page=100')
 need(type(vs)is list and len(vs)<100,'comment inventory incomplete')
 found=[]
 for v in vs:
  user=v.get('user',{})
  if user.get('id')!=p['owner']['id']:continue
  if phase not in v.get('body',''):continue
  body=strict(v['body'])
  if body.get('phase')!=phase:continue
  need(user.get('login')==p['owner']['login'] and user.get('type')=='User' and v['author_association'] in ('OWNER','MEMBER'),'owner actor drift')
  need(v['created_at']==v['updated_at'] and pos(v['id']),'edited or invalid owner comment')
  fresh(v['created_at'],now,60)
  found.append((v,body))
 need(len(found)==1,'missing or ambiguous exact owner comment')
 return found[0]
def bind(p,t,n):
 return {'repository':p['repository'],'repositoryId':p['repositoryId'],'candidatePR':p['candidate']['pr'],'candidateHead':p['candidate']['head'],'candidateTree':p['candidate']['tree'],'scannerPR':p['scannerPR'],'nativePR':n,'templateHead':t['head'],'templateTree':t['tree'],'templateManifestSHA256':t['manifestSHA256'],'legacyGraphSHA256':p['legacyGraphSHA256']}
def verify(p,env,event,api,git,context,now):
 """Actual API readback checks. Pure fixtures mock adapter and never call live main."""
 keys(env,'schema nativePR template firstCommentId firstBodySHA256')
 need(env['schema']==1 and pos(env['nativePR']) and pos(env['firstCommentId']) and hx(env['firstBodySHA256'],64),'invalid activation record')
 n=env['nativePR'];need(n not in (p['scannerPR'],p['candidate']['pr']),'PR alias')
 t=env['template'];keys(t,'head tree manifestSHA256')
 need(hx(t['head']) and hx(t['tree']) and hx(t['manifestSHA256'],64),'invalid template identity')
 ep=event['pull_request'];head=ep['head']['sha']
 need(event['action']==p['action'] and event['number']==n and ep['number']==n and ep['draft'] is False,'not exact ready event')
 need(repo(event['repository'],p) and repo(ep['head']['repo'],p) and repo(ep['base']['repo'],p),'event repository drift')
 need(event['sender']['id']==p['owner']['id'] and event['sender']['login']==p['owner']['login'],'not owner readiness actor')
 need(ep['base']['ref']==p['nativeBase'] and ep['base']['sha']==p['candidate']['head'] and ep['head']['ref']==p['controllerHead'],'event refs drift')
 need(context['eventName']==p['trigger'] and context['attempt']=='1' and context['repositoryId']==str(p['repositoryId']) and context['repository']==p['repository'] and context['deployEnabled']=='false' and context['actorId']==str(p['owner']['id']),'runtime context drift')
 need(hx(head) and git.text('rev-parse','HEAD')==head,'checkout not exact event head')
 tree=git.tree(head);need(git.parents(head)==[t['head']] and tree!=t['tree'],'activation not sole child')
 need(git.delta(t['head'],head)==[{'status':'A','path':p['activationPath'],'mode':'100644'}],'activation delta differs')
 need(git.parents(t['head'])==[p['priorInert']['head']] and git.tree(t['head'])==t['tree'],'template not direct inert successor')
 delta=git.delta(p['priorInert']['head'],t['head']);need({x['path'] for x in delta}==set(p['templateDeltaPaths']) and len(delta)==3 and all(x['mode']=='100644' for x in delta),'template delta differs')
 need(git.manifest(p['candidate']['head'],t['head'])==t['manifestSHA256'],'template complete manifest drift')
 need(git.text('rev-parse',head+':scripts/verify_atomic_producer_inputs.py')==p['historicalGuardBlob'],'historical guard drift')
 need(api.get('/git/ref/heads/main')['object']['sha']==p['main'],'main drift')
 c=p['candidate'];check_pr(api,p,c['pr'],c['baseRef'],p['main'],c['headRef'],c['head'],c['tree'],True)
 check_pr(api,p,p['scannerPR'],p['scannerBase'],c['head'],p['controllerHead'],head,tree,True)
 native=check_pr(api,p,n,p['nativeBase'],c['head'],p['controllerHead'],head,tree,False)
 # Bind this run and its registered workflow independently; no caller-supplied workflow/run object.
 runid=int(context['runId']);need(runid>0,'run ID missing')
 run=api.get('/actions/runs/'+str(runid))
 wid=run['workflow_id'];need(pos(wid) and run['id']==runid and repo(run['repository'],p) and run['event']==p['trigger'] and run['run_attempt']==1,'run identity mismatch')
 need(run['actor']['id']==p['owner']['id'] and run['triggering_actor']['id']==p['owner']['id'],'workflow actor drift')
 need(run['head_branch']==p['controllerHead'] and run['head_sha']==head and run['path']==p['workflowPath'],'actual workflow/run head or path mismatch')
 wf=api.get('/actions/workflows/'+str(wid));need(wf['id']==wid and wf['path']==p['workflowPath'] and wf['state']=='active','workflow identity not exact active')
 matches=[x for x in run['pull_requests'] if x['number']==n and x['head']['sha']==head and x['base']['sha']==c['head']]
 need(len(matches)==1,'run PR association not exact')
 merge=api.get('/git/commits/'+context['githubSHA']);need(native['merge_commit_sha']==context['githubSHA'] and merge['tree']['sha']==tree and [x['sha'] for x in merge['parents']]==[c['head'],head],'synthetic merge ref not exact reviewed source tree')
 need(context['workflowRef']==p['repository']+'/'+p['workflowPath']+'@refs/pull/'+str(n)+'/merge','workflow ref not exact PR merge')
 first,firstbody=owner_comments(api,p,c['pr'],'PREREGISTRATION_ACTIVATION_SOURCE_ONLY',now)
 keys(firstbody,'schema phase binding privateEvidencePacketSHA256 independentTechnicalReviewSHA256 decision nativeScope')
 need(first['id']==env['firstCommentId'] and sha(first['body'].encode())==env['firstBodySHA256'],'first owner comment binding differs')
 b=bind(p,t,n)
 need(firstbody['schema']==1 and firstbody['binding']==b and firstbody['decision']==p['ownerFirstDecision'] and firstbody['nativeScope']==p['scope'],'first owner exact approval differs')
 for k in ('privateEvidencePacketSHA256','independentTechnicalReviewSHA256'):need(hx(firstbody[k],64),'first review digest missing')
 final,body=owner_comments(api,p,n,'PREREGISTRATION_READY_FOR_REVIEW_NATIVE_ONLY',now)
 keys(body,'schema phase binding firstCommentId firstBodySHA256 activatedHead activatedTree scannerCheckIds rootReviewDigests decision nativeScope')
 need(body['schema']==1 and body['binding']==b and body['firstCommentId']==first['id'] and body['firstBodySHA256']==env['firstBodySHA256'] and body['activatedHead']==head and body['activatedTree']==tree and body['decision']==p['ownerFinalDecision'] and body['nativeScope']==p['scope'],'final owner exact scope differs')
 roots=body['rootReviewDigests'];need(type(roots)is dict and set(roots)==set(p['rootExternalPrerequisites']) and all(hx(x,64) for x in roots.values()),'external review receipt digest binding absent')
 # External root actually verifies each receipt outside this limited token boundary; never claim otherwise.
 checks=body['scannerCheckIds'];keys(checks,'candidate template activated')
 need(all(pos(x) for x in checks.values()) and len(set(checks.values()))==3 and checks['candidate']==c['scannerCheckId'],'scanner check identity drift')
 ready=utc(run['created_at']);when=utc(first['created_at']);end=utc(final['created_at'])
 need(when<=end<=ready<=now,'owner/readiness ordering differs')
 fresh(run['created_at'],now,15)
 need(exact_scan(api,p,c['head'],c['tree'],checks['candidate'],now)<=when,'candidate scan must precede first approval')
 need(exact_scan(api,p,t['head'],t['tree'],checks['template'],now)<=when,'template scan must precede first approval')
 need(exact_scan(api,p,head,tree,checks['activated'],now,when)<=end,'activated scan must precede final approval')
 return {'githubObservedNativeValidationConditions':True,'externalRootReceiptDigestsBoundByOwner':True,'externalRootEvidenceIndependentlyVerifiedByRunner':False,'registrationAuthorized':False,'admissionGranted':False,'publicationAuthorized':False,'deploymentAuthorized':False}
def main():
 p=read_pin();activation=HERE/'activation-envelope.json'
 need(activation.is_file(),'NO_ACTIVATION_ENVELOPE')
 env=strict(activation.read_bytes());event=strict(pathlib.Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())
 ctx={'eventName':os.environ['GITHUB_EVENT_NAME'],'attempt':os.environ['GITHUB_RUN_ATTEMPT'],'repositoryId':os.environ['GITHUB_REPOSITORY_ID'],'repository':os.environ['GITHUB_REPOSITORY'],'deployEnabled':os.environ.get('LEGACY_DEPLOY_ENABLED'),'actorId':os.environ['GITHUB_ACTOR_ID'],'runId':os.environ['GITHUB_RUN_ID'],'githubSHA':os.environ['GITHUB_SHA'],'workflowRef':os.environ['GITHUB_WORKFLOW_REF']}
 verdict=verify(p,env,event,GitHub(p,os.environ['GH_TOKEN']),Git(),ctx,dt.datetime.now(dt.timezone.utc))
 need(verdict['githubObservedNativeValidationConditions'] is True,'actual conditions denied')
 # Sole output for the reviewed native synthetic workflow; no admission/production grant.
 print(json.dumps(verdict,sort_keys=True))
 with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:f.write('authorized=true\n')
if __name__=='__main__':
 try:main()
 except Exception:
  # Never print token, API responses or any private content.
  print('PREREGISTRATION_READY_GATE_DENIED')
  sys.exit(1)
