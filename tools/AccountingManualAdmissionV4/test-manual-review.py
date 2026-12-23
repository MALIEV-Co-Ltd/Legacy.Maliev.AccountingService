import copy,hashlib,importlib.util,json,pathlib,unittest
from datetime import datetime,timezone
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("m",HERE/"manual-review.py");m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
pin=m.parse((HERE/"trusted-preview.json").read_text());now=datetime(2026,12,23,7,30,tzinfo=timezone.utc)
class Test(unittest.TestCase):
    def setUp(self):
        self.p=copy.deepcopy(pin);self.a=m.stage_a_comment(self.p,"a"*64,"b"*64)
        self.c={"id":100,"issue_url":"https://api.github.com/repos/"+self.p["repository"]+"/issues/"+str(self.p["pr"]),"user":{"id":self.p["actualOwnerObserved"]["id"],"login":self.p["actualOwnerObserved"]["login"],"type":"User"},"author_association":"MEMBER","created_at":"2026-12-23T07:20:00Z","updated_at":"2026-12-23T07:20:00Z","body":json.dumps(self.a)}
    def test_actual_draft_denies(self):self.assertFalse(m.draft_denial(self.p)["admissionGranted"])
    def test_numeric_actor_comment_never_consent(self):
        r=m.inspect_manual_comment(self.p,lambda p:self.c,100,self.a,now);self.assertTrue(r["identityVerified"]);self.assertFalse(r["chatConsentVerified"]);self.assertFalse(r["executionAuthorized"])
    def test_owner_comment_mutations(self):
        for change in ("actor","pr","time","body","future"):
            c=copy.deepcopy(self.c)
            if change=="actor":c["user"]["id"]=1
            if change=="pr":c["issue_url"]+="0"
            if change=="time":c["updated_at"]="2026-12-23T07:21:00Z"
            if change=="body":c["body"]=json.dumps({**self.a,"decision":"admit"})
            if change=="future":c["created_at"]=c["updated_at"]="2026-12-23T07:31:00Z"
            with self.subTest(change=change),self.assertRaises(ValueError):m.inspect_manual_comment(self.p,lambda p:c,100,self.a,now)
    def test_packet_integrity_not_authority(self):
        b=b'{"approved":true}';r=m.inspect_packet(b,hashlib.sha256(b).hexdigest());self.assertTrue(r["approved"]);self.assertFalse(m.draft_denial(self.p)["admissionGranted"])
        with self.assertRaises(ValueError):m.inspect_packet(b,"a"*64)
    def test_caller_authority_flags_denied(self):
        for k in ("rootReviewEvidence","ownerChatConfirmation","scannerDisposition","validationOwnerAuthorization","finalOwnerAuthorization","admissionGranted","deploymentAuthorized"):
            p=copy.deepcopy(self.p);p[k]=True
            with self.subTest(k=k),self.assertRaises(ValueError):m.draft_denial(p)
    def test_stage_a_no_atomic_status_dependency(self):
        self.assertNotIn("nativeEvidence",self.a);self.assertEqual(self.a["phase"],"VALIDATION_ONLY")
    def fake_run(self,role,rid,conclusion="success"):
        w=self.p["workflowPins"][role]
        return {"id":rid,"head_sha":self.p["head"],"event":"pull_request","workflow_id":w["id"],"path":w["path"],"run_attempt":w["attempt"],"head_branch":self.p["headBranch"],"repository":{"full_name":self.p["repository"]},"head_repository":{"full_name":self.p["repository"]},"status":"completed","conclusion":conclusion}
    def test_exact_native_metadata(self):
        r=self.fake_run("atomic",2);w=self.p["workflowPins"]["atomic"]
        jobs={"total_count":1,"jobs":[{"name":w["job"],"id":2,"status":"completed","conclusion":"success"}]}
        self.assertEqual(m.verify_run(self.p,lambda path:jobs if "/jobs?" in path else r,2,"atomic","success")["conclusion"],"success")
        for key in ("workflow_id","path","run_attempt","head_branch","head_sha","repository","head_repository","conclusion"):
            x=copy.deepcopy(r);x[key]=None
            with self.subTest(key=key),self.assertRaises(ValueError):m.verify_run(self.p,lambda path:jobs if "/jobs?" in path else x,2,"atomic","success")
    def test_final_comment_binds_native_and_scanner(self):
        native={"rawArtifactManifestSha256":"c"*64}
        for role,id in (("ordinary",1),("atomic",2)):
            w=self.p["workflowPins"][role];native[role]={"runId":id,"jobId":id+10,"workflowId":w["id"],"workflowPath":w["path"],"attempt":w["attempt"],"conclusion":"success"}
        a={"commentId":100,"bodySha256":"d"*64};b=m.stage_b_comment(self.p,a,"e"*64,"f"*64,native,"0"*64)
        self.assertEqual(b["nativeEvidence"],native);self.assertEqual(b["stageAOwnerRecord"],a);self.assertEqual(b["scannerDispositionDigest"],"0"*64)
        x=copy.deepcopy(native);x["atomic"]["conclusion"]="failure"
        with self.assertRaises(ValueError):m.stage_b_comment(self.p,a,"e"*64,"f"*64,x,"0"*64)
    def test_duplicate_json_denied(self):
        with self.assertRaises(ValueError):m.parse('{"x":1,"x":2}')
if __name__=="__main__":unittest.main(verbosity=2)
