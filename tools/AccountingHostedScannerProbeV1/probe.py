"""Diagnostic only: strict red scanner exit preserved; no admission, tests or DB."""
import hashlib,json,os,pathlib,re,subprocess,sys
REPO='MALIEV-Co-Ltd/Legacy.Maliev.AccountingService'
RID=1301261058
ACTOR=18647332
LOGIN='natthapolvanasrivilai'
HEAD='codex/accounting-hosted-scanner-probe-head-v3'
BASE='codex/accounting-hosted-scanner-probe-base-v3'
CANDIDATE='74cc9b1b25c5410e4a63d7c943620f50d07ea187'
TREE='0a6f603ff963483fca3c98e0f1b47f393d98ca8b'
WORKFLOW='.github/workflows/accounting-hosted-scanner-diagnostic-v1.yml'
SCRIPT='tools/AccountingHostedScannerProbeV1/probe.py'
SOURCE_CONTRACT='tools/AccountingLegacySecuritySuccessorV2/source-contract.json'
SOURCE_BLOB='33152b0b50a2cec0f0e0b6433241429d313fe205'
FIXTURE='Legacy.Maliev.AccountingService.Tests/Fixtures/InvoiceDelegationChainFixture.cs'
FIXTURE_BLOB='45a34de30a33a5e7813efc7a1919d068bbef44a6'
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
    need(gtext(g,candidate,'rev-parse','HEAD:'+FIXTURE)==FIXTURE_BLOB)
    for name in ('.gitleaks.toml', '.gitleaksignore'):
        need(not (candidate/name).exists() and not (candidate/name).is_symlink())
    need(not gtext(g,candidate,'ls-files','--','.gitleaks.toml','.gitleaksignore'))
    need(not any(ctx.get(k) for k in ('GITLEAKS_CONFIG','GITLEAKS_CONFIG_TOML')))
    return {'probeHead':head,'candidate':CANDIDATE,'candidateTree':TREE,'sourceContractBlob':SOURCE_BLOB,'checkoutCommits':1,'defaultConfig':True}
def valid_path(v):
    return type(v)is str and 0<len(v)<=512 and re.fullmatch('[A-Za-z0-9_./+ -]+',v) is not None and not v.startswith('/') and '..' not in v.split('/')
def summarize(raw,source_bytes,fixture_bytes):
    rows=strict(raw);need(type(rows)is list and len(rows)<=1000)
    source_lines=source_bytes.decode().splitlines()
    fixture_lines=fixture_bytes.decode().splitlines()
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
        if path==FIXTURE and line==end and line<=len(fixture_lines):
            pin=re.fullmatch(r'    private const string PreparedAuthProofCommit = "([0-9a-f]{40})";',fixture_lines[line-1])
            if pin:
                row['knownSourceField']='PreparedAuthProofCommit'
                row['sourceValueSHA256']=sha(pin.group(1).encode())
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
def safe_log(raw):
    # Accept only the exact scanner summary shape. Never publish logs or raw matches.
    text=re.sub(r'\x1b\[[0-9;]*m','',raw.decode())
    lines=text.splitlines()
    banner={'','    ○','    │╲','    │ ○','    ○ ░','    ░    gitleaks'}
    time=r'(?:[0-9]{1,2}:[0-9]{2}(?:AM|PM)|[0-9]{2}:[0-9]{2}:[0-9]{2})'
    patterns=(time+r' INF 1 commits scanned\.',time+r' INF scanned ~[0-9]+ bytes \([0-9.]+ [A-Za-z]+\) in [0-9.]+(?:ms|s|µs)',time+r' WRN leaks found: 26')
    actual=[x for x in lines if x not in banner]
    need(len(actual)==3 and all(re.fullmatch(p,l) for p,l in zip(patterns,actual)))

def shape_receipt(raw,log,locators):
    rows=strict(raw)
    fields={'RuleID','Description','StartLine','EndLine','StartColumn','EndColumn','Match','Secret','File',
            'SymlinkFile','Commit','Link','Entropy','Author','Email','Date','Message','Tags','Fingerprint'}
    for row in rows:
        need(set(row)==fields)
        link='https://github.com/'+REPO+'/blob/'+CANDIDATE+'/'+row['File']+'#L'+str(row['StartLine'])
        if row['EndLine']!=row['StartLine']:link+='-L'+str(row['EndLine'])
        need(row['Link']==link)
    safe_log(log)
    def digest(values):
        return sha(json.dumps(values,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
    return {'reportSchemaMatch':True,'safeLogMatch':True,
            'canonicalReportSHA256':digest(sorted(rows,key=lambda x:x['Fingerprint'])),
            'locatorDigestSHA256':digest(locators)}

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
        fixture=git(candidate,'show','HEAD:'+FIXTURE)
        record['fixtureBlob']=FIXTURE_BLOB
        record['fixtureSHA256']=sha(fixture)
        locators=summarize(raw,source,fixture)
        record['findingCount']=len(locators)
        # Only the two already reviewed files and their exact source-field locations may leave the runner.
        need(len(locators)==26 and all(row['knownSourceField'] and row['sourceValueSHA256'] for row in locators))
        need(sum(row['path']==SOURCE_CONTRACT and row['rule']=='sourcegraph-access-token' for row in locators)==25)
        need(sum(row['path']==FIXTURE and row['rule']=='generic-api-key' and row['startLine']==33 for row in locators)==1)
        record['shape']=shape_receipt(raw,log,locators)
        need(record['shape']['locatorDigestSHA256']=='435acf2efb859ef4ec50d2834676574719cf2be29f876494d69f308b1e254a34')
        record['locators']=locators
        record['diagnosticStage']='RETAIN_LOCATORS';record['status']='STRICT_SCAN_RED_LOCATORS_ONLY' if rc==1 else 'STRICT_SCAN_UNEXPECTED_STATUS_NO_AUTHORITY'
        write_receipt(out,record);print(record['status'])
        # Never green an unexpected diagnostic. Preserve actual strict red exit.
        return 1
    except Exception:
        record['status']='DIAGNOSTIC_DENIED'
        write_receipt(out,record);print('DIAGNOSTIC_DENIED');return 1
if __name__=='__main__':raise SystemExit(main())
