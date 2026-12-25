"""Pure, non-executable review model. No API, subprocess, workflow, database or authorization output."""
import datetime as dt,hashlib,json,pathlib,re
PIN_SHA='6529ab16b56dbc7e9a0c2cff5fb93b5afccb33be27610d2b9bf3ddbd27200cfb'
REPO_ID=1301261058
def need(v,msg):
 if not v:raise ValueError(msg)
def strict(raw):
 def pairs(xs):
  d={}
  for k,v in xs:
   need(k not in d,'duplicate JSON key');d[k]=v
  return d
 return json.loads(raw,object_pairs_hook=pairs)
def keys(x,k):need(type(x)is dict and set(x)==set(k.split()),'unexpected record fields')
def pos(x):return type(x)is int and x>0
def h(x,n=40):return type(x)is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',x) is not None
def utc(x):return dt.datetime.fromisoformat(x.replace('Z','+00:00'))
def fresh(value,now,minutes):
 age=now-utc(value);need(dt.timedelta(0)<=age<=dt.timedelta(minutes=minutes),'stale or future receipt')
def digest(raw):return hashlib.sha256(raw).hexdigest()
def load_private_contract(raw):
 need(digest(raw)==PIN_SHA,'pin digest differs')
 x=strict(raw)
 need(x['status']=='PRIVATE_INERT_NONEXECUTABLE','not inactive contract')
 need(all(v is None for v in x['future'].values()),'future record present')
 need(all(v is False for v in x['grants'].values()),'activation grant present')
 return x
def commit(x,expected=None):
 keys(x,'head tree')
 need(h(x['head']) and h(x['tree']),'commit/tree invalid')
 if expected is not None:need(x==expected,'immutable commit/tree differs')
def pr(x,p,base,basehead,headref,head):
 keys(x,'id repositoryId repository baseRepositoryId headRepositoryId baseRef baseSHA headRef headSHA headTree state merged unresolvedReviews')
 need(pos(x['id']) and x['repositoryId']==x['baseRepositoryId']==x['headRepositoryId']==REPO_ID and x['repository']==p['repository'],'PR repository mismatch')
 need(x['baseRef']==base and x['baseSHA']==basehead and x['headRef']==headref and x['headSHA']==head['head'] and x['headTree']==head['tree'],'PR ref/head/tree mismatch')
 need(x['state']=='open' and x['merged'] is False and x['unresolvedReviews'] is False,'PR not review-eligible')
def scan(x,head,stage,provider,now):
 keys(x,'stage repositoryId commit tree providerAppId providerSlug checkId attempt status conclusion latest unresolvedFindings completedAt observedAt rawReceiptSHA256')
 need(x['stage']==stage and x['repositoryId']==REPO_ID and x['commit']==head['head'] and x['tree']==head['tree'],'scanner exact source mismatch')
 need(x['providerAppId']==provider['appId'] and x['providerSlug']==provider['slug'],'scanner app mismatch')
 need(pos(x['checkId']) and pos(x['attempt']) and x['status']=='completed' and x['conclusion']=='success' and x['latest'] is True and type(x['unresolvedFindings']) is int and x['unresolvedFindings']==0,'scanner not exact current success')
 need(h(x['rawReceiptSHA256'],64),'missing raw scan receipt digest')
 fresh(x['observedAt'],now,15)
 need(utc(x['completedAt'])<=utc(x['observedAt']),'scanner completion after observation')
def shape(p,x,now):
 keys(x,'mode main sourceGraphSHA256 template activated candidatePR scannerPR nativePR ownerComment external provider candidateScan templateScan activatedScan runtime')
 need(x['mode']=='SYNTHETIC_SHAPE_ONLY','real authority cannot enter review model')
 need(x['main']==p['expectedMain'] and x['sourceGraphSHA256']==p['sourceGraphSHA256'],'main/graph drift')
 c={'head':p['candidateHead'],'tree':p['candidateTree']}
 t=x['template'];commit(t)
 a=x['activated'];keys(a,'head tree parents delta')
 commit({'head':a['head'],'tree':a['tree']})
 need(a['head']!=t['head'] and a['tree']!=t['tree'] and a['parents']==[t['head']],'not direct activation child')
 need(a['delta']==[{'path':p['activationPath'],'mode':'100644','status':'A'}],'activation not exact sole envelope')
 b=p['branches']
 pr(x['candidatePR'],p,b['candidateReviewBase'],p['expectedMain'],b['candidateReviewHead'],c)
 pr(x['scannerPR'],p,b['scannerReviewBase'],p['candidateHead'],b['scannerReviewHead'],{'head':a['head'],'tree':a['tree']})
 pr(x['nativePR'],p,b['nativeExecutionBase'],p['candidateHead'],b['scannerReviewHead'],{'head':a['head'],'tree':a['tree']})
 ids=[x[k]['id'] for k in ('candidatePR','scannerPR','nativePR')]
 need(len(set(ids))==3,'candidate/scan/native PR must be distinct')
 provider=x['provider'];keys(provider,'appId slug independentProviderIdentityReceiptSHA256')
 need(pos(provider['appId']) and provider['slug']=='gitguardian' and h(provider['independentProviderIdentityReceiptSHA256'],64),'provider identity record missing')
 for field,head,stage in [('candidateScan',c,'candidate'),('templateScan',t,'template'),('activatedScan',a,'activated')]:
  scan(x[field],head,stage,provider,now)
 need(len({x[k]['checkId'] for k in ('candidateScan','templateScan','activatedScan')})==3,'scanner check identities reused')
 owner=x['ownerComment'];keys(owner,'id ownerId ownerLogin candidatePR createdAt updatedAt bodySHA256 templateHead templateTree scope')
 need(pos(owner['id']) and owner['ownerId']==p['owner']['id'] and owner['ownerLogin']==p['owner']['login'] and owner['candidatePR']==ids[0],'owner/comment identity mismatch')
 need(owner['createdAt']==owner['updatedAt'] and owner['templateHead']==t['head'] and owner['templateTree']==t['tree'] and owner['scope']=='PREREGISTRATION_NATIVE_VALIDATION_ONLY_NO_PUBLISH_NO_DEPLOY' and h(owner['bodySHA256'],64),'owner scope/edit/template mismatch')
 fresh(owner['createdAt'],now,60)
 need(utc(x['candidateScan']['completedAt'])<=utc(owner['createdAt']) and utc(x['templateScan']['completedAt'])<=utc(owner['createdAt'])<=utc(x['activatedScan']['completedAt']),'candidate/template must be scanned before owner comment; activation scan after comment')
 e=x['external'];keys(e,'privateChatConfirmationSHA256 technicalReviewSHA256 effectiveRulesSHA256 providerHistoricalDispositionSHA256 exactActivatedTreeReviewSHA256 exactPublicationReviewSHA256 actualRootVerified')
 for k in e:
  if k=='actualRootVerified':need(e[k] is False,'synthetic caller may not assert actual root authentication')
  else:need(h(e[k],64),'missing external review record digest shape')
 r=x['runtime'];keys(r,'repositoryId workflowId runId workflowPath event action attempt headSHA headTree nativePR baseRef headRef deployEnabled publishedAt')
 need(r['repositoryId']==REPO_ID and pos(r['workflowId']) and pos(r['runId']) and r['workflowPath']==p['workflow']['path'],'runtime exact workflow identity mismatch')
 need(r['event']==p['workflow']['nativeTrigger'] and r['action']==p['workflow']['nativeAction'] and r['attempt']==1 and r['headSHA']==a['head'] and r['headTree']==a['tree'] and r['nativePR']==ids[2] and r['baseRef']==b['nativeExecutionBase'] and r['headRef']==b['scannerReviewHead'],'runtime event/head mismatch')
 need(r['deployEnabled'] is False,'deployment disable not exact false')
 fresh(r['publishedAt'],now,15)
 need(utc(x['activatedScan']['observedAt'])<=utc(r['publishedAt']),'activation must be scanned before native publication')
 # Caller data is a test shape. Even complete records grant nothing.
 return {'syntheticShapeValid':True,'actualRootVerified':False,'nativeExecutionAuthorized':False,'databaseExecutionAuthorized':False,'publicationAuthorized':False,'registrationAuthorized':False,'admissionGranted':False,'deploymentAuthorized':False}
def inactive():
 p=load_private_contract((pathlib.Path(__file__).parent/'scanner-prequalification-contract.json').read_bytes())
 return {'status':p['status'],'nativeExecutionAuthorized':False,'databaseExecutionAuthorized':False,'publicationAuthorized':False,'registrationAuthorized':False,'admissionGranted':False,'deploymentAuthorized':False}
if __name__=='__main__':
 import sys
 print(json.dumps(inactive(),sort_keys=True))
 sys.exit(1)
