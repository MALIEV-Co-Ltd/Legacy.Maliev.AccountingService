"""Fail-closed exact source qualification; never admits, publishes or changes a producer."""
import hashlib
import json
import pathlib
import subprocess
import sys
import fnmatch

MANIFEST_SHA256 = "796d666a127d04d4652f56ce56a3a45085ad9908d6e6097a4a8eeca2698b26a9"
CANDIDATE = "2c7d2fe512a34b11151f1337313ab2529e7c8ca0"
CANDIDATE_TREE = "b81253cfa7e3f1d6ea9ce21da48e6790c15eb1ea"
BASE = "04780ec77eb451a1fa103dc7488d1cdc1435c51d"
HISTORICAL = "6c668ea8a16cbc14ba92d5a17f9fe04d85826eed"
PROJECTS = ("Legacy.Maliev.AccountingService.Api", "Legacy.Maliev.AccountingService.Application",
            "Legacy.Maliev.AccountingService.Data", "Legacy.Maliev.AccountingService.Domain")
ROOT_PATTERNS = ("directory.build.*", "directory.packages.*", "global.json", "nuget.config", "*.slnx")

def need(ok, message):
    if not ok:
        raise ValueError(message)

def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args]).decode()

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canonical_sha(root,path):
    # Git's checkout filters can render CRLF for tracked PowerShell files.
    # Tree identity and clean worktree are independently required; evidence
    # hashes are computed from the exact canonical Git blob, not text conversion.
    b=subprocess.check_output(["git","-C",str(root),"show","HEAD:"+path])
    return hashlib.sha256(b).hexdigest()

def tree(path):
    out={}
    for item in git(path,"ls-tree","-r","-z","HEAD").split("\0"):
        if item:
            meta,name=item.split("\t",1)
            need(name not in out,"duplicate tree entry")
            out[name]=meta
    return out

def checked_paths(rows):
    out={}
    for row in rows:
        k=row["path"]
        need(k and k not in out and not k.startswith("/") and ".." not in pathlib.PurePosixPath(k).parts,"ambiguous path")
        out[k]=row
    return out

def protected(path):
    return any(path.startswith(x+"/") for x in PROJECTS) or ("/" not in path and any(fnmatch.fnmatchcase(path.lower(),p) for p in ROOT_PATTERNS))

def compare(old,new,manifest):
    need(len(old)==len(new)==353 and set(old)==set(new),"source tree file inventory")
    changed=checked_paths(manifest["exactChangedFiles"])
    actual={p for p in old if old[p]!=new[p]}
    need(len(actual)==38 and set(changed)==actual,"exact 38 changed paths")
    for p,row in changed.items():
        need(old[p].startswith("100644 blob ") and new[p]=="100644 blob "+row["newGitBlob"],"exact changed blob/mode "+p)
    old_p={p:v for p,v in old.items() if protected(p)}
    new_p={p:v for p,v in new.items() if protected(p)}
    need(len(old_p)==len(new_p)==122,"protected input inventory")
    differences=[{"path":p,"old":old_p[p],"candidate":new_p[p]} for p in sorted(old_p) if old_p[p]!=new_p[p]]
    policy=manifest["protectedProducer"]
    need(differences==policy["changedInputs"],"exact seven protected transformations")
    same={p:old_p[p] for p in old_p if old_p[p]==new_p[p]}
    need(len(same)==115 and hashlib.sha256(json.dumps(same,separators=(",",":"),sort_keys=True).encode()).hexdigest()==policy["unchangedInputsSha256"],"protected unchanged digest")

def check_worktree(path, allowed_roots=()):
    need(not path.is_symlink() and path.resolve()==path,"noncanonical checkout")
    permitted=tuple(x.rstrip("/") for x in allowed_roots)
    for item in git(path,"status","--porcelain","-z","--untracked-files=all","--ignored=matching").split("\0"):
        if not item:continue
        need(item[:2] in ("??","!!"),"tracked checkout modified")
        name=item[3:].rstrip("/")
        need(any(name==allowed or name.startswith(allowed+"/") for allowed in permitted),"unknown untracked or ignored input: "+name)
    for name in permitted:
        p=path/name
        need(p.is_dir() and not p.is_symlink() and p.resolve()==p,"noncanonical control checkout")

def verify(root,baseline,historical,manifest_file):
    need(sha(manifest_file)==MANIFEST_SHA256,"manifest SHA256 mismatch")
    m=json.loads(manifest_file.read_text())
    need(m["status"]=="PROPOSED_NOT_ADMITTED" and m["candidateSourceCommit"]==CANDIDATE and m["candidateSourceTree"]==CANDIDATE_TREE and not m["independentReview"]["approved"] and not m["deploymentAuthorized"] and not m["productionAcceptance"],"proposal not admitted")
    for p,expected in ((root,CANDIDATE),(baseline,BASE),(historical,HISTORICAL)):
        need(git(p,"rev-parse","HEAD").strip()==expected,"wrong checkout identity")
        need(not git(p,"diff","HEAD","--name-only").strip(),"tracked checkout modified")
    need(git(root,"rev-parse","HEAD^{tree}").strip()==CANDIDATE_TREE,"candidate tree mismatch")
    check_worktree(root,(".successor-control",".historical-guard-root",".reviewed-atomic-producer"))
    check_worktree(baseline)
    check_worktree(historical)
    old=tree(baseline);new=tree(root);compare(old,new,m)
    old_p={p:v for p,v in old.items() if protected(p)}
    historical_p={p:v for p,v in tree(historical).items() if protected(p)}
    need(old_p==historical_p,"original historical producer drift")
    for row in m["exactChangedFiles"]:
        p=row["path"]
        need(canonical_sha(baseline,p)==row["oldSha256"] and canonical_sha(root,p)==row["newSha256"],"working bytes mismatch "+p)
    immutable=checked_paths(m["protectedProducer"]["immutableFiles"])
    need(len(immutable)==15,"immutable historical evidence count")
    for p,row in immutable.items():
        need(sha(root/p)==row["sha256"] and sha(baseline/p)==row["sha256"],"immutable original evidence "+p)
    guard=baseline/"scripts/verify_atomic_producer_inputs.py"
    subprocess.run([sys.executable,"-B",str(guard),str(historical.resolve())],cwd=baseline,check=True)
    # The original strict guard must still reject the new exact source. Do not change
    # it or substitute this proposal's digest for the original reviewed producer.
    denied=subprocess.run([sys.executable,"-B",str(root/"scripts/verify_atomic_producer_inputs.py"),str(historical.resolve())],cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    need(denied.returncode!=0 and "Current production/build inputs differ from the reviewed producer" in denied.stderr,"original guard unexpectedly admitted candidate or failed for wrong reason")
    print("EXACT_SOURCE_QUALIFIED_NOT_ADMITTED: candidate 38 paths; protected 7 differences/115 equal; original guard accepts original historical source and rejects successor; no admission.")
    return {"status":"EXACT_SOURCE_QUALIFIED_NOT_ADMITTED","candidateSourceCommit":CANDIDATE,"candidateSourceTree":CANDIDATE_TREE,"baseCommit":BASE,"historicalProducer":HISTORICAL,"changedPaths":38,"protectedDifferences":7,"protectedEqual":115,"originalGuardHistoricalPass":True,"originalGuardSuccessorDenied":True,"published":False}


def read_control(path, event):
    import re
    import subprocess
    def checked(ok):
        if not ok:
            raise ValueError("wrong exact isolated qualification checkout")
    def command(*args):
        return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()
    checked(path.is_dir() and not path.is_symlink() and path.resolve() == path)
    checked(command("rev-parse", "--show-toplevel") == str(path))
    checked(not command("status", "--porcelain", "--untracked-files=all", "--ignored=matching"))
    pr = event["pull_request"]
    base, head = pr["base"], pr["head"]
    checked(event["action"] == "synchronize" and pr["number"] == 110)
    checked(base["repo"]["full_name"] == head["repo"]["full_name"] == "MALIEV-Co-Ltd/Legacy.Maliev.AccountingService")
    checked(base["repo"]["id"] == head["repo"]["id"] == 1301261058)
    checked(base["ref"] == "codex/accounting-clean-successor-source-20261223" and base["sha"] == "2c7d2fe512a34b11151f1337313ab2529e7c8ca0")
    checked(head["ref"] == "codex/accounting-exact-successor-qualification-20261223" and head["sha"] == command("rev-parse", "HEAD"))
    checked(all(re.fullmatch("[0-9a-f]{40}", q["sha"]) for q in (base, head)))
    # cat-file retains literal parents in a depth-one checkout.
    commit = command("cat-file", "commit", "HEAD").split("\n\n", 1)[0]
    checked([x[7:] for x in commit.splitlines() if x.startswith("parent ")] == ["56b496148c651727384a08bc554c7fb0cdc28f5f"])
    return {"controlHead": head["sha"], "controlTree": command("rev-parse", "HEAD^{tree}")}

if __name__=="__main__":
    import os
    need(len(sys.argv)==6,"usage: candidate base historical manifest output")
    need(os.environ["GITHUB_EVENT_NAME"] == "pull_request", "wrong isolated event")
    event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    controls = pathlib.Path(sys.argv[1]).resolve() / ".successor-control"
    need(pathlib.Path(__file__).resolve().parents[2] == controls, "wrong control root")
    observed = read_control(controls, event)
    result=verify(*(pathlib.Path(x).resolve() for x in sys.argv[1:5]))
    need(read_control(controls, event) == observed, "isolated control changed")
    result.update(observed)
    pathlib.Path(sys.argv[5]).write_text(json.dumps(result,indent=2)+"\n")
