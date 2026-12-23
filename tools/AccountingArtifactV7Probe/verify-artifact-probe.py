"""Authenticates actual synthetic v4/v7 artifact archives; never financial proof."""
import hashlib,json,os,pathlib,re,sys,zipfile
EXPECTED={"runner-results/synthetic.trx","runner-results/paid-invoice-wire/synthetic.json","source-proof.json"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def validate(meta,archive,expected_id,expected_digest,run_id,head_sha,fixture):
    need(type(expected_id) is int and expected_id>0 and re.fullmatch("[a-f0-9]{64}",expected_digest),"invalid reported artifact identity")
    need(meta["id"]==expected_id and meta.get("digest")=="sha256:"+expected_digest and meta.get("expired") is False,"artifact metadata identity mismatch")
    need(meta["workflow_run"]["id"]==run_id and meta["workflow_run"]["head_sha"]==head_sha,"foreign artifact workflow source")
    need(hashlib.sha256(archive.read_bytes()).hexdigest()==expected_digest,"artifact zip digest mismatch")
    need(meta["size_in_bytes"]==archive.stat().st_size,"artifact size mismatch")
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        need(len(names)==len(set(names)),"duplicate archive entry")
        need(set(n for n in names if not n.endswith("/"))==EXPECTED,"path layout or hidden-file exclusion differs")
        need(all(not n.startswith("/") and ".." not in pathlib.PurePosixPath(n).parts for n in names),"unsafe archive paths")
        files={}
        for name in sorted(EXPECTED):
            raw=z.read(name);need(raw==(fixture/name).read_bytes(),"payload differs "+name);files[name]=hashlib.sha256(raw).hexdigest()
    return {"artifactId":expected_id,"zipSha256":expected_digest,"files":files,"size":archive.stat().st_size,"expiresAt":meta["expires_at"]}
if __name__=="__main__":
    root=pathlib.Path(sys.argv[1]);fixture=pathlib.Path(sys.argv[2]);event=json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text());head=event["pull_request"]["head"]["sha"];run=int(os.environ["GITHUB_RUN_ID"]);rows={}
    for kind in ("OLD","NEW"):
        rows[kind]=validate(json.loads((root/(kind+".json")).read_text()),root/(kind+".zip"),int(os.environ[kind+"_ID"]),os.environ[kind+"_DIGEST"],run,head,fixture)
    need(rows["OLD"]["artifactId"]!=rows["NEW"]["artifactId"],"artifact IDs reused")
    need(rows["OLD"]["files"]==rows["NEW"]["files"],"v4/v7 payload inventories differ")
    print(json.dumps({"status":"SYNTHETIC_ARTIFACT_COMPATIBILITY_ONLY_NOT_FINANCIAL_QUALIFICATION","run":run,"head":head,"baseline":rows["OLD"],"proposed":rows["NEW"],"admissionGranted":False,"deploymentAuthorized":False},sort_keys=True))
