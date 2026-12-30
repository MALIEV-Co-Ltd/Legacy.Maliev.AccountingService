"""Authenticate and bind exact GitHub workflow evidence, fail closed. No admission or deployment.
Raw ZIPs must come from the native artifact API and their digests must match both
the explicit receipt manifest and GitHub's authenticated artifact metadata.
"""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
import xml.etree.ElementTree as ET

REPO="MALIEV-Co-Ltd/Legacy.Maliev.AccountingService"
CANDIDATE="2c7d2fe512a34b11151f1337313ab2529e7c8ca0"
TREE="b81253cfa7e3f1d6ea9ce21da48e6790c15eb1ea"
STAGE_HEAD="27171b5acb3194c2b0eebf86c8831237a0d77eaa"
STAGE_RUN=52700012029
STAGE_WORKFLOW_ID=464943576
STAGE_WORKFLOW_PATH=".github/workflows/accounting-exact-successor-qualification.yml"
STAGE_BRANCH="codex/accounting-exact-successor-qualification-20261223"
STAGE_TREE="60b75c5ae300226f9ebf8ad20ea936bebcfb31ff"
CURRENT_HEAD="6513f0d9d2463ba1295516943144b3565ab782f9"  # Authenticated dispatch readback.
CURRENT_RUN=52704037495
CURRENT_WORKFLOW_ID=464956559
CURRENT_WORKFLOW_PATH=".github/workflows/accounting-exact-latest-current-main-qualification.yml"
CURRENT_BRANCH="codex/accounting-exact-latest-current-main-20261223"
CURRENT_CONTROL_TREE="2398dae99f63f4a845ce170bf6d674fd30864a38"
CURRENT_MANIFEST_SHA256="e359078b812b3955c3b041941423adde4d27e7a9cd061c889519f8a4e5e47b42"
RECEIPT_MANIFEST_SHA256="5f71409edf584f16de7bda8f075aa31d79903ece2e0603333de4dede961d4a84"
FIXTURE_HEAD="50e963d278a46d603fb84664e89ababaa1884f1f"
FIXTURE_TREE="d84fedfef20aaf250ba5a4849dade5d5b9a69600"
FIXTURE_INVENTORY=json.loads("""[{"path":"tools/CommerceCurrentPeer.Tests/Commerce.CurrentPeer.Tests.csproj","blob":"23ed5038781e440a4fb1e6b9aa137b680aea5f89"},{"path":"tools/CommerceCurrentPeer.Tests/CurrentPeerBindingTests.cs","blob":"72dcc60f66b8fac0435beab8ed6cacef826c3460"},{"path":"tools/CommerceCurrentPeer.Tests/CurrentPeerNormalPostgres.cs","blob":"0e54c11eff3d55ded99f32eedf57025a78a19748"},{"path":"tools/CommerceCurrentPeer.Tests/CurrentPeerNormalProgramTests.cs","blob":"67c71987e944751c0b84908b62c0410637f1f09c"},{"path":"tools/CommerceCurrentPeer.Tests/CurrentPeerPostgres.cs","blob":"d140966c2367f45ba37fa361fdfa8c6310e6b4f2"},{"path":"tools/CommerceCurrentPeer.Tests/verify-and-align-current-main-peers.py","blob":"e3e997fc45f5c8681a2780f445d99451a03f058b"},{"path":"tools/CommerceCurrentPeer.Tests/verify-and-align-current-peers.py","blob":"41cb98eb177b0be830e719c085cfcdd348846a1e"},{"path":"tools/CommerceCurrentPeer.Tests/verify-current-peer-results.py","blob":"bcadde037f032ad9790741332e130b50adab9a77"},{"path":"tools/CommerceCurrentPeer.Tests/verify-normal-program-results.py","blob":"36ea693006b2ee2095bf6c73f83e4c2fabf94a89"}]""")
CURRENT_PEER_RECORDS=[
  {
    "repository": "Legacy.Maliev.AuthService",
    "commit": "78788777046d6ce1d19672e2522578b5fc04b8bd"
  },
  {
    "repository": "Legacy.Maliev.QuotationService",
    "commit": "337a13ef1c991380ca558594e61332ae0f8598a4"
  },
  {
    "repository": "Legacy.Maliev.ServiceDefaults",
    "commit": "f5a753c920d72ac9dafd46311e07b84b92d91eed"
  },
  {
    "repository": "Legacy.Maliev.CompatibilityContracts",
    "commit": "023bf48c464d2492511ac731c5015b9981004be4"
  }
]
CURRENT_REFS={r["repository"].rsplit(".",1)[1]:r["commit"] for r in CURRENT_PEER_RECORDS}
EXPECTED={"source","ordinary","historical","publisher","current-dispatch","current-normal"}
NAMES={"source":"accounting-final-source-proof","ordinary":"accounting-final-ordinary","historical":"accounting-final-historical-financial","publisher":"accounting-final-publisher-parity","current-dispatch":"accounting-exact-latest-main-dispatch","current-normal":"accounting-exact-latest-main-normal-program"}

def need(ok,label):
    if not ok:raise ValueError(label)
def sha_bytes(b):return hashlib.sha256(b).hexdigest()
def sha(path):return sha_bytes(path.read_bytes())
def checked_manifest(m):
    need(m.get("status")=="PROPOSED_NATIVE_RECEIPTS_NOT_ADMITTED" and m.get("candidate")==CANDIDATE and m.get("tree")==TREE and m.get("deploymentAuthorized") is False,"wrong candidate or authorization")
    need(m.get("provider")=="github-actions-authenticated","untrusted evidence provider")
    need(isinstance(CURRENT_HEAD,str) and re.fullmatch(r"[0-9a-f]{40}",CURRENT_HEAD) and type(CURRENT_RUN) is int and type(CURRENT_WORKFLOW_ID) is int and isinstance(CURRENT_CONTROL_TREE,str) and re.fullmatch(r"[0-9a-f]{40}",CURRENT_CONTROL_TREE),"exact current native identity not established")
    rows={}
    for row in m.get("receipts",[]):
        name=row["lane"]
        need(name in EXPECTED and name not in rows,"duplicate or unknown lane")
        need(row.get("artifactName")==NAMES[name],"wrong artifact name")
        need(type(row.get("runId")) is int and row["runId"]>0 and type(row.get("artifactId")) is int and row["artifactId"]>0,"invalid native artifact identity")
        need(re.fullmatch(r"[0-9a-f]{40}",row["head"]) and re.fullmatch(r"[0-9a-f]{64}",row["zipSha256"]),"invalid immutable identity")
        if not name.startswith("current-"):
            need(row["runId"]==STAGE_RUN and row["head"]==STAGE_HEAD,"wrong exact stage-one run/head")
        else:
            need(row["runId"]==CURRENT_RUN and row["head"]==CURRENT_HEAD,"wrong exact current native run/head")
        rows[name]=row
    need(set(rows)==EXPECTED,"missing exact qualification lane")
    need(rows["current-dispatch"]["runId"]==rows["current-normal"]["runId"] and rows["current-dispatch"]["head"]==rows["current-normal"]["head"],"current peer lanes not same native run/head")
    need(len({r["artifactId"] for r in rows.values()})==len(rows),"duplicate artifact ID")
    refs=m.get("currentPeerReferences",[])
    need(isinstance(refs,list) and refs==CURRENT_PEER_RECORDS,"stale or wrong current peer graph")
    names=set()
    for entry in refs:
        need(set(entry)=={"repository","commit"} and entry["repository"] not in names and re.fullmatch(r"[0-9a-f]{40}",entry["commit"]),"malformed or duplicate peer record")
        names.add(entry["repository"])
    need(len(names)==4,"exact four peer identities required")
    return rows

def load_exact_receipt_manifest(path):
    need(sha(path)==RECEIPT_MANIFEST_SHA256,"wrong exact six-lane receipt manifest")
    return checked_manifest(json.loads(path.read_text()))

def verify_metadata(row,run,artifacts,jobs):
    need(run.get("id")==row["runId"] and run.get("head_sha")==row["head"] and run.get("event")=="pull_request","run identity mismatch")
    current=row["lane"].startswith("current-")
    expected_workflow=(CURRENT_WORKFLOW_ID,CURRENT_WORKFLOW_PATH,CURRENT_BRANCH) if current else (STAGE_WORKFLOW_ID,STAGE_WORKFLOW_PATH,STAGE_BRANCH)
    need((run.get("workflow_id"),run.get("path"),run.get("head_branch"))==expected_workflow,"wrong exact native workflow identity")
    need(run.get("repository",{}).get("full_name")==REPO and run.get("head_repository",{}).get("full_name")==REPO,"run repository mismatch")
    need(run.get("status")=="completed" and run.get("conclusion")=="success" and type(run.get("run_attempt")) is int and run["run_attempt"]==1,"native run not passed")
    need(isinstance(jobs,list) and jobs and all(j.get("status")=="completed" and j.get("conclusion")=="success" for j in jobs),"native attempt has non-success job")
    expected_jobs={"source-gate","ordinary","historical-financial","publisher","qualification-summary-not-admission"} if not row["lane"].startswith("current-") else {"dispatch","normal-program"}
    need({j.get("name") for j in jobs}==expected_jobs and len(jobs)==len(expected_jobs),"native exact job inventory")
    wanted=[a for a in artifacts if a.get("id")==row["artifactId"]]
    need(len(wanted)==1,"artifact ID not from declared authenticated run")
    a=wanted[0]
    need(a.get("name")==row["artifactName"] and a.get("digest")=="sha256:"+row["zipSha256"] and a.get("expired") is False,"artifact digest/name/expiry mismatch")
    meta=a.get("workflow_run",{})
    need(meta.get("id")==row["runId"] and meta.get("head_sha")==row["head"],"artifact run/head mismatch")


def verify_fresh_receipt(row, run, artifacts, jobs):
    from datetime import datetime, timezone
    current = row["lane"].startswith("current-")
    names = {value for key,value in NAMES.items() if key.startswith("current-") == current}
    need(len(artifacts) == len(names) and {x["name"] for x in artifacts} == names, "unexpected uploads")
    expected = {"source":"source-gate", "ordinary":"ordinary", "historical":"historical-financial",
                "publisher":"publisher", "current-normal":"normal-program", "current-dispatch":"dispatch"}
    producer = [j for j in jobs if j["name"] == expected[row["lane"]]]
    need(len(producer) == 1 and producer[0]["id"] == row["producerJobId"], "wrong upload producer")
    need(all(j["run_id"] == run["id"] and type(j["run_attempt"]) is int and j["run_attempt"] == 1
             and j["head_sha"] == run["head_sha"] for j in jobs), "wrong job provenance")
    pulls = run["pull_requests"]
    need(len(pulls) == 1 and pulls[0]["number"] == (111 if current else 110)
         and pulls[0]["base"]["sha"] == (STAGE_HEAD if current else CANDIDATE)
         and pulls[0]["head"]["sha"] == run["head_sha"], "wrong fresh pull request")
    upload = [a for a in artifacts if a["id"] == row["artifactId"]]
    need(len(upload) == 1 and upload[0]["expires_at"] == row["expiresAt"], "wrong upload expiry")
    expires = datetime.strptime(row["expiresAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    need(datetime.now(timezone.utc) < expires, "expired original upload")

def safe_unzip(path,dest):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        need(len(names)==len(set(names)) and 0<len(names)<500,"duplicate or excessive ZIP entries")
        total=0
        for info in z.infolist():
            name=pathlib.PurePosixPath(info.filename)
            need(not name.is_absolute() and ".." not in name.parts and "\\" not in info.filename,"unsafe ZIP entry")
            need((info.external_attr>>16)&0o170000 != 0o120000,"ZIP symlink not permitted")
            total+=info.file_size
            need(total<100_000_000,"oversized expanded proof")
        z.extractall(dest)

def unique_trx(root,total):
    paths=list(root.rglob("*.trx"));need(len(paths)==1,"exact one native TRX")
    raw=paths[0].read_bytes();doc=ET.fromstring(raw)
    c=next((x for x in doc.iter() if x.tag.endswith("Counters")),None)
    need(c is not None and all(int(c.attrib[k])==v for k,v in {"total":total,"executed":total,"passed":total,"failed":0,"notExecuted":0}.items()),"native exact counters mismatch")
    return sha_bytes(raw)

def run_check(script,root,*args):
    subprocess.run([sys.executable,"-B",str(script),*(str(a) for a in args)],cwd=root,check=True)

def verify_current_source(p):
    need(p.get('sourceInventoryEvidence') == {'original': {'files': 1932, 'bytesSha256': '790fa3b8d4d4d751d82002b14e73581483720a5a1c35698f788bdf982791402f', 'gitObjectsSha256': '420e235d1238ecff235a5e94975d2935734dec3634f4dd76ae43fca4cad07e91', 'worktreeGitObjectsSha256': 'aaa7a3590c4dd5d9da19e9b53ffd5b665d28ee5ab53b5be4390e357c4e43bcb1'}, 'prepared': {'files': 1932, 'bytesSha256': '2ac89fddbdb1b06b1fb682208ee2119415aad187c7e09fbfd6d4a46349990401', 'gitObjectsSha256': 'a769aee3f0e215576f421d79df362af1bdc24f57f2b3571a02efdc6c7bd540c4', 'worktreeGitObjectsSha256': '71a730462ab6384bf5dd4d96839d28e47d1c2e0b06c97820e845ed2f90d8159d'}}, 'wrong full source inventories')
    need(p.get("status")=="EXACT_LATEST_CURRENT_PEER_SOURCE_NOT_ADMITTED" and p.get("candidateSourceCommit")==CANDIDATE and p.get("candidateSourceTree")==TREE,"wrong current native candidate identity")
    need(p.get("fixtureHarnessCommit")==FIXTURE_HEAD and p.get("controlHead")==CURRENT_HEAD and p.get("controlTree")==CURRENT_CONTROL_TREE and p.get("manifestSha256")==CURRENT_MANIFEST_SHA256,"wrong current native control identity")
    need(p.get("fixtureHarnessSourceInventory")==FIXTURE_INVENTORY and p.get("exactSourceCheckCount")==21 and p.get("packageOverlayCount")==21 and p.get("securityBackportCount")==1,"wrong exact native fixture/source checks")
    refs=[{"repository":"Legacy.Maliev.AccountingService","commit":CANDIDATE}]+[{"repository":"Legacy.Maliev."+k,"commit":v} for k,v in CURRENT_REFS.items()]
    need(p.get("actualRepositories")==sorted(refs,key=lambda r:r["repository"]) and p.get("productionAcceptance") is False,"wrong observed actual-main peer references")

def verify_raw(row,archive,candidate,control,current):
    need(sha(archive)==row["zipSha256"],"raw artifact bytes not declared by authenticated API")
    lane=row["lane"]
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d);safe_unzip(archive,root)
        if lane=="source":
            p=json.loads((root/"source-proof.json").read_text())
            need(p=={"controlHead":STAGE_HEAD,"controlTree":STAGE_TREE,"status":"EXACT_SOURCE_QUALIFIED_NOT_ADMITTED","candidateSourceCommit":CANDIDATE,"candidateSourceTree":TREE,"baseCommit":"04780ec77eb451a1fa103dc7488d1cdc1435c51d","historicalProducer":"6c668ea8a16cbc14ba92d5a17f9fe04d85826eed","changedPaths":38,"protectedDifferences":7,"protectedEqual":115,"originalGuardHistoricalPass":True,"originalGuardSuccessorDenied":True,"published":False},"wrong source proof")
        elif lane=="ordinary":
            unique_trx(root,1661)
            run_check(candidate/"scripts/verify-runner-coverage.py",candidate,root)
            for script in ["verify-employee-completion.py","verify-file-metadata.py","verify-payment-file-metadata.py"]:
                run_check(candidate/"scripts"/script,candidate,root,"--full")
            run_check(candidate/"scripts/verify-paid-invoice-wire.py",candidate,root,"--full")
            # Verify the existing authenticated original wire receipt; never
            # reseal it during replay or overwrite the original artifact.
            run_check(candidate/"scripts/retain-paid-invoice-wire.py",candidate,root,"--expected-head",CANDIDATE)
        elif lane=="historical":
            atomic=root/"atomic-successor-results";cache=root/"defaults-cache-successor-results"
            manifests=list(root.rglob("exact-historical-successor-proposal.json"))
            need(len(manifests)==1 and manifests[0].read_bytes()==(control/"tools/AccountingSuccessorAdmission/exact-historical-successor-proposal.json").read_bytes(),"wrong embedded historical candidate manifest")
            unique_trx(atomic,17);unique_trx(cache,9)
            run_check(candidate/"scripts/verify-atomic-protocol-results.py",candidate,atomic)
            # Re-run the unchanged raw nine-case verifier; qualification wrapper
            # records actual Defaults source pin separately without altering counter rules.
            run_check(candidate/"scripts/verify-defaults-cache-compat-results.py",candidate,cache)
            proof=json.loads((cache/"defaults-cache-successor-proof.json").read_text())
            need(proof.get("defaultsCommit")=="f938b4b6cb9976ea94fb190f753f77dc84948b56" and proof.get("runtimeTarget")=="net11.0" and proof.get("independentAdmission")=="pending","wrong cache successor provenance")
        elif lane=="publisher":
            unique_trx(root,1)
            src=(root/"source.txt").read_text()
            need("source="+CANDIDATE in src and "defaults=f938b4b6cb9976ea94fb190f753f77dc84948b56" in src and "contracts=fe17b8cea8ace3eef5434f8b29c9038f5c975613" in src,"wrong publisher source pins")
            need("liveness 200" in (root/"liveness.txt").read_text() and "Microsoft.AspNetCore.App 11." in (root/"runtimes.txt").read_text(),"wrong publisher runtime/health")
            names=["assets.json","audited-assets.json","inventory.json","vulnerabilities.json","runtime.deps.json"]
            run_check(control/"tools/AccountingSuccessorAdmission/verify-accounting-container-security.py",candidate,*[root/n for n in names],root/"recomputed.json")
            need(json.loads((root/"package-proof.json").read_text())==json.loads((root/"recomputed.json").read_text()),"package raw proof differs from recomputation")
        else:
            verify_current_source(json.loads((root/"current-source-proof.json").read_text()))
            total=9 if lane=="current-dispatch" else 2
            unique_trx(root,total)
            s="verify-current-peer-results.py" if total==9 else "verify-normal-program-results.py"
            run_check(current/"tools/CommerceCurrentPeer.Tests"/s,current,root)
    return True

def api(path,token,repo=REPO):
    need(repo==REPO or repo in {"MALIEV-Co-Ltd/Legacy.Maliev."+k for k in CURRENT_REFS},"foreign peer repo")
    req=urllib.request.Request("https://api.github.com/repos/"+repo+path,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    with urllib.request.urlopen(req,timeout=20) as resp:return json.load(resp)

def require_latest_peers(token):
    for peer,expected in CURRENT_REFS.items():
        repo="MALIEV-Co-Ltd/Legacy.Maliev."+peer
        head=api("/git/ref/heads/main",token,repo)
        need(head.get("object",{}).get("sha")==expected,"actual peer main advanced: "+peer)
    run=api("/actions/runs/51251559712",token,"MALIEV-Co-Ltd/Legacy.Maliev.QuotationService")
    need(run.get("head_sha")==CURRENT_REFS["QuotationService"] and run.get("event")=="push" and run.get("head_branch")=="main" and run.get("path")==".github/workflows/ci-main.yml" and run.get("status")=="completed" and run.get("conclusion")=="success","Quotation exact main CI not accepted")

def pages(path,field,token):
    rows=[];sep="&" if "?" in path else "?"
    for page in range(1,11):
        payload=api(f"{path}{sep}per_page=100&page={page}",token)
        data=payload[field];need(isinstance(data,list) and len(data)<=100,"metadata pagination malformed")
        rows.extend(data)
        if len(data)<100:return rows
    raise ValueError("metadata truncated")

def verify_clean_checkout(path,head,tree):
    need(path.is_dir() and not path.is_symlink() and path.resolve()==path,"noncanonical control/source checkout")
    def git(*args):
        return subprocess.check_output(["git","-C",str(path),*args],text=True).strip()
    need(git("rev-parse","HEAD")==head and git("rev-parse","HEAD^{tree}")==tree,"wrong exact control/source checkout")
    need(not git("status","--porcelain","--untracked-files=all","--ignored=matching"),"dirty control/source checkout")

def main():
    need(len(sys.argv)==7,"usage: receipt manifest archive directory exact candidate checkout stage control checkout current harness checkout latest control checkout")
    manifest,archives,candidate,control,current,latest_control=(pathlib.Path(x).resolve() for x in sys.argv[1:])
    verify_clean_checkout(candidate,CANDIDATE,TREE)
    verify_clean_checkout(control,STAGE_HEAD,STAGE_TREE)
    verify_clean_checkout(current,FIXTURE_HEAD,FIXTURE_TREE)
    verify_clean_checkout(latest_control,CURRENT_HEAD,CURRENT_CONTROL_TREE)
    need(sha(latest_control/"tools/AccountingSuccessorAdmission/exact-latest-main-peer-proposal.json")==CURRENT_MANIFEST_SHA256,"wrong exact current peer manifest checkout")
    rows=load_exact_receipt_manifest(manifest)
    token=os.environ.get("GH_TOKEN");need(bool(token),"authenticated GitHub API token required")
    require_latest_peers(token)
    for row in rows.values():
        run=api(f"/actions/runs/{row['runId']}",token)
        artifacts=pages(f"/actions/runs/{row['runId']}/artifacts","artifacts",token)
        jobs=pages(f"/actions/runs/{row['runId']}/attempts/{run['run_attempt']}/jobs","jobs",token)
        verify_metadata(row,run,artifacts,jobs)
        verify_fresh_receipt(row,run,artifacts,jobs)
        verify_raw(row,archives/(row["lane"]+".zip"),candidate,control,current)
    require_latest_peers(token)
    verify_clean_checkout(candidate,CANDIDATE,TREE)
    verify_clean_checkout(control,STAGE_HEAD,STAGE_TREE)
    verify_clean_checkout(current,FIXTURE_HEAD,FIXTURE_TREE)
    verify_clean_checkout(latest_control,CURRENT_HEAD,CURRENT_CONTROL_TREE)
    print(json.dumps({"status":"ALL_EXACT_NATIVE_RECEIPTS_REVALIDATED_NOT_ADMITTED","candidate":CANDIDATE,"laneCount":len(rows),"independentReviewRequired":True,"admissionGranted":False,"deploymentAuthorized":False},sort_keys=True))

if __name__=="__main__":main()
