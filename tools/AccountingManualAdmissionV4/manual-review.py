"""Manual Accounting review-only policy v4. No signing authorities or admission mechanism.
The actual authenticated owner conversation and private independent native review are
verified by root outside this candidate. Hashes are integrity only, not authorization."""
import hashlib,json,os,pathlib,re,subprocess,urllib.request
from datetime import datetime,timezone,timedelta

EXPECTED_PIN_SHA="c2dece9fdcea6c31ece83b8f72f95662db745f4f3881f47e44cee9076688faee"

def need(x,msg):
    if not x:raise ValueError(msg)
def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,"duplicate key");d[k]=v
    return d
def parse(s):return json.loads(s,object_pairs_hook=unique)
def canonical(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def hex64(v):return isinstance(v,str) and re.fullmatch("[0-9a-f]{64}",v) is not None
def stamp(v):
    need(isinstance(v,str) and v.endswith("Z"),"UTC timestamp required")
    return datetime.fromisoformat(v[:-1]+"+00:00")
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def scope(pin):
    return {"repository":pin["repository"],"pr":pin["pr"],"base":pin["base"],"head":pin["head"],"tree":pin["tree"],"sourceCandidate":pin["sourceCandidate"],"policyVersion":pin["policyVersion"],"controlManifestDigest":digest(pin["controlBlobs"])}
def source_identity(root,pin):
    need(git(root,"rev-parse","HEAD")==pin["head"] and git(root,"rev-parse","HEAD^{tree}")==pin["tree"],"external full candidate head/tree drift")
    need(not git(root,"status","--porcelain","--untracked-files=all","--ignored=matching"),"candidate checkout dirty")
    rows={}
    for row in git(root,"ls-tree","-r","-z","HEAD").split("\0"):
        if row:
            meta,path=row.split("\t",1);need(path not in rows,"duplicate tree path");rows[path]=meta
    for item in pin["controlBlobs"]:
        need(rows.get(item["path"])=="100644 blob "+item["blob"],"control byte drift")
    for path,key in (("scripts/verify_atomic_producer_inputs.py","historicalGuardSha256"),("tools/CommerceAtomicProtocol.Tests/public-graph.json","historicalManifestSha256"),("tools/AccountingSuccessorGraph/historical-atomic-protocol-validation.yml","historicalWorkflowSha256")):
        need(sha(root/path)==pin[key],"historical evidence byte drift")
    return {"head":pin["head"],"tree":pin["tree"],"controlCount":len(pin["controlBlobs"]),"admissionGranted":False}
def api(pin,path,token):
    need(pin["repository"]=="MALIEV-Co-Ltd/Legacy.Maliev.AccountingService","unexpected repository")
    req=urllib.request.Request("https://api.github.com/repos/"+pin["repository"]+path,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    with urllib.request.urlopen(req,timeout=20) as resp:return json.load(resp)
def verify_run(pin,get,rid,role,expected_conclusion):
    w=pin["workflowPins"][role];r=get("/actions/runs/"+str(rid))
    need(r["id"]==rid and r["head_sha"]==pin["head"] and r["event"]=="pull_request" and r.get("workflow_id")==w["id"] and r.get("path")==w["path"] and r.get("run_attempt")==w["attempt"] and r.get("head_branch")==pin["headBranch"] and (r.get("repository") or {}).get("full_name")==pin["repository"] and (r.get("head_repository") or {}).get("full_name")==pin["repository"] and r["status"]=="completed" and r["conclusion"]==expected_conclusion,"exact authenticated native run mismatch "+role)
    roles=get("/actions/runs/"+str(rid)+"/jobs?per_page=100")
    need(roles.get("total_count")==len(roles["jobs"]),"native jobs truncated")
    selected=[j for j in roles["jobs"] if j["name"]==w["job"]]
    need(len(selected)==1 and selected[0]["status"]=="completed" and selected[0]["conclusion"]==expected_conclusion,"explicit native check not expected "+role)
    return {"runId":rid,"jobId":selected[0]["id"],"workflowId":w["id"],"workflowPath":w["path"],"attempt":w["attempt"],"conclusion":expected_conclusion}
def scanner_green(pin,get):
    data=get("/commits/"+pin["head"]+"/check-runs?filter=latest&per_page=100")
    need(data.get("total_count")==len(data["check_runs"]),"checks truncated")
    checks=[x for x in data["check_runs"] if x["name"]=="GitGuardian Security Checks"]
    need(len(checks)==1 and checks[0].get("head_sha")==pin["head"] and checks[0].get("status")=="completed" and checks[0].get("conclusion")=="success","exact head scanner not green")
    return checks[0]["id"]
def current_preview(pin,get):
    p=get("/pulls/"+str(pin["pr"]));c=get("/git/commits/"+pin["head"])
    need(p["head"]["sha"]==pin["head"] and p["base"]["sha"]==pin["base"] and p["draft"] is True and p["base"]["ref"]=="main" and p["head"]["repo"]["full_name"]==p["base"]["repo"]["full_name"]==pin["repository"] and c["tree"]["sha"]==pin["tree"],"current exact draft mismatch")
    return {"ordinary":verify_run(pin,get,pin["ordinaryRun"],"ordinary","success"),"atomic":verify_run(pin,get,pin["graphRun"],"atomic","failure"),"scannerCheck":scanner_green(pin,get),"admissionGranted":False}
def inspect_packet(data,expected_sha):
    """Check integrity only. Root must obtain independently reviewed private bytes, inspect sources
    and actual artifact manifests before delivering exact digest to owner. Caller JSON is not authority."""
    need(hex64(expected_sha) and hashlib.sha256(data).hexdigest()==expected_sha,"private review packet digest mismatch")
    return parse(data.decode())
def inspect_manual_comment(pin,get,comment_id,expected,now):
    """Authenticated GitHub comment readback, not consent. Root separately must verify
    user personally authored exact comment and confirmed its ID/digest in authenticated chat."""
    need(type(comment_id) is int and comment_id>0,"numeric owner comment ID required")
    c=get("/issues/comments/"+str(comment_id));u=c.get("user",{});o=pin["actualOwnerObserved"]
    need(c.get("id")==comment_id and c.get("issue_url")=="https://api.github.com/repos/"+pin["repository"]+"/issues/"+str(pin["pr"]) and u.get("id")==o["id"] and u.get("login")==o["login"] and u.get("type")=="User" and c.get("author_association") in ("OWNER","MEMBER"),"owner comment actor/PR mismatch")
    need(c.get("created_at")==c.get("updated_at"),"owner comment edited")
    t=stamp(c["created_at"]);need(t<=now and now-t<=timedelta(hours=1),"owner comment stale/future")
    body=c.get("body","");need(parse(body)==expected,"exact owner comment scope mismatch")
    return {"commentId":comment_id,"bodySha256":hashlib.sha256(body.encode()).hexdigest(),"createdUtc":c["created_at"],"identityVerified":True,"chatConsentVerified":False,"executionAuthorized":False,"admissionGranted":False}
def stage_a_comment(pin,private_packet_sha,review_digest):
    need(hex64(private_packet_sha) and hex64(review_digest),"invalid packet/review digest")
    return {"schema":4,"phase":"VALIDATION_ONLY","binding":scope(pin),"privatePacketSha256":private_packet_sha,"independentReviewDigest":review_digest,"decision":"AUTHORIZE_EXACT_NATIVE_VALIDATION_ONLY_NO_PUBLISH_NO_DEPLOY"}
def stage_b_comment(pin,stage_a,private_packet_sha,final_review_digest,native,scanner_disposition_digest):
    need(set(stage_a)=={"commentId","bodySha256"} and type(stage_a["commentId"]) is int and hex64(stage_a["bodySha256"]),"invalid stage A reference")
    need(all(hex64(x) for x in (private_packet_sha,final_review_digest,scanner_disposition_digest)),"invalid final evidence digest")
    need(set(native)=={"ordinary","atomic","rawArtifactManifestSha256"} and hex64(native["rawArtifactManifestSha256"]),"native evidence absent")
    for role in ("ordinary","atomic"):
        r=native[role];w=pin["workflowPins"][role]
        need(r.get("workflowId")==w["id"] and r.get("workflowPath")==w["path"] and r.get("attempt")==w["attempt"] and r.get("conclusion")=="success" and type(r.get("runId")) is int and type(r.get("jobId")) is int,"final native gate identity mismatch")
    return {"schema":4,"phase":"FINAL_ADMISSION_REVIEW","binding":scope(pin),"stageAOwnerRecord":stage_a,"privatePacketSha256":private_packet_sha,"independentFinalReviewDigest":final_review_digest,"nativeEvidence":native,"scannerDispositionDigest":scanner_disposition_digest,"decision":"AUTHORIZE_EXACT_HEAD_FINAL_ADMISSION_REVIEW_NO_DEPLOY"}
def draft_denial(pin):
    need(pin["status"]=="MANUAL_POLICY_REVIEW_ONLY_NOT_ACTIVATED" and all(pin.get(x) is None for x in ("rootReviewEvidence","ownerChatConfirmation","scannerDisposition","validationOwnerAuthorization","finalOwnerAuthorization")) and pin.get("admissionGranted") is False and pin.get("deploymentAuthorized") is False,"unexpected authority in manual draft")
    return {"status":"MANUAL_POLICY_DRAFT_NOT_ADMITTED","rootExternalReviewVerified":False,"ownerChatConsentVerified":False,"validationAuthorized":False,"admissionGranted":False,"deploymentAuthorized":False}
if __name__=="__main__":
    import sys
    need(len(sys.argv)==2,"usage: manual-review candidate-checkout")
    p=pathlib.Path(__file__).resolve().parent/"trusted-preview.json"
    need(sha(p)==EXPECTED_PIN_SHA,"immutable external candidate pin changed")
    pin=parse(p.read_text())
    print(json.dumps(source_identity(pathlib.Path(sys.argv[1]),pin),sort_keys=True))
    if os.environ.get("GH_TOKEN"):
        print(json.dumps(current_preview(pin,lambda path:api(pin,path,os.environ["GH_TOKEN"])),sort_keys=True))
    print(json.dumps(draft_denial(pin),sort_keys=True))
