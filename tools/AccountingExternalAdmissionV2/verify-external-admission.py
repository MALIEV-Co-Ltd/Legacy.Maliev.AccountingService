"""External Accounting review adapter v2 draft. Never returns admission or deployment permission.
Must execute from separate immutable control checkout, never candidate scripts."""
import base64, hashlib, json, os, pathlib, re, subprocess, tempfile, urllib.request
from datetime import datetime, timezone, timedelta

TRUSTED_PREVIEW_SHA256="3e14fb250b20694cfb6630940811a5a27f3a899e9e6e8da62eec5efe74e230ef"

def need(ok,label):
    if not ok: raise ValueError(label)
def unique(items):
    d={}
    for k,v in items:
        need(k not in d,"duplicate key")
        d[k]=v
    return d
def read_json(path):
    return json.loads(path.read_text(),object_pairs_hook=unique)
def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def hex40(v):return isinstance(v,str) and re.fullmatch("[0-9a-f]{40}",v) is not None
def hex64(v):return isinstance(v,str) and re.fullmatch("[0-9a-f]{64}",v) is not None
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def source_identity(root,pin):
    need(git(root,"rev-parse","HEAD")==pin["head"],"external exact head mismatch")
    need(git(root,"rev-parse","HEAD^{tree}")==pin["tree"],"external full tree mismatch")
    need(not git(root,"status","--porcelain","--untracked-files=all","--ignored=matching"),"candidate checkout dirty")
    raw=git(root,"ls-tree","-r","-z","HEAD");items={}
    for row in raw.split("\0"):
        if row:
            meta,path=row.split("\t",1);need(path not in items,"duplicate tree path");items[path]=meta
    for row in pin["controlBlobs"]:
        need(items.get(row["path"])=="100644 blob "+row["blob"],"control bytes mismatch "+row["path"])
    for path,key in (("scripts/verify_atomic_producer_inputs.py","historicalGuardSha256"),("tools/CommerceAtomicProtocol.Tests/public-graph.json","historicalManifestSha256"),("tools/AccountingSuccessorGraph/historical-atomic-protocol-validation.yml","historicalWorkflowSha256")):
        need(sha(root/path)==pin[key],"historical byte mismatch "+path)
    return {"head":pin["head"],"tree":pin["tree"],"controlCount":len(pin["controlBlobs"]),"admissionGranted":False}

def verify_signature(item,authority,role):
    # Trust anchors are separate independently provisioned public key identities,
    # pinned by the immutable external control, not supplied by the candidate.
    need(set(item)=={"record","signature"},"unexpected signed envelope fields")
    need(set(authority)=={"identity","publicKeyPem","publicKeySha256"},"wrong authority schema")
    key=authority["publicKeyPem"].encode()
    need(hashlib.sha256(key).hexdigest()==authority["publicKeySha256"],"public authority key mismatch")
    record=item["record"]
    need(record.get("role")==role and record.get("identity")==authority["identity"],"wrong signed role/identity")
    try: sig=base64.b64decode(item["signature"],validate=True)
    except Exception as exc:raise ValueError("invalid signature encoding") from exc
    need(len(sig)==64,"wrong Ed25519 signature length")
    with tempfile.TemporaryDirectory() as t:
        t=pathlib.Path(t);(t/"pub.pem").write_bytes(key);(t/"body").write_bytes(canonical(record));(t/"sig").write_bytes(sig)
        result=subprocess.run(["openssl","pkeyutl","-verify","-pubin","-inkey",str(t/"pub.pem"),"-rawin","-in",str(t/"body"),"-sigfile",str(t/"sig")],capture_output=True)
        need(result.returncode==0,"signed authority verification failed")
    return record

def time_stamp(v):
    need(isinstance(v,str) and v.endswith("Z"),"invalid UTC timestamp")
    d=datetime.fromisoformat(v[:-1]+"+00:00")
    need(d.tzinfo==timezone.utc,"non-UTC timestamp")
    return d
def fresh(record,now,limit):
    t=time_stamp(record["observedUtc"]);need(now-t<=limit and t<=now,"stale/future evidence")
def validate_signed_evidence(pin,records,now):
    """All signatures must independently bind full exact event identity and policy/control digest.
    Only returns qualification evidence valid, never admission; actual signed live adapter remains unprovisioned."""
    roles={"owner","reviewer","rulesVerifier","scannerVerifier","nativeVerifier"}
    authorities=pin["approvalAuthorities"]
    need(isinstance(authorities,dict) and set(authorities)==roles,"external authority trust anchors unavailable")
    need(len({a["identity"] for a in authorities.values()})==len(roles),"authority identities not independent")
    need(len({a["publicKeySha256"] for a in authorities.values()})==len(roles),"authority key reuse")
    need(set(records)==roles,"required independently signed evidence missing")
    common={"repository":pin["repository"],"pr":pin["pr"],"head":pin["head"],"tree":pin["tree"],"base":pin["base"],"sourceCandidate":pin["sourceCandidate"],"policyVersion":pin["policyVersion"],"controlDigest":digest(pin["controlBlobs"])}
    verified={}
    for role in sorted(roles):
        r=verify_signature(records[role],authorities[role],role)
        need(r.get("binding")==common,"signed evidence scope drift "+role)
        fresh(r,now,timedelta(hours=1))
        verified[role]=r
    owner=verified["owner"];review=verified["reviewer"];rules=verified["rulesVerifier"];scanner=verified["scannerVerifier"];native=verified["nativeVerifier"]
    need(owner.get("decision")=="EXPLICIT_FINAL_HEAD_QUALIFICATION_APPROVED","owner final-head approval missing")
    need(owner.get("reviewDigest")==digest(review) and owner.get("rulesDigest")==digest(rules) and owner.get("scannerDigest")==digest(scanner),"owner did not approve exact independent evidence")
    need(review.get("decision")=="INDEPENDENT_TECHNICAL_REVIEW_PASS" and review.get("reviewerKind")=="AI_TECHNICAL_NOT_GITHUB_HUMAN" and review.get("implementationAgent") is False and review.get("unresolvedFindings")==[],"independent final-head technical review not clean")
    need(rules.get("ruleId")==pin["ruleId"] and rules.get("completeEffectiveReadback") is True and rules.get("humanApprovalRequired") is False and rules.get("requiredChecks")==["validate / validate"] and rules.get("noBypass") is True and rules.get("requirePullRequest") is True and rules.get("requireUpToDate") is True and rules.get("requireResolvedConversations") is True and rules.get("linearHistory") is True and rules.get("forcePush") is False and rules.get("delete") is False and rules.get("repositoryRulesets")==[] and rules.get("organizationRulesets")==[],"effective rules differ, unknown or require human")
    need(scanner.get("incidentId")==pin["historicalIncident"] and scanner.get("providerResolutionAuthenticated") is True and scanner.get("disposition")=="RESOLVED_FALSE_POSITIVE" and scanner.get("exactHeadCheck")=="success" and scanner.get("suppressionUsed") is False,"scanner unresolved or suppressed")
    need(native.get("rawReceiptManifestSha256")==pin["nativeRawReceiptManifestSha256"] and native.get("allNativeSourceContracts") is True and native.get("ordinary")=="success" and native.get("atomicAggregator")=="success" and native.get("actualPeerContracts")=="success" and native.get("noPublication") is True and native.get("unresolvedChangeRequests")==[],"native checks/explicit aggregator incomplete")
    return {"signedEvidenceValid":True,"admissionGranted":False,"deploymentAuthorized":False}

def read_api(pin,path,token):
    need(pin["repository"]=="MALIEV-Co-Ltd/Legacy.Maliev.AccountingService","unexpected API repository")
    req=urllib.request.Request("https://api.github.com/repos/"+pin["repository"]+path,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    with urllib.request.urlopen(req,timeout=20) as resp:return json.load(resp)
def native_observation(pin,api):
    """Read actual GitHub data; the known draft is denied. No arbitrary caller-supplied status flags."""
    p=api("/pulls/"+str(pin["pr"]))
    need(p["head"]["sha"]==pin["head"] and p["base"]["sha"]==pin["base"] and p["head"]["repo"]["full_name"]==pin["repository"] and p["base"]["repo"]["full_name"]==pin["repository"] and p["base"]["ref"]=="main" and p["draft"] is True,"actual draft PR identity differs")
    c=api("/git/commits/"+pin["head"]);need(c["tree"]["sha"]==pin["tree"],"actual external commit tree differs")
    results={}
    for key,job_name in (("graphRun","atomic-protocol"),("ordinaryRun","validate / validate")):
        run=api("/actions/runs/"+str(pin[key]))
        need(run["id"]==pin[key] and run["head_sha"]==pin["head"] and run["event"]=="pull_request","native run provenance mismatch "+key)
        js=api("/actions/runs/"+str(pin[key])+"/jobs?per_page=100")
        need(js.get("total_count")==len(js["jobs"]),"native jobs truncated")
        jobs=[x for x in js["jobs"] if x["name"]==job_name]
        need(len(jobs)==1,"required explicit native job missing "+job_name)
        results[key]={"run":run["id"],"job":jobs[0]["id"],"status":jobs[0]["status"],"conclusion":jobs[0]["conclusion"]}
    need(results["graphRun"]["status"]=="completed" and results["graphRun"]["conclusion"]=="failure","actual review-only graph must refuse")
    return {"nativeObservation":results,"admissionGranted":False}
def final_native_required(pin,api,run_ids):
    """Future external adapter prerequisite: directly authenticate exact successful explicit aggregator and ordinary native runs.
    This helper cannot admit or choose a graph. Other raw peer/financial checks remain separate mandatory replay."""
    need(set(run_ids)=={"ordinary","atomic"} and len(set(run_ids.values()))==2,"ambiguous final native run IDs")
    for role,job_name in (("ordinary","validate / validate"),("atomic","atomic-protocol")):
        rid=run_ids[role];need(type(rid) is int and rid>0,"wrong native run identifier")
        run=api("/actions/runs/"+str(rid))
        need(run["id"]==rid and run["head_sha"]==pin["head"] and run["event"]=="pull_request" and run["status"]=="completed" and run["conclusion"]=="success","native run failed/stale "+role)
        j=api("/actions/runs/"+str(rid)+"/jobs?per_page=100")
        need(j.get("total_count")==len(j["jobs"]),"native jobs truncated")
        jobs=[x for x in j["jobs"] if x["name"]==job_name]
        need(len(jobs)==1 and jobs[0]["status"]=="completed" and jobs[0]["conclusion"]=="success","explicit final native gate failed "+job_name)
    return {"nativeHeadChecksValid":True,"admissionGranted":False}

if __name__=="__main__":
    import sys
    need(len(sys.argv)==2,"usage: external-launcher candidate-checkout")
    trusted=pathlib.Path(__file__).resolve().parent/"trusted-preview.json"
    need(sha(trusted)==TRUSTED_PREVIEW_SHA256,"external preview pin drift")
    pin=read_json(trusted)
    need(pin["status"]=="REVIEW_ONLY_AUTHORITY_UNPROVISIONED" and pin["approvalAuthorities"] is None and pin["finalAuthorization"] is None and pin["admissionGranted"] is False and pin["deploymentAuthorized"] is False,"unexpected live authority in draft")
    print(json.dumps(source_identity(pathlib.Path(sys.argv[1]),pin),sort_keys=True))
    if os.environ.get("GH_TOKEN"):
        print(json.dumps(native_observation(pin,lambda path:read_api(pin,path,os.environ["GH_TOKEN"])),sort_keys=True))
    print("EXTERNAL_POLICY_ONLY_NOT_ADMITTED: independent authority trust anchors and fresh signed final proof unavailable")
