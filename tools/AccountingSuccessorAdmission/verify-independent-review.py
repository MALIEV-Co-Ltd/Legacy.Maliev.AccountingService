"""Final independent GitHub review precondition; no local 'approved' switch.
Qualification branches deliberately cannot satisfy this production-admission precondition.
"""
import json
import os
import re
import sys
import urllib.request

REPO="MALIEV-Co-Ltd/Legacy.Maliev.AccountingService"
CANDIDATE="2c7d2fe512a34b11151f1337313ab2529e7c8ca0"

def need(ok, message):
    if not ok:
        raise ValueError(message)

def evaluate(pr,reviews,head,candidate):
    # A future reviewed gate must independently bind the final main-target head to
    # exact candidate source, and then validate original/current native receipts.
    # This function checks review identity only and grants no deployment authority.
    need(re.fullmatch(r"[0-9a-f]{40}",head) and candidate==CANDIDATE,"wrong source identity")
    need(pr["base"]["ref"]=="main" and pr["base"]["repo"]["full_name"]==REPO,"not a main-target PR")
    need(pr["head"]["sha"]==head and pr["head"]["repo"]["full_name"]==REPO,"wrong reviewed head/repository")
    need(pr["state"]=="open" and pr.get("draft") is False,"PR not ready for final review")
    author=pr["user"]["login"].casefold()
    latest={}
    ids=set()
    for review in reviews:
        identity=review["id"]
        need(type(identity) is int and identity>0 and identity not in ids,"ambiguous review list")
        ids.add(identity)
        user=review["user"]
        login=user["login"].casefold()
        if review["state"] not in {"APPROVED","CHANGES_REQUESTED","DISMISSED"}:
            continue
        item=latest.get(login)
        if item is None or item["id"]<identity:
            latest[login]=review
    need(not any(r["state"]=="CHANGES_REQUESTED" and r["user"]["login"].casefold()!=author and r.get("author_association") in {"MEMBER","OWNER","COLLABORATOR"} for r in latest.values()),"unresolved independent change request")
    verified=[r for login,r in latest.items() if login!=author and r["state"]=="APPROVED" and r["commit_id"]==head and r["user"].get("type")=="User" and r.get("author_association") in {"MEMBER","OWNER","COLLABORATOR"}]
    need(verified,"independent exact-head approval missing")
    return {"status":"INDEPENDENT_REVIEW_PRECONDITION_ONLY","reviewIds":sorted(r["id"] for r in verified),"head":head,"sourceCandidate":candidate,"admissionGranted":False,"deploymentAuthorized":False}

def fetch_api(path,token):
    req=urllib.request.Request("https://api.github.com/repos/"+REPO+path,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
    with urllib.request.urlopen(req,timeout=20) as response:
        return json.load(response)

def main():
    need(len(sys.argv)==4 and sys.argv[1].isdigit(),"usage: PR number exact reviewed head exact source candidate")
    number=int(sys.argv[1]);head=sys.argv[2];candidate=sys.argv[3];need(number>0,"invalid PR")
    token=os.environ.get("GH_TOKEN");need(bool(token),"authenticated GitHub API token required")
    pr=fetch_api("/pulls/"+str(number),token);reviews=[]
    for page in range(1,11):
        rows=fetch_api(f"/pulls/{number}/reviews?per_page=100&page={page}",token)
        need(isinstance(rows,list) and len(rows)<=100,"malformed review response")
        reviews.extend(rows)
        if len(rows)<100:break
    else:raise ValueError("review list truncated")
    print(json.dumps(evaluate(pr,reviews,head,candidate),sort_keys=True))

if __name__=="__main__":main()
