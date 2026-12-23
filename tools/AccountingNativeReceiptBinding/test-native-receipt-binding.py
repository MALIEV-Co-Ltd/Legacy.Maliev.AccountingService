import copy, importlib.util, pathlib, tempfile, unittest, zipfile, sys
from unittest.mock import patch
sys.dont_write_bytecode=True
s=importlib.util.spec_from_file_location("binding",pathlib.Path(__file__).with_name("verify-native-receipt-binding.py"))
v=importlib.util.module_from_spec(s);s.loader.exec_module(v)
class BindingTests(unittest.TestCase):
    def setUp(self):
        self.mock=patch.multiple(v,CURRENT_HEAD="a"*40,CURRENT_RUN=999,CURRENT_WORKFLOW_ID=123,CURRENT_CONTROL_TREE="b"*40)
        self.mock.start();self.addCleanup(self.mock.stop)
        self.m={"status":"PROPOSED_NATIVE_RECEIPTS_NOT_ADMITTED","candidate":v.CANDIDATE,"tree":v.TREE,"deploymentAuthorized":False,"provider":"github-actions-authenticated","currentPeerReferences":copy.deepcopy(v.CURRENT_PEER_RECORDS),"receipts":[]}
        for i,lane in enumerate(sorted(v.EXPECTED),1):
            self.m["receipts"].append({"lane":lane,"runId":v.STAGE_RUN if not lane.startswith("current-") else 999,"head":v.STAGE_HEAD if not lane.startswith("current-") else "a"*40,"artifactId":i,"artifactName":v.NAMES[lane],"zipSha256":"a"*64})
        self.row=next(x for x in self.m["receipts"] if x["lane"]=="source")
        self.run={"id":self.row["runId"],"head_sha":self.row["head"],"event":"pull_request","repository":{"full_name":v.REPO},"head_repository":{"full_name":v.REPO},"status":"completed","conclusion":"success","run_attempt":1,"workflow_id":v.STAGE_WORKFLOW_ID,"path":v.STAGE_WORKFLOW_PATH,"head_branch":v.STAGE_BRANCH}
        self.jobs=[{"name":j,"status":"completed","conclusion":"success"} for j in ("source-gate","ordinary","historical-financial","publisher","qualification-summary-not-admission")]
        self.artifacts=[{"id":self.row["artifactId"],"name":self.row["artifactName"],"digest":"sha256:"+self.row["zipSha256"],"expired":False,"workflow_run":{"id":self.row["runId"],"head_sha":self.row["head"]}}]
    def valid(self):v.verify_metadata(self.row,self.run,self.artifacts,self.jobs)
    def test_complete(self):self.assertEqual(len(v.checked_manifest(self.m)),6);self.valid()
    def test_missing_lane(self):
        self.m["receipts"].pop()
        with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_stale_peer(self):
        next(r for r in self.m["currentPeerReferences"] if r["repository"].endswith("QuotationService"))["commit"]="fb1f8d76e9fb52c823b3900fcf5b0e52ab23b3aa"
        with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_duplicate_current_peer_record(self):
        self.m["currentPeerReferences"].append(copy.deepcopy(self.m["currentPeerReferences"][0]))
        with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_wrong_source(self):
        self.m["candidate"]="b"*40
        with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_duplicate_artifact(self):
        self.m["receipts"][0]["artifactId"]=self.m["receipts"][1]["artifactId"]
        with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_wrong_run_head(self):
        self.run["head_sha"]="b"*40
        with self.assertRaises(ValueError):self.valid()
    def test_failed_job(self):
        self.jobs[0]["conclusion"]="failure"
        with self.assertRaises(ValueError):self.valid()
    def test_missing_job(self):
        self.jobs.pop()
        with self.assertRaises(ValueError):self.valid()
    def test_artifact_digest(self):
        self.artifacts[0]["digest"]="sha256:"+"b"*64
        with self.assertRaises(ValueError):self.valid()
    def test_expired_artifact(self):
        self.artifacts[0]["expired"]=True
        with self.assertRaises(ValueError):self.valid()
    def test_foreign_repo(self):
        self.run["head_repository"]["full_name"]="other/repo"
        with self.assertRaises(ValueError):self.valid()
    def test_wrong_artifact_run(self):
        self.artifacts[0]["workflow_run"]["id"]=1
        with self.assertRaises(ValueError):self.valid()
    def test_current_run_unpinned(self):
        with patch.object(v,"CURRENT_RUN",None):
            with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_arbitrary_same_repo_current_run(self):
        for row in self.m["receipts"]:
            if row["lane"].startswith("current-"):row["runId"]=1000
        with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_arbitrary_same_repo_current_head(self):
        for row in self.m["receipts"]:
            if row["lane"].startswith("current-"):row["head"]="c"*40
        with self.assertRaises(ValueError):v.checked_manifest(self.m)
    def test_wrong_native_workflow(self):
        self.run["workflow_id"]=1
        with self.assertRaises(ValueError):self.valid()
    def test_wrong_native_workflow_path(self):
        self.run["path"]=".github/workflows/other.yml"
        with self.assertRaises(ValueError):self.valid()
    def test_dirty_candidate_checkout(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(v.subprocess,"check_output",side_effect=[v.CANDIDATE,v.TREE,"?? injected.cs"]):
                with self.assertRaises(ValueError):v.verify_clean_checkout(pathlib.Path(td).resolve(),v.CANDIDATE,v.TREE)
    def test_wrong_control_tree(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(v.subprocess,"check_output",side_effect=[v.STAGE_HEAD,"c"*40]):
                with self.assertRaises(ValueError):v.verify_clean_checkout(pathlib.Path(td).resolve(),v.STAGE_HEAD,v.STAGE_TREE)
    def source_proof(self):
        refs=[{"repository":"Legacy.Maliev.AccountingService","commit":v.CANDIDATE}]+[{"repository":"Legacy.Maliev."+k,"commit":x} for k,x in v.CURRENT_REFS.items()]
        return {"status":"EXACT_LATEST_CURRENT_PEER_SOURCE_NOT_ADMITTED","candidateSourceCommit":v.CANDIDATE,"candidateSourceTree":v.TREE,"fixtureHarnessCommit":v.FIXTURE_HEAD,"controlHead":v.CURRENT_HEAD,"manifestSha256":v.CURRENT_MANIFEST_SHA256,"actualRepositories":sorted(refs,key=lambda r:r["repository"]),"fixtureHarnessSourceInventory":copy.deepcopy(v.FIXTURE_INVENTORY),"exactSourceCheckCount":21,"packageOverlayCount":17,"securityBackportCount":1,"productionAcceptance":False}
    def test_exact_current_source_proof(self):
        v.verify_current_source(self.source_proof())
    def test_fabricated_current_fixture_identity(self):
        p=self.source_proof();p["fixtureHarnessSourceInventory"][0]["blob"]="c"*40
        with self.assertRaises(ValueError):v.verify_current_source(p)
    def test_stale_actual_current_peer(self):
        p=self.source_proof();p["actualRepositories"][-2]["commit"]="c"*40
        with self.assertRaises(ValueError):v.verify_current_source(p)
    def test_wrong_current_source_manifest(self):
        p=self.source_proof();p["manifestSha256"]="c"*64
        with self.assertRaises(ValueError):v.verify_current_source(p)
    def test_actual_peer_main_advances(self):
        with patch.object(v,"api",return_value={"object":{"sha":"c"*40}}):
            with self.assertRaises(ValueError):v.require_latest_peers("fixture")
    def test_quotation_main_ci_not_green(self):
        def response(path,token,repo=v.REPO):
            if path.startswith("/git/ref/"):return {"object":{"sha":v.CURRENT_REFS[repo.split(".")[-1]]}}
            return {"head_sha":v.CURRENT_REFS["QuotationService"],"event":"push","head_branch":"main","path":".github/workflows/ci-main.yml","status":"in_progress","conclusion":None}
        with patch.object(v,"api",side_effect=response):
            with self.assertRaises(ValueError):v.require_latest_peers("fixture")
    def test_changed_native_attempt(self):
        self.run["run_attempt"]=2
        with self.assertRaises(ValueError):self.valid()
    def test_unreviewed_receipt_manifest_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"manifest.json";p.write_text("{}")
            with self.assertRaises(ValueError):v.load_exact_receipt_manifest(p)
    def test_zip_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"bad.zip"
            with zipfile.ZipFile(p,"w") as z:z.writestr("../outside","bad")
            with self.assertRaises(ValueError):v.safe_unzip(p,pathlib.Path(td)/"extract")
if __name__=="__main__":unittest.main(verbosity=2)
