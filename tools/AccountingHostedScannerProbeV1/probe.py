"""Diagnostic only: strict red scanner exit preserved; no admission, tests or DB."""
import hashlib,json,os,pathlib,re,subprocess,sys
REPO='MALIEV-Co-Ltd/Legacy.Maliev.AccountingService'
RID=1301261058
ACTOR=18647332
LOGIN='natthapolvanasrivilai'
HEAD='codex/accounting-hosted-scanner-shape-head-v1'
BASE='codex/accounting-hosted-scanner-shape-base-v1'
CANDIDATE='696d633693441b551a1de480bb07cf71c85cf8ae'
TREE='2013c07b00b9d8965ccc8e4f12d62f05d3b26ad5'
WORKFLOW='.github/workflows/accounting-hosted-scanner-diagnostic-v1.yml'
SCRIPT='tools/AccountingHostedScannerProbeV1/probe.py'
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
def event_gate(event,ctx):
    try:
        pr=event['pull_request'];n=event['number'];sender=event['sender']
        return (event['action']=='opened' and positive(n) and pr['number']==n and pr['draft'] is True
          and repo(event['repository']) and repo(pr['head']['repo']) and repo(pr['base']['repo'])
          and sender['id']==ACTOR and sender['login']==LOGIN and sender['type']=='User'
          and pr['head']['ref']==HEAD and pr['base']['ref']==BASE
          and pr['base']['sha']==CANDIDATE and issha(pr['head']['sha'])
          and ctx['GITHUB_EVENT_NAME']=='pull_request' and ctx['GITHUB_REPOSITORY_ID']==str(RID)
          and ctx['GITHUB_REPOSITORY']==REPO and ctx['GITHUB_ACTOR_ID']==str(ACTOR)
          and ctx['GITHUB_RUN_ATTEMPT']=='1' and ctx['LEGACY_DEPLOY_ENABLED']=='false'
          and re.fullmatch('[1-9][0-9]{0,14}',ctx['GITHUB_RUN_ID']) is not None
          and ctx['GITHUB_WORKFLOW_REF']==REPO+'/'+WORKFLOW+'@refs/pull/'+str(n)+'/merge')
    except Exception:return False
def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL,timeout=15)
def gtext(g,repo,*args):return g(repo,*args).decode().strip()
def source_gate(event,ctx,probe,candidate,g=git):
    need(event_gate(event,ctx));head=event['pull_request']['head']['sha']
    need(gtext(g,probe,'rev-parse','HEAD')==head)
    need(gtext(g,probe,'show','-s','--format=%P','HEAD')==CANDIDATE)
    delta=gtext(g,probe,'diff','--name-status','--no-renames',CANDIDATE,'HEAD').splitlines()
    need(set(delta)=={'A\t'+WORKFLOW,'A\t'+SCRIPT} and len(delta)==2)
    need(all(gtext(g,probe,'ls-tree','HEAD','--',x).startswith('100644 blob ') for x in (WORKFLOW,SCRIPT)))
    need(gtext(g,probe,'status','--porcelain','--untracked-files=all')=='')
    need(gtext(g,candidate,'rev-parse','HEAD')==CANDIDATE and gtext(g,candidate,'rev-parse','HEAD^{tree}')==TREE)
    need(gtext(g,candidate,'rev-parse','--is-shallow-repository')=='true' and gtext(g,candidate,'rev-list','--count','HEAD')=='1')
    need(gtext(g,candidate,'status','--porcelain','--untracked-files=all')=='')
    need(gtext(g,candidate,'rev-parse','HEAD:'+SOURCE_CONTRACT)==SOURCE_BLOB)
    need(not gtext(g,candidate,'ls-files','--','.gitleaks.toml','.gitleaksignore'))
    need(not any(ctx.get(k) for k in ('GITLEAKS_CONFIG','GITLEAKS_CONFIG_TOML')))
    return {'probeHead':head,'candidate':CANDIDATE,'candidateTree':TREE,'sourceContractBlob':SOURCE_BLOB,'checkoutCommits':1,'defaultConfig':True}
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

# Independently verified actual hosted evidence, not an acceptance gate.
PRIOR_HOSTED_RAW_SHA='7213f2d95a133bc3b78e103f36c0d6ea7cbc1ecfd1c33e6343ea792a50f71893'
PRIOR_LOCAL_CANONICAL_SHA='a15baea04b9a7d8173d8332242d00440e7cf165993046ffba98397a5fcbc4c2a'
PRIOR_LOCATOR_DIGEST='ad6644c22579b416a5f7c4349475f4b30d5578343145f024cc696a13c44c692b'
PRIOR_FIELD_DIGESTS={'Description': 'c8af60008ef42825e2f04fb734d5b1002e1ed83df6a92a56cb44e93bf515ec55', 'SymlinkFile': 'ab91946fee192f5de66d941111e6430c9a043c24ff6d4eaea77618ef59ee1150', 'Entropy': 'f9cccb015b4f4725493cbacbc70e6cfb1f4c3a3f5bce36f2ae8293f2189e3b1e', 'Author': '7be1ef4b78e4ea5984907fec8df889e62b5985460a05bc80edb9bae5c895f920', 'Email': '2807b531ef42d2998310a5a9716b2dd5b4e267077d5df74d72373bab683d76ff', 'Date': 'acad273ff8d85579b08de895af8448fb3a956f8340afa9bb1e54ccd2dc771d91', 'Message': '8524680dc4170444f46e37b52cc26a4b9963e1fa68417aaa9a00e24480f53e36', 'Tags': '63b3067edc45557301e80474209597e219fc1466b5584fc0b500ac406c5b9210'}
def canonical_bytes(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def safe_log(raw):
    # Publish raw redacted log only if every line is a known scanner summary.
    text=re.sub(r'\x1b\[[0-9;]*m','',raw.decode())
    lines=text.splitlines()
    banner={'','    ○','    │╲','    │ ○','    ○ ░','    ░    gitleaks'}
    time=r'(?:[0-9]{1,2}:[0-9]{2}(?:AM|PM)|[0-9]{2}:[0-9]{2}:[0-9]{2})'
    patterns=(time+r' INF 1 commits scanned\.',time+r' INF scanned ~[0-9]+ bytes \([0-9.]+ [A-Za-z]+\) in [0-9.]+(?:ms|s|µs)',time+r' WRN leaks found: 25')
    actual=[x for x in lines if x not in banner]
    need(len(actual)==3 and all(re.fullmatch(p,l) for p,l in zip(patterns,actual)))

def shape_receipt(raw,log,source,rc):
    # Fixed enum results only; no raw report, raw log or arbitrary findings exported.
    result={'strictExitOne':type(rc)is int and rc==1,'hostedRawExactMatch':sha(raw)==PRIOR_HOSTED_RAW_SHA,
      'localCanonicalMatch':False,'exactLocatorDigestMatch':False,'reportSchemaMatch':False,
      'canonicalReportSHA256':None,'metadataFieldMatches':{},'originalSafeLogMatch':False}
    try:
        rows=strict(raw);need(type(rows)is list and len(rows)==25 and len({x['Fingerprint'] for x in rows})==25)
        rows=sorted(rows,key=lambda x:x['Fingerprint'])
        canon=sha(canonical_bytes(rows));result['canonicalReportSHA256']=canon
        result['localCanonicalMatch']=canon==PRIOR_LOCAL_CANONICAL_SHA
        locators=summarize(raw,source);need(len(locators)==25)
        result['exactLocatorDigestMatch']=sha(canonical_bytes(locators))==PRIOR_LOCATOR_DIGEST
        expected_keys={'RuleID','Description','StartLine','EndLine','StartColumn','EndColumn','Match','Secret','File','SymlinkFile','Commit','Entropy','Author','Email','Date','Message','Tags','Fingerprint'}
        result['reportSchemaMatch']=all(set(x)==expected_keys for x in rows)
        result['metadataFieldMatches']={k:sha(canonical_bytes([x[k] for x in rows]))==v for k,v in PRIOR_FIELD_DIGESTS.items()}
    except Exception:result['reportShape']='DENIED'
    else:result['reportShape']='COMPARED'
    try:safe_log(log)
    except Exception:result['originalSafeLogMatch']=False
    else:result['originalSafeLogMatch']=True
    # Classify only expected formats; never echo any unknown line, even on denial.
    try:
        text=re.sub(r'\x1b\[[0-9;]*m','',log.decode())
        lines=text.splitlines();banner={'','    ○','    │╲','    │ ○','    ○ ░','    ░    gitleaks'}
        t=r'(?:[0-9]{1,2}:[0-9]{2}(?:AM|PM)|[0-9]{2}:[0-9]{2}:[0-9]{2})'
        patterns=(t+r' INF 1 commits scanned\.',t+r' INF scanned ~[0-9]+ bytes \([0-9.]+ [A-Za-z]+\) in [0-9.]+(?:ms|s|µs)',t+r' WRN leaks found: 25')
        actual=[x for x in lines if x not in banner]
        result['logShape']={'lineCount':len(lines),'nonBannerLineCount':len(actual),
          'knownCommitSummaryCount':sum(bool(re.fullmatch(patterns[0],x)) for x in actual),
          'knownScanSummaryCount':sum(bool(re.fullmatch(patterns[1],x)) for x in actual),
          'knownLeakSummaryCount':sum(bool(re.fullmatch(patterns[2],x)) for x in actual),
          'unrecognizedLineCount':sum(not any(re.fullmatch(y,x) for y in patterns) for x in actual)}
    except Exception:result['logShape']={'status':'DECODE_DENIED'}
    return result

def main():
    ctx=os.environ;workspace=pathlib.Path(ctx['GITHUB_WORKSPACE']).resolve();temp=pathlib.Path(ctx['RUNNER_TEMP']).resolve()
    public=temp/'accounting-hosted-scanner-probe-public';private=temp/'accounting-hosted-scanner-probe-private'
    public.mkdir(exist_ok=True);private.mkdir(exist_ok=True)
    out=public/'locator-receipt.json'
    record={'status':'DIAGNOSTIC_DENIED','scannerExit':None,'admissionGranted':False,'nativeExecutionAuthorized':False,
      'registrationAuthorized':False,'publicationAuthorized':False,'deploymentAuthorized':False,'scannerSourcePin':PIN}
    write_receipt(out,record)
    try:
        need(len(sys.argv)==2 and sys.argv[1] in ('preflight','scan'))
        event=strict(pathlib.Path(ctx['GITHUB_EVENT_PATH']).read_bytes())
        probe=workspace/'probe';candidate=workspace/'candidate'
        record.update(source_gate(event,ctx,probe,candidate));record['status']='EXACT_PREFLIGHT_ONLY'
        write_receipt(out,record)
        if sys.argv[1]=='preflight':
            print('DIAGNOSTIC_PREFLIGHT_ONLY');return 0
        record['diagnosticStage']='VERIFY_GO_MODULE_PROVENANCE';write_receipt(out,record)
        scanner=temp/'accounting-hosted-scanner-probe-bin'/'gitleaks'
        need(scanner.resolve()==scanner and scanner.stat().st_size>0 and scanner.stat().st_size<=200_000_000)
        record['scannerProvenance']=resolve_provenance(scanner,private)
        record['scannerVersion']=MODULE_VERSION
        record['diagnosticStage']='STRICT_SCAN';write_receipt(out,record)
        rawpath=private/'strict-redacted.json';logpath=private/'strict-redacted.log'
        need(not rawpath.exists() and not logpath.exists())
        rc=scan(candidate,rawpath,logpath,scanner);record['scannerExit']=rc
        record['diagnosticStage']='SANITIZE_LOCATORS';write_receipt(out,record)
        need(rawpath.is_file() and logpath.is_file() and rawpath.stat().st_size<=2_000_000 and logpath.stat().st_size<=2_000_000)
        raw=rawpath.read_bytes();log=logpath.read_bytes()
        record['rawRedactedReportSHA256']=sha(raw);record['rawScanLogSHA256']=sha(log)
        source=git(candidate,'show','HEAD:'+SOURCE_CONTRACT)
        record['sourceContractSHA256']=sha(source)
        record['shapeEvidence']=shape_receipt(raw,log,source,rc)
        record['diagnosticStage']='RETAIN_SHAPE_ONLY';record['status']='STRICT_SCAN_RED_SHAPE_DIAGNOSTIC_ONLY' if rc==1 else 'STRICT_SCAN_UNEXPECTED_STATUS_NO_AUTHORITY'
        write_receipt(out,record);print(record['status'])
        # Never green an unexpected diagnostic. Preserve actual strict red exit.
        return 1
    except Exception:
        record['status']='DIAGNOSTIC_DENIED'
        write_receipt(out,record);print('DIAGNOSTIC_DENIED');return 1
if __name__=='__main__':raise SystemExit(main())
