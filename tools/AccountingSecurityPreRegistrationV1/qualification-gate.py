"""Private pre-registration gate design. Actual pin is deny-only. Synthetic shape checking is not execution authority."""
import datetime as dt,hashlib,json,re
EXPECTED_PIN_SHA='20384c00868a23e647a6558180850b1ae5fb15bb9c8f685de8cb8e72b5628863'
DECISION='AUTHORIZE_EXACT_PREREGISTRATION_NATIVE_QUALIFICATION_ONLY_NO_PUBLISH_NO_DEPLOY'
def need(ok,msg):
 if not ok:raise ValueError(msg)
def parse(raw):
 def pairs(xs):
  d={}
  for k,v in xs:
   need(k not in d,'duplicate JSON key');d[k]=v
  return d
 return json.loads(raw,object_pairs_hook=pairs)
def sha(b):return hashlib.sha256(b).hexdigest()
def hexn(s,n):return type(s) is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',s) is not None
def number(v):return type(v) is int and v>0
def load_draft(raw):
 need(sha(raw)==EXPECTED_PIN_SHA,'externally fixed draft pin digest mismatch')
 p=parse(raw);need(p['status']=='DENIED_DESIGN_ONLY' and p['schema']=='accounting-pre-registration-qualification-v1-draft','not exact inactive design')
 for k in ('remoteSourceAndCandidateReviewPRAuthorization','controllerTemplateHead','controllerTemplateTree','controllerTemplateSHA256','controllerActivatedHead','controllerActivatedTree','candidateReviewPR','controllerExecutionPR','ownerNativeApproval','rootObservedChatConfirmation','independentRootReviewEvidence','actualGitHubRulesReceipt','scannerDispositionReceipt','workflowId','runId'):need(p[k] is None,'future authority absent')
 for k in ('financialExecutionAuthorized','registrationAuthorized','admissionGranted','deploymentAuthorized','publicationAuthorized'):need(p[k] is False,'unexpected grant')
 return p
def binding(p,template,candidate_pr):
 return {'repository':p['repository'],'candidateReviewPR':candidate_pr,'candidateHead':p['candidateHead'],'candidateTree':p['candidateTree'],'candidateBaseRef':p['reviewBaseBranch'],'candidateBaseCommit':p['reviewBaseCommit'],'controllerTemplateHead':template['head'],'controllerTemplateTree':template['tree'],'controllerTemplateManifestSHA256':template['manifestSHA256'],'securityGraphSHA256':p['legacyGraphSHA256'],'sourceGraphProposalSHA256':p['sourceGraphProposalSHA256'],'triggerAuditSHA256':p['triggerAuditSHA256']}
def owner_comment_body(p,template,candidate_pr,packet_sha,review_sha):
 need(number(candidate_pr) and hexn(packet_sha,64) and hexn(review_sha,64),'invalid immutable private review identifiers')
 return {'schema':1,'phase':'PRE_REGISTRATION_VALIDATION_ONLY','binding':binding(p,template,candidate_pr),'privateEvidencePacketSHA256':packet_sha,'independentRootReviewDigest':review_sha,'decision':DECISION,'nativeScope':{'ordinary1661':True,'originalFocusedContracts':True,'legacyProspective17':True,'defaultsIamCache9':True,'hostedDisposableSyntheticDatabaseOnly':True,'realProductionAccess':False,'merge':False,'deployment':False,'registration':False}}
def timestamp(value):
 return dt.datetime.fromisoformat(value.replace('Z','+00:00'))
def verify_hypothetical_record_shapes(p,env,api,now):
 """Synthetic review of future record shapes only. Caller/API-shaped records do not establish real root observation or authorize execution."""
 need(set(env)=={'candidateReviewPR','controllerExecutionPR','template','activated','ownerCommentId','ownerBodySHA256','privatePacketSHA256','independentReviewDigest','rootObservedChatConfirmationDigest','rootReviewedActivatedTreeDigest','rulesReceiptSHA256','scannerReceiptSHA256','decision','scope'},'unknown activation record fields')
 for k in ('candidateReviewPR','controllerExecutionPR','ownerCommentId'):need(number(env[k]),'positive exact IDs required')
 need(env['candidateReviewPR']!=env['controllerExecutionPR'],'candidate and controller PRs must differ')
 need(env['decision']==DECISION and env['scope']=='PREREGISTRATION_NATIVE_VALIDATION_ONLY','wrong authorization scope')
 for k in ('ownerBodySHA256','privatePacketSHA256','independentReviewDigest','rootObservedChatConfirmationDigest','rootReviewedActivatedTreeDigest','rulesReceiptSHA256','scannerReceiptSHA256'):need(hexn(env[k],64),'missing exact digest '+k)
 t=env['template'];a=env['activated']
 need(set(t)=={'head','tree','manifestSHA256'} and hexn(t['head'],40) and hexn(t['tree'],40) and hexn(t['manifestSHA256'],64),'invalid exact template identity')
 need(set(a)=={'head','tree','parents','delta'} and hexn(a['head'],40) and hexn(a['tree'],40) and a['parents']==[t['head']] and a['head']!=t['head'],'wrong exact activation child identity')
 need(a['delta']==[{'path':p['activationPath'],'status':'A','mode':'100644'}],'activation child must only add exact envelope')
 need(api['mainRef']==p['originalMain'] and api['peerGraphSHA256']==p['legacyGraphSHA256'] and api['triggerAuditSHA256']==p['triggerAuditSHA256'],'main/graph/trigger drift')
 for which,number_,base,base_commit,headbranch,head,tree in [
  ('candidatePR',env['candidateReviewPR'],p['reviewBaseBranch'],p['reviewBaseCommit'],p['reviewHeadBranch'],p['candidateHead'],p['candidateTree']),
  ('controllerPR',env['controllerExecutionPR'],p['controllerBaseBranch'],p['controllerBaseCommit'],p['controllerHeadBranch'],a['head'],a['tree'])]:
  pr=api[which];need(pr=={'number':number_,'repository':p['repository'],'baseRepository':p['repository'],'headRepository':p['repository'],'baseRef':base,'baseSHA':base_commit,'headRef':headbranch,'headSHA':head,'headTree':tree,'state':'open','merged':False,'unresolvedReviewRequests':False},'exact non-main PR/source/actor review context mismatch '+which)
 need(api['templateHead']==t['head'] and api['templateTree']==t['tree'] and api['templateManifestSHA256']==t['manifestSHA256'],'actual controller template drift')
 need(api['activatedParents']==a['parents'] and api['activatedTree']==a['tree'] and api['activatedDelta']==a['delta'],'actual controller activation delta drift')
 co=api['ownerComment'];owner=p['ownerObserved'];expected=owner_comment_body(p,t,env['candidateReviewPR'],env['privatePacketSHA256'],env['independentReviewDigest'])
 need(co['id']==env['ownerCommentId'] and co['issue_url']=='https://api.github.com/repos/'+p['repository']+'/issues/'+str(env['candidateReviewPR']),'comment exact PR/ID mismatch')
 need(co['user']=={'id':owner['id'],'login':owner['login'],'type':'User'} and co['author_association'] in ('OWNER','MEMBER'),'comment owner actor mismatch')
 need(co['created_at']==co['updated_at'],'edited owner comment')
 when=timestamp(co['created_at']);need(dt.timedelta(0)<=now-when<=dt.timedelta(hours=1),'stale or future owner comment')
 need(sha(co['body'].encode())==env['ownerBodySHA256'] and parse(co['body'])==expected,'exact owner body/digest mismatch')
 e=api['event'];need(e=={'event':'pull_request','action':'opened','repository':p['repository'],'headRepository':p['repository'],'baseRef':p['controllerBaseBranch'],'headRef':p['controllerHeadBranch'],'headSHA':a['head'],'pullRequestNumber':env['controllerExecutionPR'],'workflowPath':p['workflowPath'],'runAttempt':1},'wrong controller native event')
 need(api['rulesReceiptSHA256']==env['rulesReceiptSHA256'] and api['scannerReceiptSHA256']==env['scannerReceiptSHA256'] and api['exactScannerHeadGreen'] is True and api['originalIncidentResolved'] is True,'rules/scanner proof mismatch')
 # These are only API-shaped values. Independent root must verify the personally posted comment,
 # actual authenticated chat consent, refreshed rules and external exact controller/tree before any real native route.
 return {'shapeVerified':True,'rootExternalChatConsentVerified':False,'actualExecutionAuthorized':False,'registrationAuthorized':False,'admissionGranted':False,'deploymentAuthorized':False}
if __name__=='__main__':
 import pathlib
 p=load_draft((pathlib.Path(__file__).parent/'route-pin.json').read_bytes())
 print(json.dumps({'status':p['status'],'executionAuthorized':False,'registrationAuthorized':False,'admissionGranted':False,'deploymentAuthorized':False},sort_keys=True))
