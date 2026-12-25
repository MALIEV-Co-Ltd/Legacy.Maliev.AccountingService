"""Private proposal: exact GitHub-observed authorization for synthetic native qualification only.
No activation envelope is shipped. Never grants registration/admission/production permission.
Private chat, effective inherited rules and provider incident review are externally authenticated
by the root before the owner personally marks the exact draft PR ready; their digests are bound
by the final owner comment, not independently authenticated by this read-only runner.
"""
import datetime as dt,hashlib,json,os,pathlib,re,subprocess,sys,urllib.request,urllib.error

# Private proposed diagnostics: fixed source-literal enum; no external exception text.
INVARIANT_CODES = {
 'unexpected record fields': 'INV_001',
 'timestamp timezone missing': 'INV_002',
 'stale or future timestamp': 'INV_003',
 'contract bytes drift': 'INV_004',
 'unexpected source authority': 'INV_005',
 'PR state mismatch': 'INV_006',
 'cross-repository PR': 'INV_007',
 'PR exact refs disagree': 'INV_008',
 'PR head tree disagreement': 'INV_009',
 'unresolved review request': 'INV_010',
 'review inventory incomplete': 'INV_011',
 'unresolved change request': 'INV_012',
 'scanner inventory incomplete': 'INV_013',
 'exact unique provider latest check required': 'INV_014',
 'scanner not exact green': 'INV_015',
 'scanner timestamp future': 'INV_016',
 'scan head tree drift': 'INV_017',
 'comment inventory incomplete': 'INV_018',
 'missing or ambiguous exact owner comment': 'INV_019',
 'invalid activation record': 'INV_020',
 'PR alias': 'INV_021',
 'invalid template identity': 'INV_022',
 'not exact ready event': 'INV_023',
 'event repository drift': 'INV_024',
 'not owner readiness actor': 'INV_025',
 'event refs drift': 'INV_026',
 'runtime context drift': 'INV_027',
 'checkout not exact event head': 'INV_028',
 'activation not sole child': 'INV_029',
 'activation delta differs': 'INV_030',
 'template not direct inert successor': 'INV_031',
 'template delta differs': 'INV_032',
 'template complete manifest drift': 'INV_033',
 'historical guard drift': 'INV_034',
 'main drift': 'INV_035',
 'run ID missing': 'INV_036',
 'run identity mismatch': 'INV_037',
 'workflow actor drift': 'INV_038',
 'actual workflow/run head or path mismatch': 'INV_039',
 'workflow identity not exact active': 'INV_040',
 'run PR association not exact': 'INV_041',
 'synthetic merge ref not exact reviewed source tree': 'INV_042',
 'workflow ref not exact PR merge': 'INV_043',
 'first owner comment binding differs': 'INV_044',
 'first owner exact approval differs': 'INV_045',
 'final owner exact scope differs': 'INV_046',
 'external review receipt digest binding absent': 'INV_047',
 'scanner check identity drift': 'INV_048',
 'owner/readiness ordering differs': 'INV_049',
 'candidate scan must precede first approval': 'INV_050',
 'template scan must precede first approval': 'INV_051',
 'activated scan must precede final approval': 'INV_052',
 'NO_ACTIVATION_ENVELOPE': 'INV_053',
 'actual conditions denied': 'INV_054',
 'unexpected template deletion': 'INV_055',
 'missing ephemeral read-only token': 'INV_056',
 'unexpected API path': 'INV_057',
 'scanner predates required authorization': 'INV_058',
 'owner actor drift': 'INV_059',
 'edited or invalid owner comment': 'INV_060',
 'first review digest missing': 'INV_061',
 'duplicate JSON key': 'INV_062',
 'API request failed': 'INV_063',
 'incomplete paginated API evidence': 'INV_064',
 'API response too large': 'INV_065',
 'API redirect refused': 'INV_066',
 'pinned owner admin identity drift': 'INV_067',
 'unexpected owner readiness policy': 'INV_101',
 'readiness timeline incomplete': 'INV_102',
 'readiness event absent or replayed': 'INV_103',
 'owner readiness ordering differs': 'INV_104',
 'native attempt replay or ambiguous': 'INV_105',
 'unexpected protected ref': 'INV_106',
 'protected ref missing or drifted': 'INV_107',
 'machine preparation scope differs': 'INV_108',
 'candidate scan must precede machine preparation': 'INV_109',
 'template scan must precede machine preparation': 'INV_110',
 'activated scan must precede fresh owner readiness': 'INV_111',
 'owner admin authority unavailable or insufficient': 'INV_068',
 'owner admin authority actor drift': 'INV_069',
}
HTTP_ROUTE_PATTERNS = (
 (r'/git/ref/heads/main', 'MAIN_REF'),
 (r'/collaborators/natthapolvanasrivilai/permission', 'OWNER_PERMISSION'),
 (r'/pulls/[0-9]+', 'PR'),
 (r'/pulls/[0-9]+/reviews\?per_page=100', 'PR_REVIEWS'),
 (r'/git/commits/[0-9a-f]{40}', 'GIT_COMMIT'),
 (r'/commits/[0-9a-f]{40}/check-runs\?filter=latest&per_page=100', 'CHECK_RUNS'),
 (r'/issues/[0-9]+/comments\?per_page=100', 'PR_COMMENTS'),
 (r'/actions/runs/[0-9]+', 'ACTIONS_RUN'),
 (r'/actions/workflows/[0-9]+', 'ACTIONS_WORKFLOW'),
 (r'/issues/[0-9]+/timeline\?per_page=100', 'READY_TIMELINE'),
 (r'/actions/runs\?head_sha=[0-9a-f]{40}&per_page=100', 'EXACT_RUN_INVENTORY'),
 (r'/branches/codex/accounting-preregistration-[A-Za-z0-9-]+', 'PROTECTED_REF'),
)
HTTP_ALLOWED_STATUS = frozenset((400,401,403,404,405,408,409,410,422,429,500,502,503,504))
HTTP_ALLOWED_ROUTES = frozenset(label for _,label in HTTP_ROUTE_PATTERNS) | {'OTHER'}
class DiagnosticHTTPFailure(Exception):
 def __init__(self,route,status):
  self.route=route
  self.status=status
def route_category(path):
 if type(path) is str:
  for pattern,label in HTTP_ROUTE_PATTERNS:
   if re.fullmatch(pattern,path):return label
 return 'OTHER'
def diagnostic_code(error):
 # No str(error), repr(error), request/response, credential, header, URL or raw value.
 if type(error) is DiagnosticHTTPFailure:
  route_value=getattr(error,'route',None)
  status_value=getattr(error,'status',None)
  route=route_value if type(route_value) is str and route_value in HTTP_ALLOWED_ROUTES else 'OTHER'
  status=str(status_value) if type(status_value) is int and status_value in HTTP_ALLOWED_STATUS else 'OTHER'
  return 'HTTP_'+route+'_'+status
 if type(error) is ValueError and len(error.args)==1 and type(error.args[0]) is str:
  return INVARIANT_CODES.get(error.args[0],'VALUE_ERROR_OTHER')
 if isinstance(error,json.JSONDecodeError):return 'JSON_INVALID'
 if isinstance(error,subprocess.CalledProcessError):return 'GIT_READ_FAILURE'
 if isinstance(error,urllib.error.HTTPError):return 'HTTP_OTHER'
 if isinstance(error,urllib.error.URLError):return 'NETWORK_READ_FAILURE'
 if isinstance(error,TimeoutError):return 'READ_TIMEOUT'
 if isinstance(error,KeyError):return 'REQUIRED_FIELD_MISSING'
 if isinstance(error,TypeError):return 'INVALID_TYPE'
 if isinstance(error,OSError):return 'IO_FAILURE'
 return 'UNEXPECTED_FAILURE'

HERE=pathlib.Path(__file__).resolve().parent
PIN='e0ae25a6226445aa8a67a72e1f4f1c37405c00fe128c74cf10dbbc87097932c4'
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
CI_DISPOSITION={'candidateHead': '696d633693441b551a1de480bb07cf71c85cf8ae', 'candidateTree': '2013c07b00b9d8965ccc8e4f12d62f05d3b26ad5', 'count': 25, 'hostedArtifact': 17831313597, 'hostedArtifactCreatedAt': '2026-12-25T06:45:45Z', 'hostedArtifactDigest': 'sha256:1495f18a50a18a74850cc690a01be0d81301f5732b9e6b0131cddd59fb2e3954', 'hostedArtifactExpiresAt': '2027-01-01T06:45:44Z', 'hostedArtifactName': 'accounting-hosted-scanner-locators-51741850035-1', 'hostedArtifactSize': 2709, 'hostedAttempt': 1, 'hostedComparisonSHA256': '29ee9a228b793f49d48defc37dc20101904c49bd9b684b9ffc5442bfcba3ee7d', 'hostedProbeHead': 'be349c5cb1dac9cc6a975dfc60fba8a27e1986fa', 'hostedReceiptSHA256': 'd3f7689fe0e559aa2281d3c535bd64af5020f3d611cc44e9dacda99287ace3b7', 'hostedRun': 51741850035, 'hostedRunCreatedAt': '2026-12-25T06:44:57Z', 'hostedRunUpdatedAt': '2026-12-25T06:45:48Z', 'hostedWorkflow': 467721434, 'originalRedRun': 51737493895, 'ownerDecision': 'Sentinel_4a5a27df01c88191b5bfc2fdd78aba76', 'scannerSourcePin': '6eaad039603a4de39fddd1cf5f727391efe9974e', 'strictScannerExit': 1, 'hostedRawReportSHA256': '7213f2d95a133bc3b78e103f36c0d6ea7cbc1ecfd1c33e6343ea792a50f71893', 'hostedCanonicalReportSHA256': '80ac77b515989040cb19ca32635f62fececf061e504c140d9c87516c5bc16d6c', 'approvedLocatorDigestSHA256': 'ad6644c22579b416a5f7c4349475f4b30d5578343145f024cc696a13c44c692b', 'shapeRun': 51789324049, 'shapeWorkflow': 467721434, 'shapeAttempt': 1, 'shapeHead': 'bd5838bc4cf24f4c545de8d35988b96a44775d10', 'shapeRunCreatedAt': '2026-12-25T13:03:23Z', 'shapeRunUpdatedAt': '2026-12-25T13:04:17Z', 'shapeArtifact': 17850041729, 'shapeArtifactName': 'accounting-hosted-scanner-shape-51789324049-1', 'shapeArtifactDigest': 'sha256:34ec257353009b8db8c078150b4e1cf87e9e84d8cbf2c5d36c84e498764fec86', 'shapeArtifactSize': 1341, 'shapeArtifactCreatedAt': '2026-12-25T13:04:13Z', 'shapeArtifactExpiresAt': '2027-01-01T13:04:12Z', 'shapeReceiptSHA256': '5dd2e7f9a27282d1f3081d2353454a3dc7ebdd2b73bf11c35f8d8415b7cf9366', 'causalProofSHA256': 'a37322dc69520a4bfdb44efc33cbb847154787ef13075737f6ca6fff4a481253', 'v5NativeRedRun': 51783821110, 'v5NativeRedHead': '6d15f3214720c658449caf1943be25917738f3ad', 'v5NativeRedReceiptSHA256': 'e1fcd398e7fd12942f963c968d4257c3600f92388f271ce429f777f2fcd81d23'}
EXACT_TEMPLATE_PATHS=['.github/workflows/accounting-security-preregistration-v1.yml', 'tools/AccountingCiDispositionV1/action.yml', 'tools/AccountingCiDispositionV1/disposition.py', 'tools/AccountingCiDispositionV1/hosted-locator-receipt.json', 'tools/AccountingCiDispositionV1/scripts/Invoke-CurrentTreeCredentialScan.ps1', 'tools/AccountingCiDispositionV1/scripts/Invoke-JwtSigningResourceScan.ps1', 'tools/AccountingCiDispositionV1/scripts/JwtSigningResourceScanner.ps1', 'tools/AccountingCiDispositionV1/tools/security/current_tree_secrets.py', 'tools/AccountingSecurityPreRegistrationV1/ready-authorization-contract-v1.json', 'tools/AccountingSecurityPreRegistrationV1/ready-authorization-v1.py']
OWNER_READY_POLICY={'authority': 'PERSONAL_GITHUB_READY_FOR_REVIEW_EVENT_ONLY', 'machineDecision': 'MACHINE_EVIDENCE_PREPARED_NOT_OWNER_AUTHORIZATION', 'preparedMinutes': 240, 'activatedScanMinutes': 60, 'runnerMinutes': 15, 'activationSchema': 2, 'noReplay': True}
PREPARATION_REVIEW_FIELDS=['privateEvidencePacket', 'independentTechnicalReview', 'effectiveRulesBeforeActivation', 'providerHistoricalDispositions', 'exactTemplateTreeReview', 'exactPublicationReview']
def require_ci_disposition_contract(p):
 need(p['ownerReadyPolicy']==OWNER_READY_POLICY and p['rootExternalPrerequisites']==PREPARATION_REVIEW_FIELDS,'unexpected owner readiness policy')
 need(p['ciDisposition']==CI_DISPOSITION,'unexpected source authority')
 need(sorted(p['templateDeltaPaths'])==EXACT_TEMPLATE_PATHS and len(p['templateDeltaPaths'])==10,'template delta differs')
 need(pos(p['candidate']['pr']) and pos(p['candidate']['scannerCheckId']) and pos(p['scannerPR']) and pos(p['priorInert']['scannerCheckId']),'unexpected source authority')
 need(p['candidate']['pr']!=p['scannerPR'],'PR alias')
def require_hosted_disposition_metadata(api,p,now):
 q=CI_DISPOSITION
 run=api.get('/actions/runs/'+str(q['hostedRun']))
 need(run['id']==q['hostedRun'] and repo(run['repository'],p) and run['workflow_id']==q['hostedWorkflow'] and run['run_attempt']==q['hostedAttempt'],'run identity mismatch')
 need(run['head_sha']==q['hostedProbeHead'] and run['head_branch']=='codex/accounting-hosted-scanner-probe-head-v2' and run['path']=='.github/workflows/accounting-hosted-scanner-diagnostic-v1.yml','actual workflow/run head or path mismatch')
 need(run['created_at']==q['hostedRunCreatedAt'] and run['updated_at']==q['hostedRunUpdatedAt'] and utc(run['created_at'])<=utc(run['updated_at'])<=now,'run identity mismatch')
 need(run['event']=='pull_request' and run['status']=='completed' and run['conclusion']=='failure' and run['actor']['id']==p['owner']['id'] and run['triggering_actor']['id']==p['owner']['id'],'run identity mismatch')
 a=api.get('/actions/runs/'+str(q['hostedRun'])+'/artifacts')
 need(a['total_count']==1 and len(a['artifacts'])==1,'unexpected source authority')
 row=a['artifacts'][0]
 need(row['id']==q['hostedArtifact'] and row['name']==q['hostedArtifactName'] and row['expired'] is False,'unexpected source authority')
 need(row['digest']==q['hostedArtifactDigest'] and row['size_in_bytes']==q['hostedArtifactSize'] and row['created_at']==q['hostedArtifactCreatedAt'] and row['expires_at']==q['hostedArtifactExpiresAt'],'unexpected source authority')
 owner_run=row['workflow_run']
 need(owner_run['id']==q['hostedRun'] and owner_run['repository_id']==p['repositoryId'] and owner_run['head_repository_id']==p['repositoryId'] and owner_run['head_sha']==q['hostedProbeHead'] and owner_run['head_branch']=='codex/accounting-hosted-scanner-probe-head-v2','run identity mismatch')
 need(utc(q['hostedRunCreatedAt'])<=utc(row['created_at'])<=utc(q['hostedRunUpdatedAt'])<=now<utc(row['expires_at']),'unexpected source authority')
def require_hosted_shape_metadata(api,p,now):
 q=CI_DISPOSITION
 run=api.get('/actions/runs/'+str(q['shapeRun']))
 need(run['id']==q['shapeRun'] and repo(run['repository'],p) and run['workflow_id']==q['shapeWorkflow'] and run['run_attempt']==q['shapeAttempt'],'run identity mismatch')
 need(run['head_sha']==q['shapeHead'] and run['head_branch']=='codex/accounting-hosted-scanner-shape-head-v1' and run['path']=='.github/workflows/accounting-hosted-scanner-diagnostic-v1.yml','actual workflow/run head or path mismatch')
 need(run['created_at']==q['shapeRunCreatedAt'] and run['updated_at']==q['shapeRunUpdatedAt'] and utc(run['created_at'])<=utc(run['updated_at'])<=now,'run identity mismatch')
 need(run['event']=='pull_request' and run['status']=='completed' and run['conclusion']=='failure' and run['actor']['id']==p['owner']['id'] and run['triggering_actor']['id']==p['owner']['id'],'run identity mismatch')
 a=api.get('/actions/runs/'+str(q['shapeRun'])+'/artifacts')
 need(a['total_count']==1 and len(a['artifacts'])==1,'unexpected source authority')
 row=a['artifacts'][0]
 need(row['id']==q['shapeArtifact'] and row['name']==q['shapeArtifactName'] and row['expired'] is False,'unexpected source authority')
 need(row['digest']==q['shapeArtifactDigest'] and row['size_in_bytes']==q['shapeArtifactSize'] and row['created_at']==q['shapeArtifactCreatedAt'] and row['expires_at']==q['shapeArtifactExpiresAt'],'unexpected source authority')
 owner_run=row['workflow_run']
 need(owner_run['id']==q['shapeRun'] and owner_run['repository_id']==p['repositoryId'] and owner_run['head_repository_id']==p['repositoryId'] and owner_run['head_sha']==q['shapeHead'] and owner_run['head_branch']=='codex/accounting-hosted-scanner-shape-head-v1','run identity mismatch')
 need(utc(q['shapeRunCreatedAt'])<=utc(row['created_at'])<=utc(q['shapeRunUpdatedAt'])<=now<utc(row['expires_at']),'unexpected source authority')
 # Keep the failed V5 native attempt immutable and explicitly separate.
 red=api.get('/actions/runs/'+str(q['v5NativeRedRun']))
 need(red['id']==q['v5NativeRedRun'] and repo(red['repository'],p) and red['head_sha']==q['v5NativeRedHead'] and red['run_attempt']==1 and red['status']=='completed' and red['conclusion']=='failure','run identity mismatch')
def read_pin():
 raw=(HERE/'ready-authorization-contract-v1.json').read_bytes()
 need(sha(raw)==PIN,'contract bytes drift')
 p=strict(raw);need(p['status']=='PRIVATE_PROPOSAL_NO_ACTIVATION' and all(x is None for x in p['future'].values()) and all(x is False for x in p['grants'].values()),'unexpected source authority')
 require_ci_disposition_contract(p)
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
  try:
   with self.opener.open(request,timeout=20) as r:
    need(r.status==200,'API request failed')
    need(not r.headers.get('Link') or 'rel="next"' not in r.headers['Link'],'incomplete paginated API evidence')
    raw=r.read(2_000_001);need(len(raw)<=2_000_000,'API response too large')
    return strict(raw)
  except urllib.error.HTTPError as error:
   raise DiagnosticHTTPFailure(route_category(path),error.code) from None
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
def require_pinned_owner_admin(api,p):
 owner=p['owner']
 need(type(owner)is dict and owner=={'id':18647332,'login':'natthapolvanasrivilai'},'pinned owner admin identity drift')
 authority=api.get('/collaborators/natthapolvanasrivilai/permission')
 need(type(authority)is dict and authority.get('permission')=='admin' and authority.get('role_name')=='admin','owner admin authority unavailable or insufficient')
 user=authority.get('user')
 need(type(user)is dict and user.get('id')==owner['id'] and user.get('login')==owner['login'] and user.get('type')=='User','owner admin authority actor drift')
def owner_identity(v,p):
 need(type(v)is dict and v.get('id')==p['owner']['id'] and v.get('login')==p['owner']['login'] and v.get('type')=='User','not owner readiness actor')
def exact_ready_only(api,p,n,head,run,now):
 # Native event is the sole owner authority. Machine evidence never represents an owner's comment.
 require_pinned_owner_admin(api,p)
 timeline=api.get('/issues/'+str(n)+'/timeline?per_page=100')
 need(type(timeline)is list and len(timeline)<100,'readiness timeline incomplete')
 ready=[v for v in timeline if v.get('event')=='ready_for_review']
 need(len(ready)==1 and not any(v.get('event') in ('convert_to_draft','converted_to_draft') for v in timeline),'readiness event absent or replayed')
 r=ready[0];need(pos(r['id']),'readiness event absent or replayed');owner_identity(r['actor'],p)
 when=utc(r['created_at']);started=utc(run['created_at'])
 need(when<=started<=now,'owner readiness ordering differs')
 fresh(r['created_at'],now,15);fresh(run['created_at'],now,15)
 runs=api.get('/actions/runs?head_sha='+head+'&per_page=100')
 need(runs['total_count']==len(runs['workflow_runs'])==1,'native attempt replay or ambiguous')
 observed=runs['workflow_runs'][0]
 need(observed['id']==run['id'] and observed['run_attempt']==1 and observed['head_sha']==head and observed['workflow_id']==run['workflow_id'] and observed['event']==p['trigger'],'native attempt replay or ambiguous')
 return when,r['id']
def exact_protected_ref(api,p,ref,head):
 # Protected status and immutable ref are native; full classic lock/admin
 # settings are independently checked outside the runner before the personal click.
 need(ref in (p['candidate']['headRef'],p['candidate']['baseRef'],p['scannerBase'],p['nativeBase'],p['controllerHead']),'unexpected protected ref')
 branch=api.get('/branches/'+ref)
 need(branch['name']==ref and branch['commit']['sha']==head and branch['protected'] is True,'protected ref missing or drifted')
def current_activated_scan_id(api,p,head):
 doc=api.get('/commits/'+head+'/check-runs?filter=latest&per_page=100')
 runs=doc['check_runs'];need(doc['total_count']==len(runs) and len(runs)<100,'scanner inventory incomplete')
 matches=[z for z in runs if z.get('app',{}).get('id')==p['provider']['appId'] and z.get('app',{}).get('slug')==p['provider']['slug'] and z.get('name')==p['provider']['checkName']]
 need(len(matches)==1 and pos(matches[0]['id']),'exact unique provider latest check required')
 return matches[0]['id']
def bind(p,t,n):
 return {'repository':p['repository'],'repositoryId':p['repositoryId'],'candidatePR':p['candidate']['pr'],'candidateHead':p['candidate']['head'],'candidateTree':p['candidate']['tree'],'scannerPR':p['scannerPR'],'nativePR':n,'templateHead':t['head'],'templateTree':t['tree'],'templateManifestSHA256':t['manifestSHA256'],'legacyGraphSHA256':p['legacyGraphSHA256'],'ciDisposition':p['ciDisposition']}
def verify(p,env,event,api,git,context,now):
 """Actual API readback checks. Pure fixtures mock adapter and never call live main."""
 require_ci_disposition_contract(p)
 require_hosted_disposition_metadata(api,p,now)
 require_hosted_shape_metadata(api,p,now)
 keys(env,'schema nativePR template preparation')
 need(env['schema']==2 and pos(env['nativePR']),'invalid activation record')
 n=env['nativePR'];need(n not in (p['scannerPR'],p['candidate']['pr']),'PR alias')
 t=env['template'];keys(t,'head tree manifestSHA256')
 need(hx(t['head']) and hx(t['tree']) and hx(t['manifestSHA256'],64),'invalid template identity')
 ep=event['pull_request'];head=ep['head']['sha']
 need(event['action']==p['action'] and event['number']==n and ep['number']==n and ep['draft'] is False,'not exact ready event')
 need(repo(event['repository'],p) and repo(ep['head']['repo'],p) and repo(ep['base']['repo'],p),'event repository drift')
 owner_identity(event['sender'],p)
 need(ep['base']['ref']==p['nativeBase'] and ep['base']['sha']==p['candidate']['head'] and ep['head']['ref']==p['controllerHead'],'event refs drift')
 need(context['eventName']==p['trigger'] and context['attempt']=='1' and context['repositoryId']==str(p['repositoryId']) and context['repository']==p['repository'] and context['deployEnabled']=='false' and context['actorId']==str(p['owner']['id']),'runtime context drift')
 need(hx(head) and git.text('rev-parse','HEAD')==head,'checkout not exact event head')
 tree=git.tree(head);need(git.parents(head)==[t['head']] and tree!=t['tree'],'activation not sole child')
 need(git.delta(t['head'],head)==[{'status':'A','path':p['activationPath'],'mode':'100644'}],'activation delta differs')
 need(git.parents(t['head'])==[p['priorInert']['head']] and git.tree(t['head'])==t['tree'],'template not direct inert successor')
 delta=git.delta(p['priorInert']['head'],t['head']);need({x['path'] for x in delta}==set(p['templateDeltaPaths']) and len(delta)==10 and all(x['mode']=='100644' for x in delta),'template delta differs')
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
 owner_identity(run['actor'],p);owner_identity(run['triggering_actor'],p)
 need(run['head_branch']==p['controllerHead'] and run['head_sha']==head and run['path']==p['workflowPath'],'actual workflow/run head or path mismatch')
 wf=api.get('/actions/workflows/'+str(wid));need(wf['id']==wid and wf['path']==p['workflowPath'] and wf['state']=='active','workflow identity not exact active')
 matches=[x for x in run['pull_requests'] if x['number']==n and x['head']['sha']==head and x['base']['sha']==c['head']]
 need(len(matches)==1,'run PR association not exact')
 merge=api.get('/git/commits/'+context['githubSHA']);need(native['merge_commit_sha']==context['githubSHA'] and merge['tree']['sha']==tree and [x['sha'] for x in merge['parents']]==[c['head'],head],'synthetic merge ref not exact reviewed source tree')
 need(context['workflowRef']==p['repository']+'/'+p['workflowPath']+'@refs/pull/'+str(n)+'/merge','workflow ref not exact PR merge')
 # Immutable self-contained machine preparation; not owner-authored authority.
 prep=env['preparation'];keys(prep,'decision binding nativeScope reviewDigests createdAt candidateScannerCheckId templateScannerCheckId')
 need(prep['decision']==OWNER_READY_POLICY['machineDecision'] and prep['binding']==bind(p,t,n) and prep['nativeScope']==p['scope'],'machine preparation scope differs')
 roots=prep['reviewDigests'];need(type(roots)is dict and set(roots)==set(PREPARATION_REVIEW_FIELDS) and all(hx(x,64) for x in roots.values()),'external review receipt digest binding absent')
 need(len(set(roots.values()))==len(roots) and all(x!='0'*64 for x in roots.values()) and roots['providerHistoricalDispositions']=='b9df5a89d83cfd8caf2ad30a513a2f767b5edf5b4565d0e1a4fc0d9efb0320f2','external review receipt digest binding absent')
 # Root independently verifies actual activation child and effective lock after this immutable
 # record is committed; the owner clicks exact locked PR only after that readback.
 # Runner does not assert external review authority or authenticate the human's device.
 for ref,sha in ((c['headRef'],c['head']),(c['baseRef'],p['main']),(p['scannerBase'],c['head']),(p['nativeBase'],c['head']),(p['controllerHead'],head)):
  exact_protected_ref(api,p,ref,sha)
 ready,eventid=exact_ready_only(api,p,n,head,run,now)
 made=utc(prep['createdAt'])
 need(made<=ready,'owner readiness ordering differs');fresh(prep['createdAt'],ready,240)
 checks={'candidate':prep['candidateScannerCheckId'],'template':prep['templateScannerCheckId'],'activated':current_activated_scan_id(api,p,head)}
 need(all(pos(x) for x in checks.values()) and len(set(checks.values()))==3 and checks['candidate']==c['scannerCheckId'],'scanner check identity drift')
 need(exact_scan(api,p,c['head'],c['tree'],checks['candidate'],now)<=made,'candidate scan must precede machine preparation')
 need(exact_scan(api,p,t['head'],t['tree'],checks['template'],now)<=made,'template scan must precede machine preparation')
 activated_scan=exact_scan(api,p,head,tree,checks['activated'],now,made)
 need(activated_scan<=ready and ready-activated_scan<=dt.timedelta(minutes=60),'activated scan must precede fresh owner readiness')
 return {'githubObservedNativeValidationConditions':True,'ownerNativeReadyEventObserved':True,'ownerReadyEventId':eventid,'machineReviewReceiptDigestsBoundToExactHead':True,'externalRootEvidenceIndependentlyVerifiedByRunner':False,'scannerCheckIds':checks,'registrationAuthorized':False,'admissionGranted':False,'publicationAuthorized':False,'deploymentAuthorized':False}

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
 except Exception as error:
  # Fixed enumeration only; never print token, API responses or exception text.
  try:code=diagnostic_code(error)
  except Exception:code='UNEXPECTED_FAILURE'
  print('PREREGISTRATION_READY_GATE_DENIED '+code)
  sys.exit(1)
