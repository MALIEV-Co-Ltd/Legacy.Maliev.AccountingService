"""Diagnostic only: strict red scanner exit preserved; no admission, tests or DB."""
import hashlib,json,os,pathlib,re,subprocess,sys
REPO='MALIEV-Co-Ltd/Legacy.Maliev.AccountingService'
RID=1301261058
ACTOR=18647332
LOGIN='natthapolvanasrivilai'
HEAD='codex/accounting-hosted-scanner-probe-head-v1'
BASE='codex/accounting-hosted-scanner-probe-base-v1'
CANDIDATE='696d633693441b551a1de480bb07cf71c85cf8ae'
TREE='2013c07b00b9d8965ccc8e4f12d62f05d3b26ad5'
WORKFLOW='.github/workflows/accounting-hosted-scanner-diagnostic-v1.yml'
SCRIPT='tools/AccountingHostedScannerProbeV1/probe.py'
SOURCE_CONTRACT='tools/AccountingLegacySecuritySuccessorV2/source-contract.json'
SOURCE_BLOB='33152b0b50a2cec0f0e0b6433241429d313fe205'
PIN='6eaad039603a4de39fddd1cf5f727391efe9974e'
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
def scan(candidate,rawpath,logpath,runner=subprocess.run):
    # Same original strict command; only redacted JSON report destination added.
    with logpath.open('wb') as log:
        return runner(['gitleaks','git','--redact','--exit-code','1','--report-format','json','--report-path',str(rawpath)],
            cwd=candidate,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=False).returncode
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
        version=subprocess.check_output(['gitleaks','version'],stderr=subprocess.DEVNULL,timeout=15).decode().strip()
        need(version in ('8.30.0','v8.30.0'));record['scannerVersion']=version
        rawpath=private/'strict-redacted.json';logpath=private/'strict-redacted.log'
        need(not rawpath.exists() and not logpath.exists())
        rc=scan(candidate,rawpath,logpath);record['scannerExit']=rc
        need(rawpath.is_file() and logpath.is_file() and rawpath.stat().st_size<=2_000_000 and logpath.stat().st_size<=2_000_000)
        raw=rawpath.read_bytes();log=logpath.read_bytes()
        record['rawRedactedReportSHA256']=sha(raw);record['rawScanLogSHA256']=sha(log)
        source=git(candidate,'show','HEAD:'+SOURCE_CONTRACT)
        record['sourceContractSHA256']=sha(source)
        record['locators']=summarize(raw,source);record['findingCount']=len(record['locators'])
        record['status']='STRICT_SCAN_RED_LOCATORS_ONLY' if rc==1 else 'STRICT_SCAN_UNEXPECTED_STATUS_NO_AUTHORITY'
        write_receipt(out,record);print(record['status'])
        # Never green an unexpected diagnostic. Preserve actual strict red exit.
        return 1
    except Exception:
        record['status']='DIAGNOSTIC_DENIED'
        write_receipt(out,record);print('DIAGNOSTIC_DENIED');return 1
if __name__=='__main__':raise SystemExit(main())
