"""Private proposal: diagnostics ONLY. Does not import, call or grant the native gate."""
import hashlib
import json
import os
import pathlib
import re
import sys
import subprocess
import urllib.error
import urllib.request

REPO = "MALIEV-Co-Ltd/Legacy.Maliev.AccountingService"
RID = 1301261058
OWNER = 18647332
LOGIN = "natthapolvanasrivilai"
BASE = "codex/accounting-runner-diagnostic-base-v1"
SIBLING_BASE = "codex/accounting-runner-diagnostic-sibling-base-v1"
HEAD = "codex/accounting-runner-diagnostic-head-v1"
MAIN = "04780ec77eb451a1fa103dc7488d1cdc1435c51d"
WORKFLOW = ".github/workflows/accounting-runner-readonly-diagnostic-v1.yml"
OLD_WORKFLOW = ".github/workflows/accounting-security-preregistration-v1.yml"
CANDIDATE = "696d633693441b551a1de480bb07cf71c85cf8ae"
TEMPLATE = "2a6880a6938feabe6a99936fc119d15e61826292"
ACTIVATED = "3b1d690e76ca06d395692c426d1c28511923b335"
OLD_MERGE = "06ab896f06ba83a980843b96c94fb2a0f47bc41c"
C_TREE = "2013c07b00b9d8965ccc8e4f12d62f05d3b26ad5"
T_TREE = "9cb091334b8487a2b3f07de6ba33796866221ab3"
A_TREE = "6cb70bd661cf5dea9263861d61faf4c4321d04ea"
HIST_RUN = 51714980774
HIST_WORKFLOW = 467583442
STATUS_CODES = frozenset((400,401,403,404,405,408,409,410,422,429,500,502,503,504))
READ_CODES = frozenset(("READ_OK","READ_REDIRECT_DENIED","READ_PAGINATED","READ_TOO_LARGE",
                        "READ_JSON_INVALID","READ_NETWORK_ERROR","READ_TIMEOUT","READ_UNEXPECTED",
                        "READ_HTTP_OTHER","READ_STATUS_OTHER")) | frozenset("READ_HTTP_"+str(x) for x in STATUS_CODES)
RESULT_CODES = READ_CODES | {"MATCH","MISMATCH","SHAPE_INVALID","NOT_TESTED"}
LABELS = frozenset(("OWNER_EVENT_GATE","GATE_ACTION","GATE_PR_NUMBER_DRAFT","GATE_REPOSITORIES","GATE_OWNER","GATE_REFS","GATE_CONTEXT","GATE_DEPLOY_OFF","DIAGNOSTIC_ONLY","CTX_WORKFLOW_REF","CTX_MERGE_SHA",
    "CTX_WORKFLOW_SHA","CTX_RUN_PR_ASSOCIATION","CTX_SIBLING_ASSOCIATION","CTX_RUN_ACTOR","CTX_RUN_REPO","CTX_WORKFLOW_REGISTRY",
    "OWN_PR","OWN_SIBLING_PR","OWN_RUN","OWN_WORKFLOW","OWN_MERGE","OWN_HEAD_TREE","CTX_CHECKOUT_HEAD","CTX_LOCAL_PARENT","CTX_LOCAL_TREE","OLD_MAIN","OLD_PR129","OLD_PR130","OLD_PR131",
    "OLD_REVIEW129","OLD_REVIEW130","OLD_REVIEW131","OLD_COMMENTS129","OLD_COMMENTS131",
    "OLD_CANDIDATE_TREE","OLD_TEMPLATE_TREE","OLD_ACTIVATED_TREE","OLD_MERGE_TREE",
    "OLD_CANDIDATE_SCAN","OLD_TEMPLATE_SCAN","OLD_ACTIVATED_SCAN","OLD_RUN","OLD_WORKFLOW"))
def emit(label, code):
    # Never print inputs, raw values, URLs, exceptions, headers, credentials, or payloads.
    if type(label) is not str or label not in LABELS or type(code) is not str or code not in RESULT_CODES:
        print("DIAGNOSTIC_ONLY READ_UNEXPECTED")
        return False
    print(label+" "+code)
    return code == "MATCH"

def strict(raw):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError()
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=unique)

def pos(v):
    return type(v) is int and v>0

def sha(v):
    return type(v) is str and re.fullmatch("[0-9a-f]{40}",v) is not None

def repo(v):
    return type(v) is dict and v.get("id")==RID and v.get("full_name")==REPO

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise RedirectRefused()
class RedirectRefused(Exception):
    pass

def allowed_path(path):
    # Only fixed historical endpoints or the strictly validated diagnostic event IDs/SHA.
    if type(path) is not str:return False
    return any(re.fullmatch(x,path) for x in (
        r"/git/ref/heads/main",r"/pulls/[1-9][0-9]{0,11}",r"/pulls/[1-9][0-9]{0,11}/reviews\?per_page=100",
        r"/issues/[1-9][0-9]{0,11}/comments\?per_page=100",r"/git/commits/[0-9a-f]{40}",
        r"/commits/[0-9a-f]{40}/check-runs\?filter=latest&per_page=100",
        r"/actions/runs/[1-9][0-9]{0,14}",r"/actions/workflows/[1-9][0-9]{0,14}"))

class ReadAPI:
    def __init__(self, token, opener=None):
        self.token=token
        self.opener=opener if opener is not None else urllib.request.build_opener(NoRedirect())
    def get(self,path):
        if not allowed_path(path) or type(self.token) is not str or not self.token:
            return ("READ_UNEXPECTED",None)
        try:
            request=urllib.request.Request("https://api.github.com/repos/"+REPO+path,
              headers={"Authorization":"Bearer "+self.token,"Accept":"application/vnd.github+json",
                       "X-GitHub-Api-Version":"2022-11-28"},method="GET")
            with self.opener.open(request,timeout=20) as response:
                if response.status!=200:return ("READ_STATUS_OTHER",None)
                if response.headers.get("Link") and 'rel="next"' in response.headers["Link"]:
                    return ("READ_PAGINATED",None)
                raw=response.read(2_000_001)
                if len(raw)>2_000_000:return ("READ_TOO_LARGE",None)
                try:return ("READ_OK",strict(raw))
                except (ValueError,UnicodeError):return ("READ_JSON_INVALID",None)
        except RedirectRefused:return ("READ_REDIRECT_DENIED",None)
        except urllib.error.HTTPError as e:
            return ("READ_HTTP_"+str(e.code) if type(e.code) is int and e.code in STATUS_CODES else "READ_HTTP_OTHER",None)
        except TimeoutError:return ("READ_TIMEOUT",None)
        except urllib.error.URLError:return ("READ_NETWORK_ERROR",None)
        except Exception:return ("READ_UNEXPECTED",None)

def safe_match(predicate,value):
    try:return "MATCH" if predicate(value) is True else "MISMATCH"
    except Exception:return "SHAPE_INVALID"

def gate_checks(event,ctx):
    # Fixed categories only; owner gate still requires every original condition.
    def check(label,fn):
        try:return (label,fn() is True)
        except Exception:return (label,False)
    return (
      check("GATE_ACTION",lambda:event["action"]=="ready_for_review"),
      check("GATE_PR_NUMBER_DRAFT",lambda:pos(event["number"]) and event["pull_request"]["number"]==event["number"] and event["pull_request"]["draft"] is False),
      check("GATE_REPOSITORIES",lambda:repo(event["repository"]) and repo(event["pull_request"]["head"]["repo"]) and repo(event["pull_request"]["base"]["repo"])),
      check("GATE_OWNER",lambda:event["sender"]["id"]==OWNER and event["sender"]["login"]==LOGIN and ctx["GITHUB_ACTOR_ID"]==str(OWNER)),
      check("GATE_REFS",lambda:event["pull_request"]["head"]["ref"]==HEAD and event["pull_request"]["base"]["ref"]==BASE and event["pull_request"]["base"]["sha"]==MAIN and sha(event["pull_request"]["head"]["sha"])),
      check("GATE_CONTEXT",lambda:ctx["GITHUB_EVENT_NAME"]=="pull_request" and ctx["GITHUB_REPOSITORY_ID"]==str(RID) and ctx["GITHUB_REPOSITORY"]==REPO and ctx["GITHUB_RUN_ATTEMPT"]=="1" and re.fullmatch("[1-9][0-9]{0,14}",ctx["GITHUB_RUN_ID"]) is not None),
      check("GATE_DEPLOY_OFF",lambda:ctx["LEGACY_DEPLOY_ENABLED"]=="false"),
    )
def owner_gate(event,ctx):
    return all(ok for _,ok in gate_checks(event,ctx))

def historical_pr(n, head, base, draft, href, bref):
    return lambda v: (v["number"]==n and v["state"]=="open" and v["merged"] is False and
        v["draft"] is draft and repo(v["head"]["repo"]) and repo(v["base"]["repo"]) and
        (v["head"]["sha"],v["base"]["sha"],v["head"]["ref"],v["base"]["ref"])==(head,base,href,bref))
def tree_matches(tree):
    return lambda v:v["tree"]["sha"]==tree
def scan_matches(head,check):
    def predicate(v):
        entries=v["check_runs"];matching=[z for z in entries if z["app"]["id"]==46505 and z["app"]["slug"]=="gitguardian" and z["name"]=="GitGuardian Security Checks"]
        return v["total_count"]==len(entries) and len(entries)<100 and len(matching)==1 and (matching[0]["head_sha"],matching[0]["id"],matching[0]["status"],matching[0]["conclusion"])==(head,check,"completed","success")
    return predicate
def comment_matches(cid,digest,phase):
    def predicate(v):
        if type(v) is not list or len(v)>=100:return False
        found=[x for x in v if x["user"]["id"]==OWNER and phase in x["body"]]
        if len(found)!=1:return False
        x=found[0]
        return x["id"]==cid and x["user"]["login"]==LOGIN and x["user"]["type"]=="User" and x["author_association"] in ("OWNER","MEMBER") and x["created_at"]==x["updated_at"] and hashlib.sha256(x["body"].encode()).hexdigest()==digest
    return predicate
def review_matches(v):
    if type(v) is not list or len(v)>=100:return False
    latest={}
    for z in v:
        if z["state"] in ("CHANGES_REQUESTED","APPROVED","DISMISSED"):latest[z["user"]["id"]]=z["state"]
    return "CHANGES_REQUESTED" not in latest.values()

def historical_probes():
    return (
      ("OLD_MAIN","/git/ref/heads/main",lambda v:v["object"]["sha"]==MAIN),
      ("OLD_PR129","/pulls/129",historical_pr(129,CANDIDATE,MAIN,True,"codex/accounting-preregistration-source-rearm-v2","codex/accounting-preregistration-review-base-rearm-v2")),
      ("OLD_PR130","/pulls/130",historical_pr(130,ACTIVATED,CANDIDATE,True,"codex/accounting-preregistration-controller-rearm-v2","codex/accounting-preregistration-scanner-base-rearm-v2")),
      ("OLD_PR131","/pulls/131",historical_pr(131,ACTIVATED,CANDIDATE,False,"codex/accounting-preregistration-controller-rearm-v2","codex/accounting-preregistration-control-base-rearm-v2")),
      ("OLD_REVIEW129","/pulls/129/reviews?per_page=100",review_matches),
      ("OLD_REVIEW130","/pulls/130/reviews?per_page=100",review_matches),
      ("OLD_REVIEW131","/pulls/131/reviews?per_page=100",review_matches),
      ("OLD_COMMENTS129","/issues/129/comments?per_page=100",comment_matches(8053936356,"c86e949d7cf9657bd90371b7b68c9481532247b11a7c62977ba13074701b54a0","PREREGISTRATION_ACTIVATION_SOURCE_ONLY")),
      ("OLD_COMMENTS131","/issues/131/comments?per_page=100",comment_matches(8054157254,"c27511234c381c640060e0ef0bb5cc2c99e4ec3574c9b7405ed3bf87f63c6d17","PREREGISTRATION_READY_FOR_REVIEW_NATIVE_ONLY")),
      ("OLD_CANDIDATE_TREE","/git/commits/"+CANDIDATE,tree_matches(C_TREE)),
      ("OLD_TEMPLATE_TREE","/git/commits/"+TEMPLATE,tree_matches(T_TREE)),
      ("OLD_ACTIVATED_TREE","/git/commits/"+ACTIVATED,tree_matches(A_TREE)),
      ("OLD_MERGE_TREE","/git/commits/"+OLD_MERGE,lambda v:v["tree"]["sha"]==A_TREE and [x["sha"] for x in v["parents"]]==[CANDIDATE,ACTIVATED]),
      ("OLD_CANDIDATE_SCAN","/commits/"+CANDIDATE+"/check-runs?filter=latest&per_page=100",scan_matches(CANDIDATE,159854323798)),
      ("OLD_TEMPLATE_SCAN","/commits/"+TEMPLATE+"/check-runs?filter=latest&per_page=100",scan_matches(TEMPLATE,159857641833)),
      ("OLD_ACTIVATED_SCAN","/commits/"+ACTIVATED+"/check-runs?filter=latest&per_page=100",scan_matches(ACTIVATED,159861952380)),
      ("OLD_RUN","/actions/runs/"+str(HIST_RUN),lambda v:v["id"]==HIST_RUN and v["workflow_id"]==HIST_WORKFLOW and v["path"]==OLD_WORKFLOW and v["head_sha"]==ACTIVATED and v["event"]=="pull_request" and v["run_attempt"]==1 and v["actor"]["id"]==OWNER and v["triggering_actor"]["id"]==OWNER and v["conclusion"]=="failure" and len([x for x in v["pull_requests"] if x["number"]==131 and x["head"]["sha"]==ACTIVATED and x["base"]["sha"]==CANDIDATE])==1),
      ("OLD_WORKFLOW","/actions/workflows/"+str(HIST_WORKFLOW),lambda v:v["id"]==HIST_WORKFLOW and v["path"]==OLD_WORKFLOW and v["state"]=="active"),
    )

def local_git(*args):
    # Fixed commands only, no shell, no remote or credential access.
    return subprocess.check_output(["git",*args],stderr=subprocess.DEVNULL,timeout=10).decode().strip()

def run(event,ctx,api,git=local_git):
    for label,passed in gate_checks(event,ctx):
        emit(label,"MATCH" if passed else "MISMATCH")
    if not owner_gate(event,ctx):
        emit("OWNER_EVENT_GATE","MISMATCH")
        return 1
    emit("OWNER_EVENT_GATE","MATCH")
    ok=True
    def probe(label,path,predicate):
        nonlocal ok
        status,value=api.get(path)
        code=safe_match(predicate,value) if status=="READ_OK" else status
        # If unavailable, diagnostic fails, never grants any permission.
        ok=emit(label,code) and ok
        return value if status=="READ_OK" else None
    def compare(label,predicate,obj):
        nonlocal ok
        ok=emit(label,safe_match(predicate,obj)) and ok
    n=event["number"];head=event["pull_request"]["head"]["sha"]
    rid=int(ctx["GITHUB_RUN_ID"])
    compare("CTX_CHECKOUT_HEAD",lambda _:git("rev-parse","HEAD")==head,None)
    compare("CTX_LOCAL_PARENT",lambda _:git("show","-s","--format=%P","HEAD")==MAIN,None)
    compare("CTX_WORKFLOW_REF",lambda x:x.get("GITHUB_WORKFLOW_REF")==REPO+"/"+WORKFLOW+"@refs/pull/"+str(n)+"/merge",ctx)
    compare("CTX_WORKFLOW_SHA",lambda x:sha(x.get("GITHUB_WORKFLOW_SHA")) and x.get("GITHUB_WORKFLOW_SHA")==x.get("GITHUB_SHA"),ctx)
    pr=probe("OWN_PR","/pulls/"+str(n),historical_pr(n,head,MAIN,False,HEAD,BASE))
    compare("CTX_MERGE_SHA",lambda v:sha(ctx.get("GITHUB_SHA")) and v["merge_commit_sha"]==ctx["GITHUB_SHA"],pr)
    ownhead=probe("OWN_HEAD_TREE","/git/commits/"+head,lambda v:sha(v["tree"]["sha"]) and [x["sha"] for x in v["parents"]]==[MAIN])
    compare("CTX_LOCAL_TREE",lambda v:git("rev-parse","HEAD^{tree}")==v["tree"]["sha"],ownhead)
    if sha(ctx.get("GITHUB_SHA")):
        probe("OWN_MERGE","/git/commits/"+ctx["GITHUB_SHA"],lambda v:[x["sha"] for x in v["parents"]]==[MAIN,head] and v["tree"]["sha"]==ownhead["tree"]["sha"])
    else:
        ok=emit("OWN_MERGE","NOT_TESTED") and ok
    own=probe("OWN_RUN","/actions/runs/"+str(rid),lambda v:v["id"]==rid and v["path"]==WORKFLOW and v["head_sha"]==head and v["head_branch"]==HEAD and v["event"]=="pull_request" and v["run_attempt"]==1)
    compare("CTX_RUN_ACTOR",lambda v:v["actor"]["id"]==OWNER and v["triggering_actor"]["id"]==OWNER,own)
    compare("CTX_RUN_REPO",lambda v:repo(v["repository"]),own)
    compare("CTX_RUN_PR_ASSOCIATION",lambda v:len([x for x in v["pull_requests"] if x["number"]==n and x["head"]["sha"]==head and x["base"]["sha"]==MAIN])==1,own)
    # A second inert draft with the same head/base commit but distinct sibling base
    # can reproduce original shared-head attribution without another owner action.
    try:
        siblings=[x for x in own["pull_requests"] if x["number"]!=n and x["head"]["sha"]==head and x["base"]["sha"]==MAIN and x["base"]["ref"]==SIBLING_BASE]
        if len(siblings)==1 and pos(siblings[0]["number"]):
            emit("CTX_SIBLING_ASSOCIATION","MATCH")
            sibling_id=siblings[0]["number"]
            probe("OWN_SIBLING_PR","/pulls/"+str(sibling_id),historical_pr(sibling_id,head,MAIN,True,HEAD,SIBLING_BASE))
        elif len(siblings)==0:
            emit("CTX_SIBLING_ASSOCIATION","NOT_TESTED")
            emit("OWN_SIBLING_PR","NOT_TESTED")
        else:
            ok=emit("CTX_SIBLING_ASSOCIATION","MISMATCH") and ok
            emit("OWN_SIBLING_PR","NOT_TESTED")
    except Exception:
        ok=emit("CTX_SIBLING_ASSOCIATION","SHAPE_INVALID") and ok
        emit("OWN_SIBLING_PR","NOT_TESTED")
    if type(own) is dict and pos(own.get("workflow_id")):
        wid=own["workflow_id"]
        probe("OWN_WORKFLOW","/actions/workflows/"+str(wid),lambda v:v["id"]==wid and v["path"]==WORKFLOW and v["state"]=="active")
        compare("CTX_WORKFLOW_REGISTRY",lambda v:pos(v.get("workflow_id")),own)
    else:
        ok=emit("OWN_WORKFLOW","NOT_TESTED") and ok
        ok=emit("CTX_WORKFLOW_REGISTRY","NOT_TESTED") and ok
    for label,path,predicate in historical_probes():
        probe(label,path,predicate)
    emit("DIAGNOSTIC_ONLY","MATCH" if ok else "MISMATCH")
    return 0 if ok else 1

def main():
    try:
        path=os.environ.get("GITHUB_EVENT_PATH")
        if not path:
            emit("DIAGNOSTIC_ONLY","READ_UNEXPECTED")
            return 1
        with pathlib.Path(path).open("rb") as source:
            raw=source.read(2_000_001)
        if len(raw)>2_000_000:
            emit("DIAGNOSTIC_ONLY","READ_TOO_LARGE")
            return 1
        event=strict(raw)
        return run(event,os.environ,ReadAPI(os.environ.get("GH_TOKEN")))
    except Exception:
        emit("DIAGNOSTIC_ONLY","READ_UNEXPECTED")
        return 1

if __name__=="__main__":
    sys.exit(main())
