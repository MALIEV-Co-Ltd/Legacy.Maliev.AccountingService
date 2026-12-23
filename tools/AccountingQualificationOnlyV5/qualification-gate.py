"""Review-only qualification dispatcher; no production or final admission.
V5 workflow contains real original native lanes but this immutable draft refuses execution."""
import hashlib,json,os,pathlib,re,sys,urllib.request
from datetime import datetime,timezone,timedelta
PIN_SHA='486d6ade75b178affa394a9dd35022b49cc682509cfdcfc1de8acdc4d97ecf91'

def need(ok,msg):
    if not ok:raise ValueError(msg)
def unique(items):
    d={}
    for k,v in items:
        need(k not in d,"duplicate input key");d[k]=v
    return d
def canonical(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def hex64(v):return isinstance(v,str) and re.fullmatch("[0-9a-f]{64}",v) is not None
def exact_scope(pin):
    return {"repository":pin["repository"],"pr":pin["pr"],"head":pin["head"],"tree":pin["tree"],"base":pin["base"],"sourceCandidate":pin["sourceCandidate"],"sourceTree":pin["sourceTree"],"controlManifestDigest":digest(pin["controlBlobs"]),"nativeControlPins":pin["nativeControlPins"],"peerMainPins":pin["peerMainPins"]}
def future_receipt_preflight(pin,receipt,observed):
    """Pure synthetic tested validation of reviewed future receipt shape, not authority.
    Root separately verifies actual private owner conversation/independent review/provider evidence and
    creates reviewed external control; never pass arbitrary caller receipt as authorization."""
    need(isinstance(receipt,dict) and set(receipt)=={"scope","phase","ownerCommentId","ownerCommentDigest","ownerChatConfirmationDigest","independentReviewDigest","privatePacketDigest","freshRulesReceiptDigest","scannerProviderDispositionDigest"},"qualification receipt incomplete")
    need(receipt["scope"]==exact_scope(pin) and receipt["phase"]=="VALIDATION_ONLY","qualification scope/phase mismatch")
    need(type(receipt["ownerCommentId"]) is int and receipt["ownerCommentId"]>0 and all(hex64(receipt[k]) for k in ("ownerCommentDigest","ownerChatConfirmationDigest","independentReviewDigest","privatePacketDigest","freshRulesReceiptDigest","scannerProviderDispositionDigest")),"invalid review receipt identifiers")
    need(observed.get("exactOwnerCommentId")==receipt["ownerCommentId"] and observed.get("exactOwnerCommentDigest")==receipt["ownerCommentDigest"] and observed.get("head")==pin["head"] and observed.get("tree")==pin["tree"],"observed owner/source evidence differs")
    need(observed.get("peerMainPins")==pin["peerMainPins"] and observed.get("exactScannerGreen") is True and observed.get("providerIncidentResolved")==pin["historicalIncident"] and observed.get("nativeOriginalGatesPreserved") is True,"peer/scanner/original gate precondition mismatch")
    # This result only states a synthetic preflight shape is coherent. No executable grant.
    return {"receiptShapeValid":True,"executionAuthorized":False,"admissionGranted":False,"deploymentAuthorized":False}
def draft_gate(pin,event):
    need(pin["status"]=="QUALIFICATION_LANE_REVIEW_ONLY" and pin.get("executionAuthorized") is False and pin.get("admissionGranted") is False and pin.get("deploymentAuthorized") is False,"unexpected draft authority")
    need(event in ("pull_request","workflow_dispatch"),"unexpected event")
    need(all(pin.get(k) is None for k in ("qualificationActivation","ownerStageA","rootManualEvidence","scannerIncidentResolution")),"draft activation records forbidden")
    raise ValueError("QUALIFICATION_ONLY_NOT_AUTHORIZED: owner Stage A, independently verified root review, fresh rules and scanner incident resolution absent")
def future_dispatch_gate(pin,event,ref,get,now):
    """Future independently reviewed immutable activation path. Not reachable with current sealed pin.
    Private conversation and provider incident/rules authenticity are manually verified by root before
    sealing new external control; no dispatch input can substitute evidence. API readback is additional.
    This function approves only executing original validation bodies, never admission/deployment."""
    need(pin["status"]=="QUALIFICATION_ONLY_ACTIVATION_EXTERNALLY_REVIEWED" and pin.get("executionAuthorized") is False and pin.get("admissionGranted") is False and pin.get("deploymentAuthorized") is False,"activation manifest not reviewed")
    need(event=="workflow_dispatch" and ref==pin.get("approvedDispatchRef") and ref.startswith("refs/heads/codex/") and ref!="refs/heads/main","not isolated manually dispatched controller")
    a=pin["qualificationActivation"];root=pin["rootManualEvidence"];incident=pin["scannerIncidentResolution"];owner=pin["ownerStageA"]
    need(isinstance(a,dict) and a.get("decision")=="ROOT_VERIFIED_OWNER_STAGE_A_VALIDATION_ONLY" and isinstance(root,dict) and isinstance(incident,dict) and isinstance(owner,dict),"external reviewed activation evidence absent")
    r=a["receipt"];need(root=={"ownerChatConfirmationDigest":r["ownerChatConfirmationDigest"],"independentReviewDigest":r["independentReviewDigest"],"privatePacketDigest":r["privatePacketDigest"],"freshRulesReceiptDigest":r["freshRulesReceiptDigest"],"status":"ROOT_INDEPENDENTLY_VERIFIED_PRIVATE_AUTHENTICATED_RECORDS"},"root manual review evidence mismatch")
    need(incident=={"incidentId":pin["historicalIncident"],"providerDispositionDigest":r["scannerProviderDispositionDigest"],"status":"PROVIDER_AUTHENTICATED_RESOLVED_NO_SUPPRESSION"},"scanner provider resolution absent")
    p=get(pin["repository"],"/pulls/"+str(pin["pr"]));c=get(pin["repository"],"/git/commits/"+pin["head"])
    need(p["base"]["ref"]=="main" and p["base"]["sha"]==pin["base"] and p["head"]["sha"]==pin["head"] and p["head"]["repo"]["full_name"]==p["base"]["repo"]["full_name"]==pin["repository"] and p["state"]=="open" and c["tree"]["sha"]==pin["tree"],"actual candidate PR/source drift")
    co=get(pin["repository"],"/issues/comments/"+str(r["ownerCommentId"]));user=co.get("user",{});o=pin["actualOwnerObserved"];body=co.get("body","")
    need(co.get("id")==r["ownerCommentId"] and co.get("issue_url")=="https://api.github.com/repos/"+pin["repository"]+"/issues/"+str(pin["pr"]) and user.get("id")==o["id"] and user.get("login")==o["login"] and user.get("type")=="User" and co.get("author_association") in ("OWNER","MEMBER") and co["created_at"]==co["updated_at"],"actual owner record differs")
    created=datetime.fromisoformat(co["created_at"].replace("Z","+00:00"));need(created<=now and now-created<=timedelta(hours=1),"owner record stale/future")
    owner_body=json.loads(body,object_pairs_hook=unique)
    v4binding={"repository":pin["repository"],"pr":pin["pr"],"base":pin["base"],"head":pin["head"],"tree":pin["tree"],"sourceCandidate":pin["sourceCandidate"],"policyVersion":pin["policyVersion"],"controlManifestDigest":digest(pin["controlBlobs"])}
    expected={"schema":4,"phase":"VALIDATION_ONLY","binding":v4binding,"privatePacketSha256":r["privatePacketDigest"],"independentReviewDigest":r["independentReviewDigest"],"decision":"AUTHORIZE_EXACT_NATIVE_VALIDATION_ONLY_NO_PUBLISH_NO_DEPLOY"}
    need(owner_body==expected and owner=={"commentId":r["ownerCommentId"],"bodySha256":r["ownerCommentDigest"]} and hashlib.sha256(body.encode()).hexdigest()==r["ownerCommentDigest"],"owner exact Stage A body/digest mismatch")
    for peer in pin["peerMainPins"]:
        need(get(peer["repository"],"/git/ref/heads/main")["object"]["sha"]==peer["commit"],"actual peer main changed")
    checks=get(pin["repository"],"/commits/"+pin["head"]+"/check-runs?filter=latest&per_page=100")
    need(checks.get("total_count")==len(checks["check_runs"]),"actual scanner checks truncated")
    gg=[x for x in checks["check_runs"] if x["name"]=="GitGuardian Security Checks"]
    need(len(gg)==1 and gg[0].get("head_sha")==pin["head"] and gg[0].get("status")=="completed" and gg[0].get("conclusion")=="success","actual exact scanner not green")
    observed={"exactOwnerCommentId":co["id"],"exactOwnerCommentDigest":hashlib.sha256(body.encode()).hexdigest(),"head":p["head"]["sha"],"tree":c["tree"]["sha"],"peerMainPins":pin["peerMainPins"],"exactScannerGreen":True,"providerIncidentResolved":incident["incidentId"],"nativeOriginalGatesPreserved":True}
    future_receipt_preflight(pin,r,observed)
    return {"status":"VALIDATION_ONLY_EXECUTION_ELIGIBLE","executionAuthorized":True,"admissionGranted":False,"deploymentAuthorized":False}
def github_api(repository,path,token):
    need(repository.startswith("MALIEV-Co-Ltd/Legacy.Maliev.") and path.startswith("/"),"unexpected API scope")
    req=urllib.request.Request("https://api.github.com/repos/"+repository+path,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    with urllib.request.urlopen(req,timeout=20) as response:return json.load(response)

if __name__=="__main__":
    pinfile=pathlib.Path(__file__).resolve().parent/"qualification-pin.json"
    need(hashlib.sha256(pinfile.read_bytes()).hexdigest()==PIN_SHA,"external qualification pin drift")
    pin=json.loads(pinfile.read_text(),object_pairs_hook=unique)
    if pin["status"]=="QUALIFICATION_LANE_REVIEW_ONLY":draft_gate(pin,os.environ["GITHUB_EVENT_NAME"])
    else:
        token=os.environ.get("GH_TOKEN");need(bool(token),"authenticated live gate required")
        print(json.dumps(future_dispatch_gate(pin,os.environ["GITHUB_EVENT_NAME"],os.environ["GITHUB_REF"],lambda repo,path:github_api(repo,path,token),datetime.now(timezone.utc)),sort_keys=True))
