"""Isolated diagnostic-only draft probe. A staging actor is NOT personal owner approval."""
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPO="MALIEV-Co-Ltd/Legacy.Maliev.AccountingService"
RID=1301261058
STAGING_ACTOR=18647332
OWNER=18647332
LOGIN="natthapolvanasrivilai"
MAIN="04780ec77eb451a1fa103dc7488d1cdc1435c51d"
BASE="codex/accounting-owner-role-probe-base-v1"
HEAD="codex/accounting-owner-role-probe-head-v1"
WORKFLOW=".github/workflows/accounting-owner-role-readonly-probe-v1.yml"
SOURCE="tools/AccountingOwnerRoleProbeV1/probe.py"
ROLE_PATH="/collaborators/natthapolvanasrivilai/permission"
STATUS=frozenset((400,401,403,404,405,408,409,410,422,429,500,502,503,504))
READ=frozenset(("READ_OK","READ_REDIRECT_DENIED","READ_PAGINATED","READ_TOO_LARGE","READ_JSON_INVALID","READ_NETWORK_ERROR","READ_TIMEOUT","READ_UNEXPECTED","READ_HTTP_OTHER","READ_STATUS_OTHER"))|frozenset("READ_HTTP_"+str(x) for x in STATUS)
RESULT=READ|{"MATCH","MISMATCH","SHAPE_INVALID","NOT_TESTED"}
LABELS=frozenset(("DRAFT_EVENT_GATE","LOCAL_SOURCE","CURRENT_PR","CURRENT_RUN","CURRENT_WORKFLOW","CURRENT_MERGE",
    "CTX_WORKFLOW_REF","OWNER_ROLE_ENDPOINT","ROLE_PERMISSION_ADMIN","ROLE_ROLE_NAME_ADMIN",
    "ROLE_USER_ID","ROLE_USER_LOGIN","ROLE_USER_TYPE","DIAGNOSTIC_ONLY"))
def emit(label,code):
    if type(label)is not str or label not in LABELS or type(code)is not str or code not in RESULT:
        print("DIAGNOSTIC_ONLY READ_UNEXPECTED")
        return False
    print(label+" "+code)
    return code=="MATCH"
def strict(raw):
    def unique(pairs):
        obj={}
        for key,value in pairs:
            if key in obj:raise ValueError()
            obj[key]=value
        return obj
    return json.loads(raw,object_pairs_hook=unique)
def pos(v):return type(v)is int and v>0
def sha(v):return type(v)is str and re.fullmatch("[0-9a-f]{40}",v) is not None
def repo(v):return type(v)is dict and v.get("id")==RID and v.get("full_name")==REPO
class RedirectRefused(Exception):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):raise RedirectRefused()
def allowed(path):
    return type(path)is str and (path==ROLE_PATH or any(re.fullmatch(p,path) for p in
       (r"/pulls/[1-9][0-9]{0,11}",r"/actions/runs/[1-9][0-9]{0,14}",
        r"/actions/workflows/[1-9][0-9]{0,14}",r"/git/commits/[0-9a-f]{40}")))
class ReadAPI:
    def __init__(self,token,opener=None):
        self.token=token;self.opener=opener if opener is not None else urllib.request.build_opener(NoRedirect())
    def get(self,path):
        if not allowed(path) or type(self.token)is not str or not self.token:return "READ_UNEXPECTED",None
        try:
            request=urllib.request.Request("https://api.github.com/repos/"+REPO+path,
              headers={"Authorization":"Bearer "+self.token,"Accept":"application/vnd.github+json",
                       "X-GitHub-Api-Version":"2022-11-28"},method="GET")
            with self.opener.open(request,timeout=20) as response:
                if response.status!=200:return "READ_STATUS_OTHER",None
                if response.headers.get("Link") and 'rel="next"' in response.headers["Link"]:return "READ_PAGINATED",None
                raw=response.read(2_000_001)
                if len(raw)>2_000_000:return "READ_TOO_LARGE",None
                try:return "READ_OK",strict(raw)
                except (ValueError,UnicodeError):return "READ_JSON_INVALID",None
        except RedirectRefused:return "READ_REDIRECT_DENIED",None
        except urllib.error.HTTPError as e:
            return ("READ_HTTP_"+str(e.code) if type(e.code)is int and e.code in STATUS else "READ_HTTP_OTHER"),None
        except TimeoutError:return "READ_TIMEOUT",None
        except urllib.error.URLError:return "READ_NETWORK_ERROR",None
        except Exception:return "READ_UNEXPECTED",None
def match(pred,v):
    try:return "MATCH" if pred(v) is True else "MISMATCH"
    except Exception:return "SHAPE_INVALID"
def event_gate(event,ctx):
    try:
        pr=event["pull_request"];n=event["number"];sender=event["sender"]
        return (event["action"]=="opened" and pos(n) and pr["number"]==n and pr["draft"] is True
          and repo(event["repository"]) and repo(pr["head"]["repo"]) and repo(pr["base"]["repo"])
          and sender["id"]==STAGING_ACTOR and sender["login"]==LOGIN and sender["type"]=="User" and pr["head"]["ref"]==HEAD and pr["base"]["ref"]==BASE
          and pr["base"]["sha"]==MAIN and sha(pr["head"]["sha"])
          and ctx["GITHUB_EVENT_NAME"]=="pull_request" and ctx["GITHUB_REPOSITORY_ID"]==str(RID)
          and ctx["GITHUB_REPOSITORY"]==REPO and ctx["GITHUB_ACTOR_ID"]==str(STAGING_ACTOR)
          and ctx["GITHUB_RUN_ATTEMPT"]=="1" and ctx["LEGACY_DEPLOY_ENABLED"]=="false"
          and re.fullmatch("[1-9][0-9]{0,14}",ctx["GITHUB_RUN_ID"]) is not None)
    except Exception:return False
def local_git(*args):
    return subprocess.check_output(["git",*args],stderr=subprocess.DEVNULL,timeout=10).decode().strip()
def run(event,ctx,api,git=local_git):
    if not event_gate(event,ctx):
        emit("DRAFT_EVENT_GATE","MISMATCH");return 1
    emit("DRAFT_EVENT_GATE","MATCH")
    n=event["number"];head=event["pull_request"]["head"]["sha"];rid=int(ctx["GITHUB_RUN_ID"])
    # Check local exact immutable source shape before any API calls.
    try:
        delta=git("diff","--name-status",MAIN,"HEAD").splitlines()
        localtree=git("rev-parse","HEAD^{tree}")
        source_ok=(git("rev-parse","HEAD")==head and git("show","-s","--format=%P","HEAD")==MAIN
           and sha(localtree) and delta==["A\t"+WORKFLOW,"A\t"+SOURCE]
           and git("ls-tree","HEAD","--",WORKFLOW).split()[0]=="100644"
           and git("ls-tree","HEAD","--",SOURCE).split()[0]=="100644")
    except Exception:source_ok=False
    if not emit("LOCAL_SOURCE","MATCH" if source_ok else "MISMATCH"):return 1
    def probe(label,path,predicate):
        status,value=api.get(path)
        code=match(predicate,value) if status=="READ_OK" else status
        return emit(label,code),value
    ok,pr=probe("CURRENT_PR","/pulls/"+str(n),lambda v:v["number"]==n and v["draft"] is True and v["state"]=="open" and v["merged"] is False and repo(v["head"]["repo"]) and repo(v["base"]["repo"]) and (v["head"]["sha"],v["base"]["sha"],v["head"]["ref"],v["base"]["ref"])==(head,MAIN,HEAD,BASE))
    if not ok:return 1
    ok,run=probe("CURRENT_RUN","/actions/runs/"+str(rid),lambda v:v["id"]==rid and v["event"]=="pull_request" and v["run_attempt"]==1 and v["path"]==WORKFLOW and v["head_sha"]==head and v["head_branch"]==HEAD and repo(v["repository"]) and v["actor"]["id"]==STAGING_ACTOR and v["actor"]["login"]==LOGIN and v["triggering_actor"]["id"]==STAGING_ACTOR and v["triggering_actor"]["login"]==LOGIN and len([x for x in v["pull_requests"] if x["number"]==n and x["head"]["sha"]==head and x["base"]["sha"]==MAIN])==1)
    if not ok:return 1
    wid=run.get("workflow_id")
    if not pos(wid):emit("CURRENT_WORKFLOW","SHAPE_INVALID");return 1
    ok,_=probe("CURRENT_WORKFLOW","/actions/workflows/"+str(wid),lambda v:v["id"]==wid and v["path"]==WORKFLOW and v["state"]=="active")
    if not ok:return 1
    merge=ctx.get("GITHUB_SHA")
    if not sha(merge) or pr.get("merge_commit_sha")!=merge:emit("CURRENT_MERGE","MISMATCH");return 1
    ok,_=probe("CURRENT_MERGE","/git/commits/"+merge,lambda v:v["tree"]["sha"]==localtree and [x["sha"] for x in v["parents"]]==[MAIN,head])
    if not ok:return 1
    if not emit("CTX_WORKFLOW_REF","MATCH" if ctx.get("GITHUB_WORKFLOW_REF")==REPO+"/"+WORKFLOW+"@refs/pull/"+str(n)+"/merge" else "MISMATCH"):return 1
    # Only diagnostic target. This read does not confer, output or imply authorization.
    status,value=api.get(ROLE_PATH)
    if status!="READ_OK":emit("OWNER_ROLE_ENDPOINT",status);return 1
    if type(value)is not dict or type(value.get("user"))is not dict:emit("OWNER_ROLE_ENDPOINT","SHAPE_INVALID");return 1
    emit("OWNER_ROLE_ENDPOINT","MATCH")
    fields=(
       ("ROLE_PERMISSION_ADMIN",value.get("permission")=="admin"),
       ("ROLE_ROLE_NAME_ADMIN",value.get("role_name")=="admin"),
       ("ROLE_USER_ID",value["user"].get("id")==OWNER),
       ("ROLE_USER_LOGIN",value["user"].get("login")==LOGIN),
       ("ROLE_USER_TYPE",value["user"].get("type")=="User"))
    for label,passed in fields:emit(label,"MATCH" if passed else "MISMATCH")
    passed=all(flag for _,flag in fields)
    emit("DIAGNOSTIC_ONLY","MATCH" if passed else "MISMATCH")
    return 0 if passed else 1
def main():
    try:
        path=os.environ.get("GITHUB_EVENT_PATH")
        if not path:emit("DIAGNOSTIC_ONLY","READ_UNEXPECTED");return 1
        with pathlib.Path(path).open("rb") as source:raw=source.read(2_000_001)
        if len(raw)>2_000_000:emit("DIAGNOSTIC_ONLY","READ_TOO_LARGE");return 1
        return run(strict(raw),os.environ,ReadAPI(os.environ.get("GH_TOKEN")))
    except Exception:
        emit("DIAGNOSTIC_ONLY","READ_UNEXPECTED")
        return 1
if __name__=="__main__":sys.exit(main())
