"""Private review-only CI disposition. Runtime is deliberately hard denied until separately reviewed re-arm."""
import hashlib,json,os,pathlib,re,subprocess,sys
REPO='MALIEV-Co-Ltd/Legacy.Maliev.AccountingService'
RID=1301261058
ACTOR=18647332
LOGIN='natthapolvanasrivilai'
CANDIDATE='696d633693441b551a1de480bb07cf71c85cf8ae'
TREE='2013c07b00b9d8965ccc8e4f12d62f05d3b26ad5'
SOURCE_CONTRACT='tools/AccountingLegacySecuritySuccessorV2/source-contract.json'
SOURCE_BLOB='33152b0b50a2cec0f0e0b6433241429d313fe205'
PIN='6eaad039603a4de39fddd1cf5f727391efe9974e'
MODULE='github.com/zricethezav/gitleaks/v8'
MODULE_VERSION='v8.30.0'
MODULE_SUM='h1:5heLlxRQkHfXgTJgdQsJhi/evX1oj6i+xBanDu2XUM8='
MOD_SUM='h1:M5JQW5L+vZmkAqs9EX29hFQnn7uFz9sOQCPNewaZD9E='
ORIGIN_URL='https://github.com/zricethezav/gitleaks'
ORIGIN_REF='refs/tags/v8.30.0'
SOURCE_BUILD_DISPLAY='version is set by build process'
def need(test):
    if not test: raise ValueError('DIAGNOSTIC_INVARIANT_DENIED')
def strict(raw):
    def unique(pairs):
        out={}
        for k,v in pairs:
            need(k not in out)
            out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=unique)
def sha(data):return hashlib.sha256(data).hexdigest()
def issha(x):return type(x)is str and re.fullmatch('[0-9a-f]{40}',x) is not None
def positive(x):return type(x)is int and x>0
def repo(x):return type(x)is dict and x.get('id')==RID and x.get('full_name')==REPO
def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL,timeout=15)
def gtext(g,repo,*args):return g(repo,*args).decode().strip()
def valid_path(v):
    return type(v)is str and 0<len(v)<=512 and re.fullmatch('[A-Za-z0-9_./+ -]+',v) is not None and not v.startswith('/') and '..' not in v.split('/')
def summarize(raw,source_bytes):
    rows=strict(raw);need(type(rows)is list and len(rows)<=1000)
    source_lines=source_bytes.decode().splitlines()
    out=[];seen=set()
    for x in rows:
        need(type(x)is dict)
        rule=x['RuleID'];path=x['File'];commit=x['Commit'];line=x['StartLine'];end=x['EndLine'];col=x['StartColumn'];endcol=x['EndColumn'];fp=x['Fingerprint']
        need(type(rule)is str and re.fullmatch('[a-zA-Z0-9_-]{1,100}',rule) is not None and valid_path(path))
        need(commit==CANDIDATE and all(positive(v) for v in (line,end,col,endcol)) and line<=end and col<=endcol)
        need(fp==f'{commit}:{path}:{rule}:{line}' and fp not in seen);seen.add(fp)
        secret=x.get('Secret');match=x.get('Match')
        need(type(secret)is str and secret=='REDACTED' and type(match)is str and 'REDACTED' in match)
        row={'rule':rule,'path':path,'startLine':line,'endLine':end,'startColumn':col,'endColumn':endcol,
             'commit':commit,'fingerprint':fp,'secretRedactedSHA256':sha(secret.encode()),'matchRedactedSHA256':sha(match.encode()),
             'knownSourceField':None,'sourceValueSHA256':None}
        if path==SOURCE_CONTRACT and line==end and line<=len(source_lines):
            text=source_lines[line-1]
            vals=re.findall(r'(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])',text)
            field=re.match(r'^\s*"([A-Za-z0-9_]{1,100})"\s*:',text)
            if len(vals)==1 and field:
                row['knownSourceField']=field.group(1);row['sourceValueSHA256']=sha(vals[0].encode())
        out.append(row)
    return sorted(out,key=lambda x:(x['path'],x['startLine'],x['startColumn'],x['rule']))
def write_receipt(path,record):
    path.write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
def module_provenance(raw,build_info,display,checksum_db,gono):
    # Source builds do not carry the release-only linker version string.
    # Authenticated Go module resolution and executable build info are mandatory.
    need(checksum_db=='sum.golang.org' and gono=='')
    info=strict(raw);need(type(info)is dict and not info.get('Error'))
    need(info.get('Path')==MODULE and info.get('Version')==MODULE_VERSION)
    need(info.get('Sum')==MODULE_SUM and info.get('GoModSum')==MOD_SUM)
    origin=info.get('Origin');need(type(origin)is dict and origin.get('VCS')=='git' and origin.get('URL')==ORIGIN_URL
       and origin.get('Hash')==PIN and origin.get('Ref')==ORIGIN_REF)
    rows=[line.strip().split('\t') for line in build_info.splitlines()[1:] if line.strip()]
    paths=[r for r in rows if r[0]=='path'];mods=[r for r in rows if r[0]=='mod']
    need(paths==[['path',MODULE]] and mods==[['mod',MODULE,MODULE_VERSION,MODULE_SUM]])
    need(not any(r[0]=='=>' for r in rows))
    need(display in (SOURCE_BUILD_DISPLAY,'8.30.0','v8.30.0'))
    return {'modulePath':MODULE,'moduleVersion':MODULE_VERSION,'moduleSum':MODULE_SUM,'goModSum':MOD_SUM,
      'originCommit':PIN,'originURL':ORIGIN_URL,'originRef':ORIGIN_REF,'checksumDB':checksum_db,
      'displayVersionCategory':'SOURCE_BUILD_DEFAULT' if display==SOURCE_BUILD_DISPLAY else 'RELEASE_LABEL',
      'buildInfoVerified':True}
def resolve_provenance(scanner,private):
    need(scanner.is_file() and not scanner.is_symlink() and scanner.parent.is_dir())
    def run(*args):
        return subprocess.check_output(list(args),cwd=private,stderr=subprocess.DEVNULL,timeout=40).decode().strip()
    checksum=run('go','env','GOSUMDB');gono=run('go','env','GONOSUMDB')
    raw=run('go','mod','download','-json',MODULE+'@'+PIN)
    info=run('go','version','-m',str(scanner))
    display=run(str(scanner),'version')
    result=module_provenance(raw,info,display,checksum,gono)
    result['executableSHA256']=sha(scanner.read_bytes())
    return result
def scan(candidate,rawpath,logpath,scanner,runner=subprocess.run):
    # Same original strict command; only redacted JSON report destination added.
    with logpath.open('wb') as log:
        return runner([str(scanner),'git','--redact','--exit-code','1','--report-format','json','--report-path',str(rawpath)],
            cwd=candidate,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=False).returncode

# Exact separately authorized disposition, not scanner suppression or admission.
OWNER_DECISION='Sentinel_4a5a27df01c88191b5bfc2fdd78aba76'
HOSTED_RUN=51741850035
HOSTED_WORKFLOW=467721434
HOSTED_ARTIFACT=17831313597
HOSTED_PROBE_HEAD='be349c5cb1dac9cc6a975dfc60fba8a27e1986fa'
HOSTED_RECEIPT_SHA='d3f7689fe0e559aa2281d3c535bd64af5020f3d611cc44e9dacda99287ace3b7'
HOSTED_COMPARISON_SHA='29ee9a228b793f49d48defc37dc20101904c49bd9b684b9ffc5442bfcba3ee7d'
ORIGINAL_RED_RUN=51737493895
EXPECTED_SOURCE_SHA='8801e94599600965ee14f2bff194ae5384a9f1598464df76ee2b5b3480ba8d50'
EXPECTED_HOSTED_RAW_REPORT_SHA='7213f2d95a133bc3b78e103f36c0d6ea7cbc1ecfd1c33e6343ea792a50f71893'
EXPECTED_HOSTED_CANONICAL_REPORT_SHA='80ac77b515989040cb19ca32635f62fececf061e504c140d9c87516c5bc16d6c'
EXPECTED_LOCATOR_DIGEST='ad6644c22579b416a5f7c4349475f4b30d5578343145f024cc696a13c44c692b'
SHAPE_RUN=51789324049
SHAPE_ARTIFACT=17850041729
SHAPE_RECEIPT_SHA='5dd2e7f9a27282d1f3081d2353454a3dc7ebdd2b73bf11c35f8d8415b7cf9366'
# Exact controller-envelope binding only. No activation envelope is shipped; original owner-ready authorization remains mandatory.
RUNTIME_BINDING='controller-envelope-v1'
FLAGS=('admissionGranted','nativeExecutionAuthorized','registrationAuthorized','publicationAuthorized','deploymentAuthorized')
PROVENANCE_FIELDS=('modulePath','moduleVersion','moduleSum','goModSum','originCommit','originURL','originRef','checksumDB','displayVersionCategory','buildInfoVerified','executableSHA256')
def runtime_gate(ctx,event,binding):
    # Future exact head/PR/branch/event and independently bound authorization required.
    # No environment variable can activate this template.
    need(binding is not None)
    need(type(binding)is dict and set(binding)=={'number','head','baseRef','headRef','workflowRef'})
    pr=event['pull_request'];sender=event['sender']
    need(event['action']=='ready_for_review' and event['number']==binding['number'] and pr['number']==binding['number'])
    need(pr['draft'] is False and repo(event['repository']) and repo(pr['head']['repo']) and repo(pr['base']['repo']))
    need(sender['id']==ACTOR and sender['login']==LOGIN and sender['type']=='User')
    need(pr['head']['sha']==binding['head'] and pr['head']['ref']==binding['headRef'])
    need(pr['base']['sha']==CANDIDATE and pr['base']['ref']==binding['baseRef'])
    need(ctx['GITHUB_EVENT_NAME']=='pull_request' and ctx['GITHUB_REPOSITORY_ID']==str(RID) and ctx['GITHUB_REPOSITORY']==REPO)
    need(ctx['GITHUB_ACTOR_ID']==str(ACTOR) and ctx['GITHUB_RUN_ATTEMPT']=='1' and ctx['LEGACY_DEPLOY_ENABLED']=='false')
    need(ctx['GITHUB_WORKFLOW_REF']==binding['workflowRef'] and ctx['NATIVE_AUTHORIZED']=='true')
def binding_from_controller(controller,event,ctx,g=git):
    # This pure source-reconciliation helper cannot grant readiness or enable runtime.
    # The original independently authenticated authorization job remains mandatory.
    prefix='tools/AccountingSecurityPreRegistrationV1/'
    cpath=prefix+'ready-authorization-contract-v1.json'
    vpath=prefix+'ready-authorization-v1.py'
    apath=prefix+'activation-envelope.json'
    head=event['pull_request']['head']['sha']
    need(issha(head) and gtext(g,controller,'rev-parse','HEAD')==head)
    need(gtext(g,controller,'status','--porcelain','--untracked-files=no')=='')
    raw=g(controller,'show',head+':'+cpath)
    verifier=g(controller,'show',head+':'+vpath).decode()
    matches=re.findall(r"^PIN='([0-9a-f]{64})'$",verifier,re.M)
    need(matches==[sha(raw)])
    p=strict(raw);env=strict(g(controller,'show',head+':'+apath))
    need(set(env)=={'schema','nativePR','template','preparation'} and env['schema']==2)
    need(positive(env['nativePR']))
    need(p['candidate']['head']==CANDIDATE and p['candidate']['tree']==TREE and positive(p['candidate']['pr']) and positive(p['scannerPR']) and len({p['candidate']['pr'],p['scannerPR'],env['nativePR']})==3)
    need(p['status']=='PRIVATE_PROPOSAL_NO_ACTIVATION' and p['controllerHead']=='codex/accounting-preregistration-controller-rearm-v7' and p['nativeBase']=='codex/accounting-preregistration-control-base-rearm-v3')
    need(p['workflowPath']=='.github/workflows/accounting-security-preregistration-v1.yml' and p['activationPath']==apath)
    need(p['repository']==REPO and p['repositoryId']==RID and p['owner']=={'id':ACTOR,'login':LOGIN})
    need(p['scope']['production'] is False and all(x is False for x in p['grants'].values()) and all(x is None for x in p['future'].values()))
    disp=p['ciDisposition']
    need(disp['ownerDecision']==OWNER_DECISION and disp['hostedRun']==HOSTED_RUN and disp['hostedWorkflow']==HOSTED_WORKFLOW and disp['hostedArtifact']==HOSTED_ARTIFACT)
    need(disp['hostedReceiptSHA256']==HOSTED_RECEIPT_SHA and disp['hostedComparisonSHA256']==HOSTED_COMPARISON_SHA and disp['scannerSourcePin']==PIN and disp['strictScannerExit']==1 and disp['count']==25)
    need(disp['hostedRawReportSHA256']==EXPECTED_HOSTED_RAW_REPORT_SHA and disp['hostedCanonicalReportSHA256']==EXPECTED_HOSTED_CANONICAL_REPORT_SHA and disp['approvedLocatorDigestSHA256']==EXPECTED_LOCATOR_DIGEST)
    need(disp['shapeRun']==SHAPE_RUN and disp['shapeArtifact']==SHAPE_ARTIFACT and disp['shapeReceiptSHA256']==SHAPE_RECEIPT_SHA)
    t=env['template'];need(set(t)=={'head','tree','manifestSHA256'} and issha(t['head']) and issha(t['tree']))
    prep=env['preparation'];need(type(prep)is dict and set(prep)=={'decision','binding','nativeScope','reviewDigests','createdAt','candidateScannerCheckId','templateScannerCheckId'})
    expected={'repository':p['repository'],'repositoryId':p['repositoryId'],'candidatePR':p['candidate']['pr'],'candidateHead':p['candidate']['head'],'candidateTree':p['candidate']['tree'],'scannerPR':p['scannerPR'],'nativePR':env['nativePR'],'templateHead':t['head'],'templateTree':t['tree'],'templateManifestSHA256':t['manifestSHA256'],'legacyGraphSHA256':p['legacyGraphSHA256'],'ciDisposition':p['ciDisposition']}
    need(p['ownerReadyPolicy']=={'authority': 'PERSONAL_GITHUB_READY_FOR_REVIEW_EVENT_ONLY', 'machineDecision': 'MACHINE_EVIDENCE_PREPARED_NOT_OWNER_AUTHORIZATION', 'preparedMinutes': 240, 'activatedScanMinutes': 60, 'runnerMinutes': 15, 'activationSchema': 2, 'noReplay': True} and prep['decision']==p['ownerReadyPolicy']['machineDecision'] and prep['binding']==expected and prep['nativeScope']==p['scope'])
    need(type(prep['reviewDigests'])is dict and set(prep['reviewDigests'])==set(p['rootExternalPrerequisites']) and all(type(x)is str and re.fullmatch('[0-9a-f]{64}',x) for x in prep['reviewDigests'].values()))
    roots=prep['reviewDigests'];need(len(set(roots.values()))==len(roots) and all(x!='0'*64 for x in roots.values()) and roots['providerHistoricalDispositions']=='b9df5a89d83cfd8caf2ad30a513a2f767b5edf5b4565d0e1a4fc0d9efb0320f2')
    need(prep['candidateScannerCheckId']==p['candidate']['scannerCheckId'] and positive(prep['templateScannerCheckId']))
    need(gtext(g,controller,'show','-s','--format=%P',head)==t['head'] and gtext(g,controller,'rev-parse',t['head']+'^{tree}')==t['tree'])
    need(gtext(g,controller,'rev-parse',head+'^{tree}')!=t['tree'])
    need(gtext(g,controller,'diff','--name-status','--no-renames',t['head'],head)=='A\t'+apath)
    need(gtext(g,controller,'ls-tree',head,'--',apath).startswith('100644 blob '))
    trusted='b271949d79433951996409a1e11bca29e7a12990'
    need(p['priorInert']['head']==trusted and gtext(g,controller,'show','-s','--format=%P',t['head'])==trusted)
    exact=[p['workflowPath'],cpath,vpath]
    actionprefix='tools/AccountingCiDispositionV1/'
    exact.extend(actionprefix+x for x in ('action.yml','disposition.py','hosted-locator-receipt.json','scripts/Invoke-JwtSigningResourceScan.ps1','scripts/JwtSigningResourceScanner.ps1','scripts/Invoke-CurrentTreeCredentialScan.ps1','tools/security/current_tree_secrets.py'))
    need(len(p['templateDeltaPaths'])==10 and set(p['templateDeltaPaths'])==set(exact))
    delta=gtext(g,controller,'diff','--name-status','--no-renames',trusted,t['head']).splitlines()
    rows=[x.split('\t',1) for x in delta]
    need(len(rows)==10 and {x[1] for x in rows}==set(exact) and all(x[0] in ('A','M') for x in rows))
    need(all(gtext(g,controller,'ls-tree',t['head'],'--',x).startswith('100644 blob ') for x in exact))
    complete=gtext(g,controller,'diff','--name-status','--no-renames',CANDIDATE,t['head']).splitlines()
    allrows=[x.split('\t',1) for x in complete]
    need(all(x[0] in ('A','M') for x in allrows))
    manifest=[{'path':x[1],'sha256':sha(g(controller,'show',t['head']+':'+x[1]))} for x in allrows]
    need(sha(json.dumps(sorted(manifest,key=lambda x:x['path']),sort_keys=True,separators=(',',':')).encode())==t['manifestSHA256'])
    # Bind actual executable and embedded receipt bytes to immutable checked-out event head.
    for x in exact:
        if x.startswith(actionprefix):
            f=controller/x
            need(f.is_file() and not f.is_symlink())
            committed=g(controller,'show',head+':'+x)
            observed=f.read_bytes()
            ps1={actionprefix+'scripts/Invoke-JwtSigningResourceScan.ps1',
                 actionprefix+'scripts/JwtSigningResourceScanner.ps1',
                 actionprefix+'scripts/Invoke-CurrentTreeCredentialScan.ps1'}
            if x in ps1:
                # Exact repository-tracked checkout EOL conversion only for these three scripts.
                # Never normalize arbitrary content, whitespace or other paths.
                attrs=gtext(g,controller,'check-attr','text','eol','--',x).splitlines()
                need(attrs==[x+': text: set',x+': eol: crlf'] and b'\r' not in committed)
                need(observed in (committed,committed.replace(b'\n',b'\r\n')))
            else:
                need(observed==committed)
    need(sha((controller/(actionprefix+'hosted-locator-receipt.json')).read_bytes())==HOSTED_RECEIPT_SHA)
    return {'number':env['nativePR'],'head':head,'headRef':p['controllerHead'],'baseRef':p['nativeBase'],'workflowRef':REPO+'/'+p['workflowPath']+'@refs/pull/'+str(env['nativePR'])+'/merge'}
def canonical_report(raw):
    rows=strict(raw);need(type(rows)is list and len(rows)==25 and all(type(x)is dict for x in rows))
    need(len({x['Fingerprint'] for x in rows})==25)
    return json.dumps(sorted(rows,key=lambda x:x['Fingerprint']),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def expected_provenance(p):
    need(type(p)is dict and set(p)==set(PROVENANCE_FIELDS))
    need(p['modulePath']==MODULE and p['moduleVersion']==MODULE_VERSION and p['moduleSum']==MODULE_SUM and p['goModSum']==MOD_SUM)
    need(p['originCommit']==PIN and p['originURL']==ORIGIN_URL and p['originRef']==ORIGIN_REF and p['checksumDB']=='sum.golang.org')
    need(p['displayVersionCategory'] in ('SOURCE_BUILD_DEFAULT','RELEASE_LABEL') and p['buildInfoVerified'] is True)
    need(type(p['executableSHA256'])is str and re.fullmatch('[0-9a-f]{64}',p['executableSHA256']) is not None)
def verify_evidence(hosted,raw,source,rc,provenance):
    need(sha(hosted)==HOSTED_RECEIPT_SHA)
    prior=strict(hosted)
    need(prior['status']=='STRICT_SCAN_RED_LOCATORS_ONLY' and prior['diagnosticStage']=='RETAIN_LOCATORS')
    need(prior['candidate']==CANDIDATE and prior['candidateTree']==TREE and prior['sourceContractBlob']==SOURCE_BLOB)
    need(prior['probeHead']==HOSTED_PROBE_HEAD and prior['sourceContractSHA256']==EXPECTED_SOURCE_SHA)
    need(prior['checkoutCommits']==1 and prior['defaultConfig'] is True and prior['findingCount']==25 and prior['scannerExit']==1)
    need(prior['scannerSourcePin']==PIN and prior['scannerVersion']==MODULE_VERSION and all(prior[k] is False for k in FLAGS))
    expected_provenance(prior['scannerProvenance']);expected_provenance(provenance)
    need(type(rc)is int and rc==1 and sha(source)==EXPECTED_SOURCE_SHA)
    # The authenticated hosted diagnostic and all 23 native red receipts independently bind
    # this exact raw scanner byte digest. A locally reproduced canonical metadata hash is
    # not authority for the hosted representation. Exact raw bytes + all exact locators
    # are stronger than canonical acceptance; neither changes scanner exit or rules.
    need(prior['rawRedactedReportSHA256']==EXPECTED_HOSTED_RAW_REPORT_SHA)
    need(sha(raw)==EXPECTED_HOSTED_RAW_REPORT_SHA)
    canonical=canonical_report(raw)
    need(sha(canonical)==EXPECTED_HOSTED_CANONICAL_REPORT_SHA)
    rows=strict(raw)
    fields={'RuleID','Description','StartLine','EndLine','StartColumn','EndColumn','Match','Secret','File','SymlinkFile','Commit','Link','Entropy','Author','Email','Date','Message','Tags','Fingerprint'}
    need(all(type(row)is dict and set(row)==fields for row in rows))
    for row in rows:
        need(row['Commit']==CANDIDATE and row['File']==SOURCE_CONTRACT)
        need(type(row['StartLine'])is int and row['StartLine']>0 and type(row['EndLine'])is int and row['EndLine']>=row['StartLine'])
        # Exact upstream pinned createScmLink formula: expected GitHub repo, candidate,
        # reviewed JSON path and line only. No arbitrary URL or unconstrained schema.
        link='https://github.com/'+REPO+'/blob/'+CANDIDATE+'/'+SOURCE_CONTRACT+'#L'+str(row['StartLine'])
        if row['EndLine']!=row['StartLine']:link+='-L'+str(row['EndLine'])
        need(type(row['Link'])is str and row['Link']==link)
    actual=summarize(raw,source)
    need(len(actual)==25 and len({row['fingerprint'] for row in actual})==25)
    need(actual==prior['locators'])
    need(sha(json.dumps(actual,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())==EXPECTED_LOCATOR_DIGEST)
    need(all(row['path']==SOURCE_CONTRACT and row['rule']=='sourcegraph-access-token' and row['knownSourceField'] and row['sourceValueSHA256'] for row in actual))
    return actual
def checkout_gate(candidate,ctx,g=git):
    need(gtext(g,candidate,'rev-parse','HEAD')==CANDIDATE and gtext(g,candidate,'rev-parse','HEAD^{tree}')==TREE)
    need(gtext(g,candidate,'rev-parse','--is-shallow-repository')=='true' and gtext(g,candidate,'rev-list','--count','HEAD')=='1')
    need(gtext(g,candidate,'status','--porcelain','--untracked-files=no')=='')
    need(gtext(g,candidate,'rev-parse','HEAD:'+SOURCE_CONTRACT)==SOURCE_BLOB)
    # Original jobs legitimately check out fixed dependency repos beneath workspace.
    # Do not permit a tracked or untracked scanner config/ignore file.
    for name in ('.gitleaks.toml','.gitleaksignore'):
        need(not (candidate/name).exists() and not (candidate/name).is_symlink())
        need(not gtext(g,candidate,'ls-files','--',name))
    need(not any(ctx.get(k) for k in ('GITLEAKS_CONFIG','GITLEAKS_CONFIG_TOML')))
def safe_log(raw):
    # Publish raw redacted log only if every line is a known scanner summary.
    text=re.sub(r'\x1b\[[0-9;]*m','',raw.decode())
    lines=text.splitlines()
    banner={'','    ○','    │╲','    │ ○','    ○ ░','    ░    gitleaks'}
    time=r'(?:[0-9]{1,2}:[0-9]{2}(?:AM|PM)|[0-9]{2}:[0-9]{2}:[0-9]{2})'
    patterns=(time+r' INF 1 commits scanned\.',time+r' INF scanned ~[0-9]+ bytes \([0-9.]+ [A-Za-z]+\) in [0-9.]+(?:ms|s|µs)',time+r' WRN leaks found: 25')
    actual=[x for x in lines if x not in banner]
    need(len(actual)==3 and all(re.fullmatch(p,l) for p,l in zip(patterns,actual)))
def main():
    ctx=os.environ; temp=pathlib.Path(ctx['RUNNER_TEMP']).resolve()
    public=temp/'accounting-ci-disposition-public';private=temp/'accounting-ci-disposition-private'
    public.mkdir(exist_ok=False);private.mkdir(exist_ok=False)
    receipt=public/'disposition-receipt.json'
    record={'status':'DENIED','scannerExit':None,'ciOnlyContinuationGranted':False,**{k:False for k in FLAGS},
      'candidate':CANDIDATE,'candidateTree':TREE,'sourceContractBlob':SOURCE_BLOB,'scannerSourcePin':PIN,
      'ownerDecision':OWNER_DECISION,'hostedRun':HOSTED_RUN,'hostedWorkflow':HOSTED_WORKFLOW,'hostedArtifact':HOSTED_ARTIFACT,
      'hostedReceiptSHA256':HOSTED_RECEIPT_SHA,'hostedComparisonSHA256':HOSTED_COMPARISON_SHA,'originalRedRun':ORIGINAL_RED_RUN}
    write_receipt(receipt,record)
    phase='CONTROLLER_SCOPE'
    try:
        event=strict(pathlib.Path(ctx['GITHUB_EVENT_PATH']).read_bytes())
        binding=binding_from_controller(pathlib.Path(__file__).resolve().parents[2],event,ctx) if RUNTIME_BINDING=='controller-envelope-v1' else None
        runtime_gate(ctx,event,binding)
        candidate=pathlib.Path(ctx['GITHUB_WORKSPACE']).resolve();need(pathlib.Path.cwd().resolve()==candidate);checkout_gate(candidate,ctx)
        scanner=temp/'accounting-ci-disposition-bin'/'gitleaks'
        need(scanner.resolve()==scanner and scanner.stat().st_size>0 and scanner.stat().st_size<=200_000_000)
        phase='SCANNER_PROVENANCE'
        record['scannerProvenance']=resolve_provenance(scanner,private)
        rawpath=private/'strict-redacted.json';logpath=private/'strict-redacted.log'
        need(not rawpath.exists() and not logpath.exists())
        phase='STRICT_SCAN'
        rc=scan(candidate,rawpath,logpath,scanner);record['scannerExit']=rc
        (public/'strict-scanner.exit').write_text(str(rc)+'\n')
        need(rawpath.is_file() and logpath.is_file() and rawpath.stat().st_size<=2_000_000 and logpath.stat().st_size<=2_000_000)
        raw=rawpath.read_bytes();log=logpath.read_bytes()
        record['rawRedactedReportSHA256']=sha(raw);record['rawRedactedLogSHA256']=sha(log)
        write_receipt(receipt,record)
        source=git(candidate,'show','HEAD:'+SOURCE_CONTRACT)
        expected=(pathlib.Path(__file__).resolve().parent/'hosted-locator-receipt.json').read_bytes()
        phase='EXACT_HOSTED_REPORT_AND_LOCATORS'
        locators=verify_evidence(expected,raw,source,rc,record['scannerProvenance'])
        phase='STRICT_REDACTED_LOG_SHAPE'
        safe_log(log)
        phase='RETAIN_EXACT_REDACTED_EVIDENCE'
        (public/'strict-redacted.json').write_bytes(raw);(public/'strict-redacted.log').write_bytes(log)
        record['findingCount']=len(locators);record['locators']=locators
        record['status']='STRICT_SCAN_RED_EXACT_25_CI_ONLY_DISPOSITION';record['ciOnlyContinuationGranted']=True
        write_receipt(receipt,record);print(record['status']);return 0
    except Exception:
        # Never display raw unknown findings or exception payloads.
        record['status']='DENIED';record['ciOnlyContinuationGranted']=False;record['denialPhase']=phase
        write_receipt(receipt,record);print('CI_DISPOSITION_DENIED');return 1
if __name__=='__main__':raise SystemExit(main())
