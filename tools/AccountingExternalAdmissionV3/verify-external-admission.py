"""External Accounting review adapter v3 two-stage draft. Never returns admission or deployment permission.
Must execute from separate immutable control checkout, never candidate scripts."""
import base64, hashlib, json, os, pathlib, re, subprocess, tempfile, urllib.request
from datetime import datetime, timezone, timedelta

TRUSTED_PREVIEW_SHA256="ae6fda0e097287de18c616680b3d8e2d2155eaefe91680ff9e40c2562adb55f0"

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
def verify_run_identity(pin,run,rid,role):
    expected=pin["workflowPins"][role]
    need(run["id"]==rid and run["head_sha"]==pin["head"] and run["event"]=="pull_request" and run.get("workflow_id")==expected["id"] and run.get("path")==expected["path"] and run.get("run_attempt")==expected["attempt"] and run.get("head_branch")==pin["headBranch"] and (run.get("repository") or {}).get("full_name")==pin["repository"] and (run.get("head_repository") or {}).get("full_name")==pin["repository"],"native workflow/repository/branch/attempt identity mismatch "+role)

def native_observation(pin,api):
    """Read actual GitHub data; the known draft is denied. No arbitrary caller-supplied status flags."""
    p=api("/pulls/"+str(pin["pr"]))
    need(p["head"]["sha"]==pin["head"] and p["base"]["sha"]==pin["base"] and p["head"]["repo"]["full_name"]==pin["repository"] and p["base"]["repo"]["full_name"]==pin["repository"] and p["base"]["ref"]=="main" and p["draft"] is True,"actual draft PR identity differs")
    c=api("/git/commits/"+pin["head"]);need(c["tree"]["sha"]==pin["tree"],"actual external commit tree differs")
    results={}
    for key,job_name in (("graphRun","atomic-protocol"),("ordinaryRun","validate / validate")):
        run=api("/actions/runs/"+str(pin[key]))
        verify_run_identity(pin,run,pin[key],"atomic" if key=="graphRun" else "ordinary")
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
        verify_run_identity(pin,run,rid,role)
        need(run["status"]=="completed" and run["conclusion"]=="success","native run failed/stale "+role)
        j=api("/actions/runs/"+str(rid)+"/jobs?per_page=100")
        need(j.get("total_count")==len(j["jobs"]),"native jobs truncated")
        jobs=[x for x in j["jobs"] if x["name"]==job_name]
        need(len(jobs)==1 and jobs[0]["status"]=="completed" and jobs[0]["conclusion"]=="success","explicit final native gate failed "+job_name)
    return {"nativeHeadChecksValid":True,"admissionGranted":False}

def phase_binding(pin):
    return {"repository":pin["repository"],"pr":pin["pr"],"base":pin["base"],"head":pin["head"],"tree":pin["tree"],"sourceCandidate":pin["sourceCandidate"],"policyVersion":pin["policyVersion"],"controlDigest":digest(pin["controlBlobs"])}
def authenticate_owner_comment(pin,ref,expected,api,now):
    """Owner manually creates the immutable exact phase comment; connector must never impersonate owner.
    Ref is independent external control evidence, not arbitrary candidate input."""
    need(set(ref)=={"commentId","expectedBodySha256"} and type(ref["commentId"]) is int and ref["commentId"]>0 and hex64(ref["expectedBodySha256"]),"wrong owner record reference")
    c=api("/issues/comments/"+str(ref["commentId"]));u=c.get("user",{});o=pin["actualOwnerObserved"]
    need(c.get("id")==ref["commentId"] and c.get("issue_url")=="https://api.github.com/repos/"+pin["repository"]+"/issues/"+str(pin["pr"]) and u.get("id")==o["id"] and u.get("login")==o["login"] and u.get("type")=="User" and c.get("author_association") in ("OWNER","MEMBER"),"owner actor/PR identity mismatch")
    need(c.get("created_at")==c.get("updated_at"),"edited owner decision")
    when=time_stamp(c["created_at"]);need(when<=now and now-when<=timedelta(hours=1),"owner decision stale/future")
    body=c.get("body","")
    need(hashlib.sha256(body.encode()).hexdigest()==ref["expectedBodySha256"],"owner decision digest drift")
    parsed=json.loads(body,object_pairs_hook=unique)
    need(parsed==expected,"owner decision exact scope mismatch")
    return {"commentId":c["id"],"bodySha256":ref["expectedBodySha256"],"createdUtc":c["created_at"]}

def reviewer_precheck(pin,envelope,now):
    """One independently verified technical attestation; kernel does not invent a human reviewer."""
    authority=pin.get("reviewAuthority");need(isinstance(authority,dict),"independent reviewer trust unavailable")
    need(authority["identity"]!=pin["actualOwnerObserved"]["login"],"owner not independent technical reviewer")
    r=verify_signature(envelope,authority,"reviewer");fresh(r,now,timedelta(hours=1))
    need(r.get("binding")==phase_binding(pin) and r.get("reviewerKind")=="AI_TECHNICAL_NOT_GITHUB_HUMAN" and r.get("implementationAgent") is False and r.get("decision")=="VALIDATION_ONLY_REVIEW_PASS" and r.get("unresolvedFindings")==[],"independent validation review invalid")
    rules=r.get("effectiveRules",{});scanner=r.get("scanner",{})
    need(rules.get("ruleId")==pin["ruleId"] and rules.get("authorizedReadback") is True and rules.get("completeEffectiveReadback") is True and rules.get("readbackArtifactSha256") and hex64(rules["readbackArtifactSha256"]) and rules.get("humanApprovalRequired") is False and rules.get("ownerActorAdminVerified") is True and rules.get("requiredChecks")==["validate / validate"] and rules.get("noBypass") is True and rules.get("requirePullRequest") is True and rules.get("requireUpToDate") is True and rules.get("requireResolvedConversations") is True and rules.get("linearHistory") is True and rules.get("forcePush") is False and rules.get("delete") is False and rules.get("repositoryRulesets")==[] and rules.get("organizationRulesets")==[],"actual effective rules not verified")
    need(scanner.get("incidentId")==pin["historicalIncident"] and scanner.get("providerResolutionAuthenticated") is True and scanner.get("providerReceiptSha256") and hex64(scanner["providerReceiptSha256"]) and scanner.get("disposition")=="RESOLVED_FALSE_POSITIVE" and scanner.get("exactHeadCheck")=="success" and scanner.get("suppressionUsed") is False,"scanner unresolved")
    return r

def validation_only_phase(pin,review,owner_ref,api,now):
    """Stage A: exact no-publish validation permission only, no successful atomic required.
    External activation not wired; review mode returns evidence eligibility, never execution permission."""
    r=reviewer_precheck(pin,review,now)
    check=api("/commits/"+pin["head"]+"/check-runs?filter=latest&per_page=100")
    need(check.get("total_count")==len(check["check_runs"]),"scanner checks truncated")
    scanner=[x for x in check["check_runs"] if x.get("name")=="GitGuardian Security Checks"]
    need(len(scanner)==1 and scanner[0].get("head_sha")==pin["head"] and scanner[0].get("status")=="completed" and scanner[0].get("conclusion")=="success","live exact head scanner not green")
    expected={"schema":3,"phase":"VALIDATION_ONLY","binding":phase_binding(pin),"reviewDigest":digest(r),"authorization":"RUN_ORIGINAL_FINANCIAL_AND_PEER_NATIVE_VALIDATION_ONLY_NO_PUBLICATION"}
    owner=authenticate_owner_comment(pin,owner_ref,expected,api,now)
    return {"validationEvidenceValid":True,"phase":"VALIDATION_ONLY","ownerRecord":owner,"reviewDigest":digest(r),"executionAuthorized":False,"admissionGranted":False,"deploymentAuthorized":False}

def final_phase(pin,validation_result,review,validation_owner_ref,final_owner_ref,native_record,native_run_ids,api,now):
    """Stage B: independently authenticated successful native evidence, then separate owner final decision.
    Replays stage A rather than trusting caller-supplied eligibility. Draft never admits."""
    a=validation_only_phase(pin,review,validation_owner_ref,api,now)
    need(validation_result==a,"stage A exact evidence differs")
    need(final_owner_ref["commentId"]!=validation_owner_ref["commentId"],"phase owner decisions must differ")
    r=verify_signature(native_record,pin["reviewAuthority"],"reviewer");fresh(r,now,timedelta(hours=1))
    need(r.get("binding")==phase_binding(pin) and r.get("decision")=="FINAL_NATIVE_RAW_INDEPENDENT_REVIEW_PASS" and r.get("stageAOwnerRecord")==a["ownerRecord"] and r.get("stageAReviewDigest")==a["reviewDigest"] and r.get("nativeRunIds")==native_run_ids,"final review not bound to exact validation phase")
    need(r.get("rawReceiptManifestSha256")==pin["nativeRawReceiptManifestSha256"] and r.get("freshNativeRawArtifactDigests") and all(hex64(x) for x in r["freshNativeRawArtifactDigests"]) and r.get("allOriginalContracts") is True and r.get("actualPeerContracts") is True and r.get("noPublication") is True and r.get("unresolvedFindings")==[] and r.get("unresolvedChangeRequests")==[],"final raw contracts or review incomplete")
    final_native_required(pin,api,native_run_ids)
    expected={"schema":3,"phase":"FINAL_ADMISSION_REVIEW","binding":phase_binding(pin),"validationOwnerRecord":a["ownerRecord"],"validationReviewDigest":a["reviewDigest"],"nativeReviewDigest":digest(r),"nativeRunIds":native_run_ids,"authorization":"EXPLICIT_EXACT_HEAD_FINAL_ADMISSION_REVIEW_NO_DEPLOYMENT"}
    owner=authenticate_owner_comment(pin,final_owner_ref,expected,api,now)
    need(time_stamp(owner["createdUtc"])>=time_stamp(a["ownerRecord"]["createdUtc"]) and time_stamp(owner["createdUtc"])>=time_stamp(r["observedUtc"]),"final decision predates evidence")
    return {"finalEvidenceValid":True,"phase":"FINAL_ADMISSION_REVIEW","admissionGranted":False,"deploymentAuthorized":False}

if __name__=="__main__":
    import sys
    need(len(sys.argv)==2,"usage: external-launcher candidate-checkout")
    trusted=pathlib.Path(__file__).resolve().parent/"trusted-preview.json"
    need(sha(trusted)==TRUSTED_PREVIEW_SHA256,"external preview pin drift")
    pin=read_json(trusted)
    need(pin["status"]=="TWO_STAGE_REVIEW_ONLY_AUTHORITY_UNPROVISIONED" and pin["reviewAuthority"] is None and pin["validationOwnerAuthorization"] is None and pin["finalOwnerAuthorization"] is None and pin["admissionGranted"] is False and pin["deploymentAuthorized"] is False,"unexpected live authority in draft")
    print(json.dumps(source_identity(pathlib.Path(sys.argv[1]),pin),sort_keys=True))
    if os.environ.get("GH_TOKEN"):
        print(json.dumps(native_observation(pin,lambda path:read_api(pin,path,os.environ["GH_TOKEN"])),sort_keys=True))
    print("EXTERNAL_POLICY_ONLY_NOT_ADMITTED: independent authority trust anchors and fresh signed final proof unavailable")
