"""Proposed strict historical/successor routing selector. No self-approval or publication authority."""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.request

REPO="MALIEV-Co-Ltd/Legacy.Maliev.AccountingService"
CANDIDATE="2c7d2fe512a34b11151f1337313ab2529e7c8ca0"
CANDIDATE_TREE="b81253cfa7e3f1d6ea9ce21da48e6790c15eb1ea"
HISTORICAL="6c668ea8a16cbc14ba92d5a17f9fe04d85826eed"
ENVELOPE_SHA="5749d9d1f131cb75a2e8d26ef3a060babafdf5441c9d73f3106d09e8b4a8ac70"
HISTORICAL_WORKFLOW_SHA="1d7b77adc5d44e8ff5dec1509a90330a34066b405ab9d56069a99b67ae92b7d0"
HISTORICAL_GUARD_SHA="975e54b2d6e538733ee839bba08abb7640ba052ec9ab3ca11889859eed7c28b4"
HISTORICAL_MANIFEST_SHA="848ad5cedbbe8d9a323b9bbbf5f98d5d25c1591b846707bd9715478f56668c3f"
CONTROL_DIR="tools/AccountingSuccessorGraph"
ALLOWED_MODIFIED={".github/workflows/atomic-protocol-validation.yml"}
ALLOWED_ADDED={CONTROL_DIR+"/"+p for p in ("graph-envelope.json","select-atomic-graph.py","test-select-atomic-graph.py","historical-atomic-protocol-validation.yml","INTEGRATION-REVIEW.md","sole-owner-policy.json","sole-owner-policy.py","test-sole-owner-policy.py")}
INCIDENT=43959665
SOLE_OWNER_POLICY_SHA='6ff2c8dad5bc5df6c86c82a5fbd1ca3a6c530aea1a162f1bf250854f46d58b6d'

def need(ok,label):
    if not ok:raise ValueError(label)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],text=True)
def tree(root):
    result={}
    for item in git(root,"ls-tree","-rz","HEAD").split("\0"):
        if item:
            meta,path=item.split("\t",1);need(path not in result,"duplicate tree path");result[path]=meta
    return result
def clean(root,allowed=()):
    for item in git(root,"status","--porcelain","-z","--untracked-files=all","--ignored=matching").split("\0"):
        if item:
            need(item[:2] in ("??","!!"),"tracked source drift")
            name=item[3:].rstrip("/")
            need(any(name==a or name.startswith(a+"/") for a in allowed),"foreign input "+name)
    for a in allowed:
        p=root/a
        need(p.is_dir() and not p.is_symlink() and p.resolve()==p,"noncanonical isolated checkout")
def load_envelope(path):
    need(sha(path)==ENVELOPE_SHA,"graph envelope digest mismatch")
    m=json.loads(path.read_text())
    need(m["schema"]==1 and m["status"]=="PROPOSED_NOT_ADMITTED" and m["sourceCandidate"]=={"commit":CANDIDATE,"tree":CANDIDATE_TREE},"unexpected successor proposal")
    need(set(m["allowedIntegrationModified"])==ALLOWED_MODIFIED and set(m["allowedIntegrationAdded"])==ALLOWED_ADDED,"unknown integration delta")
    p=m["policy"]
    need(p["independentExactHeadHumanGitHubReviewRequired"] is True and p["historicalGuardUnchanged"] is True and p["oldWorkflowArchivedByteExact"] is True and p["deploymentAuthorized"] is False and p["productionIAMOrderAccepted"] is False and p["alternateReviewPolicyAuthorized"] is False and p["securityIncident"]==INCIDENT,"policy drift")
    return m

def require_delta(candidate,integration):
    need(len(candidate)==353,"exact candidate inventory")
    need(set(integration)-set(candidate)==ALLOWED_ADDED and not set(candidate)-set(integration),"unknown integration file additions/removals")
    need({p for p in candidate if candidate[p]!=integration[p]}==ALLOWED_MODIFIED,"unknown modified integration source")
    need(all(integration[p].startswith("100644 blob ") for p in ALLOWED_ADDED|ALLOWED_MODIFIED),"integration mode/type drift")

def require_original_evidence(root):
    need(sha(root/"scripts/verify_atomic_producer_inputs.py")==HISTORICAL_GUARD_SHA,"original guard drift")
    need(sha(root/"tools/CommerceAtomicProtocol.Tests/public-graph.json")==HISTORICAL_MANIFEST_SHA,"original graph drift")
    need(sha(root/CONTROL_DIR/"historical-atomic-protocol-validation.yml")==HISTORICAL_WORKFLOW_SHA,"archived historical workflow drift")

def api(path,token,repo=REPO):
    need(repo==REPO or repo.startswith("MALIEV-Co-Ltd/Legacy.Maliev."),"invalid repository")
    req=urllib.request.Request("https://api.github.com/repos/"+repo+path,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    with urllib.request.urlopen(req,timeout=20) as response:return json.load(response)
def pages(path,token):
    result=[];sep="&" if "?" in path else "?"
    for page in range(1,11):
        rows=api(f"{path}{sep}per_page=100&page={page}",token)
        need(isinstance(rows,list) and len(rows)<=100,"invalid review pagination")
        result.extend(rows)
        if len(rows)<100:return result
    raise ValueError("truncated review list")

def verify_reviews(pr,reviews,reviewed_head,merged=False):
    need(pr["base"]["ref"]=="main" and pr["base"]["repo"]["full_name"]==REPO and pr["head"]["repo"]["full_name"]==REPO,"not a same-repo main-target PR")
    need(pr["head"]["sha"]==reviewed_head and re.fullmatch(r"[0-9a-f]{40}",reviewed_head),"wrong reviewed head")
    if merged:need(pr["state"]=="closed" and pr.get("merged") is True,"not merged")
    else:need(pr["state"]=="open" and pr.get("draft") is False,"not final reviewable PR")
    author=pr["user"]["login"].casefold();latest={};ids=set()
    for row in reviews:
        i=row["id"];need(type(i) is int and i>0 and i not in ids,"ambiguous review IDs");ids.add(i)
        login=row["user"]["login"].casefold()
        if row["state"] not in ("APPROVED","CHANGES_REQUESTED","DISMISSED"):continue
        if login not in latest or latest[login]["id"]<i:latest[login]=row
    authorized=lambda r:r["user"]["login"].casefold()!=author and r.get("author_association") in ("MEMBER","OWNER","COLLABORATOR")
    need(not any(authorized(r) and r["state"]=="CHANGES_REQUESTED" for r in latest.values()),"unresolved independent change request")
    exact=[r for r in latest.values() if authorized(r) and r["user"].get("type")=="User" and r["state"]=="APPROVED" and r["commit_id"]==reviewed_head]
    need(exact,"independent exact-head human review missing")
    return [r["id"] for r in exact]

def require_owner_disposition(record,token):
    # No owner record has been supplied. A future separately reviewed envelope
    # must pin an authenticated immutable comment with explicit owner authorization;
    # no inference from a scanner pass or technical agent assessment.
    need(isinstance(record,dict),"owner security incident disposition required; not supplied")
    fields={"incidentId","commentId","expectedBodySha256","expectedAuthor","disposition"}
    need(set(record)==fields and record["incidentId"]==INCIDENT and record["disposition"]=="OWNER_AUTHORIZED_FALSE_POSITIVE_DISPOSITION" and type(record["commentId"]) is int and record["commentId"]>0,"invalid owner disposition record")
    need(re.fullmatch(r"[0-9a-f]{64}",record["expectedBodySha256"]),"invalid owner comment digest")
    c=api("/issues/comments/"+str(record["commentId"]),token)
    body=c.get("body","")
    need(c.get("id")==record["commentId"] and c.get("author_association")=="OWNER" and c.get("user",{}).get("type")=="User" and c.get("user",{}).get("login")==record["expectedAuthor"],"owner record identity mismatch")
    need(c.get("created_at")==c.get("updated_at") and hashlib.sha256(body.encode()).hexdigest()==record["expectedBodySha256"],"owner decision mutable or wrong body")
    need("GitGuardian incident 43959665" in body and "OWNER_AUTHORIZED_FALSE_POSITIVE_DISPOSITION" in body,"owner scope not explicit")

def enforce_draft_policy_route(root,event,event_name,token):
    if event_name not in ('pull_request','pull_request_review'): return
    number=event.get('pull_request',{}).get('number')
    need(type(number) is int and number>0,'missing authenticated PR number')
    pr=api('/pulls/'+str(number),token)
    if not pr.get('draft'): return # existing independent human route retained
    location=root/CONTROL_DIR/'sole-owner-policy.py'
    spec=importlib.util.spec_from_file_location('sole_owner_proposal',location)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    m=module.read_policy(root/CONTROL_DIR/'sole-owner-policy.json',SOLE_OWNER_POLICY_SHA)
    module.verify_proposal_event(pr,git(root,'rev-parse','HEAD').strip(),git(root,'rev-parse','HEAD^{tree}').strip(),m)

def identify_review(root,event,event_name,token):
    head=git(root,"rev-parse","HEAD").strip();tree_sha=git(root,"rev-parse","HEAD^{tree}").strip()
    if event_name in ("pull_request","pull_request_review"):
        actual=event.get("pull_request",{})
        number=actual.get("number");need(type(number) is int and number>0,"missing authenticated PR number")
        pr=api("/pulls/"+str(number),token)
        need(pr["head"]["sha"]==head,"checked-out source not reviewed PR head")
        ids=verify_reviews(pr,pages(f"/pulls/{number}/reviews",token),head)
        return head,ids
    need(event_name in ("push","workflow_dispatch") and os.environ.get("GITHUB_REF")=="refs/heads/main","successor only on reviewed main-target or exact admitted main merge")
    rows=api("/commits/"+head+"/pulls",token)
    need(isinstance(rows,list),"malformed associated PR list")
    matches=[]
    for row in rows:
        pr=api("/pulls/"+str(row["number"]),token)
        if pr.get("merged") and pr.get("merge_commit_sha")==head and pr.get("base",{}).get("ref")=="main":matches.append(pr)
    need(len(matches)==1,"unique reviewed merged PR missing")
    pr=matches[0];reviewed=pr["head"]["sha"]
    reviewed_tree=api("/git/commits/"+reviewed,token)["tree"]["sha"]
    need(reviewed_tree==tree_sha,"main tree differs from approved head")
    ids=verify_reviews(pr,pages(f"/pulls/{pr['number']}/reviews",token),reviewed,merged=True)
    return reviewed,ids

def verify_live_prerequisites(reviewed,manifest,token):
    checks=api("/commits/"+reviewed+"/check-runs?filter=latest&per_page=100",token)
    gg=[x for x in checks.get("check_runs",[]) if x.get("name")=="GitGuardian Security Checks"]
    need(len(gg)==1 and gg[0].get("status")=="completed" and gg[0].get("conclusion")=="success" and gg[0].get("head_sha")==reviewed,"exact reviewed head security check not green")
    require_owner_disposition(manifest["policy"]["ownerDispositionRecord"],token)
    for row in manifest["currentPeerReferences"]:
        repo="MALIEV-Co-Ltd/"+row["repository"]
        need(api("/git/ref/heads/main",token,repo).get("object",{}).get("sha")==row["commit"],"current peer changed")
    proof=manifest["nativeProofRuns"][-1]
    run=api("/actions/runs/"+str(proof["runId"]),token)
    need(run.get("head_sha")==proof["controlCommit"] and run.get("status")=="completed" and run.get("conclusion")=="success","final authenticated receipt replay not successful")
    artifacts=api("/actions/runs/"+str(proof["runId"])+"/artifacts",token).get("artifacts",[])
    found=[a for a in artifacts if a.get("id")==proof["artifactId"]]
    need(len(found)==1 and found[0].get("digest")=="sha256:"+proof["artifactSha256"] and found[0].get("expired") is False,"final native replay artifact not exact")

def route(root,candidate,historical,manifest_file,event,event_name,token):
    m=load_envelope(manifest_file)
    clean(root,(".qualified-candidate",".reviewed-historical"))
    clean(candidate); clean(historical)
    need(git(historical,"rev-parse","HEAD").strip()==HISTORICAL,"historical producer checkout wrong")
    require_original_evidence(root)
    guard=root/"scripts/verify_atomic_producer_inputs.py"
    result=subprocess.run([sys.executable,"-B",str(guard),str(historical)],cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if result.returncode==0:
        return {"route":"historical","admissionGranted":False,"deploymentAuthorized":False}
    need("Current production/build inputs differ from the reviewed producer" in result.stderr,"original guard failed unexpectedly")
    need(git(candidate,"rev-parse","HEAD").strip()==CANDIDATE and git(candidate,"rev-parse","HEAD^{tree}").strip()==CANDIDATE_TREE,"wrong immutable qualified candidate")
    require_delta(tree(candidate),tree(root))
    need(bool(token),"authenticated review required")
    enforce_draft_policy_route(root,event,event_name,token)
    reviewed,ids=identify_review(root,event,event_name,token)
    verify_live_prerequisites(reviewed,m,token)
    # This is only permission to execute exact successor qualification lanes,
    # not acceptance of real IAM/Order, production publication or deployment.
    return {"route":"successor","reviewedHead":reviewed,"reviewIds":ids,"sourceCandidate":CANDIDATE,"admissionGranted":False,"deploymentAuthorized":False}

if __name__=="__main__":
    need(len(sys.argv)==5,"usage: current candidate historical envelope")
    args=[pathlib.Path(p).resolve() for p in sys.argv[1:]]
    event=json.load(open(os.environ["GITHUB_EVENT_PATH"]))
    result=route(*args,event,os.environ["GITHUB_EVENT_NAME"],os.environ.get("GH_TOKEN"))
    # Only write output after all required checks.
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:f.write("graph="+result["route"]+"\n")
    print(json.dumps(result,sort_keys=True))
