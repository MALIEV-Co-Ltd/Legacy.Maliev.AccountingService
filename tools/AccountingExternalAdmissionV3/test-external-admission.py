import base64,copy,hashlib,importlib.util,json,pathlib,subprocess,tempfile,unittest
from datetime import datetime,timezone
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("adapter",HERE/"verify-external-admission.py");v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
pin=v.read_json(HERE/"trusted-preview.json")
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=pathlib.Path(cls.tmp.name)
        cls.synthetic=copy.deepcopy(pin);cls.synthetic["approvalAuthorities"]={}
        for role in ("owner","reviewer","rulesVerifier","scannerVerifier","nativeVerifier"):
            key=cls.root/(role+".pem")
            subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True,capture_output=True)
            pem=subprocess.check_output(["openssl","pkey","-in",str(key),"-pubout"])
            cls.synthetic["approvalAuthorities"][role]={"identity":"SYNTHETIC_TEST_"+role,"publicKeyPem":pem.decode(),"publicKeySha256":hashlib.sha256(pem).hexdigest()}
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):
        self.p=copy.deepcopy(self.synthetic);self.now=datetime(2026,12,23,7,0,tzinfo=timezone.utc)
        b={"repository":self.p["repository"],"pr":self.p["pr"],"head":self.p["head"],"tree":self.p["tree"],"base":self.p["base"],"sourceCandidate":self.p["sourceCandidate"],"policyVersion":self.p["policyVersion"],"controlDigest":v.digest(self.p["controlBlobs"])}
        self.r={role:{"role":role,"identity":a["identity"],"binding":copy.deepcopy(b),"observedUtc":"2026-12-23T06:59:00Z"} for role,a in self.p["approvalAuthorities"].items()}
        self.r["reviewer"].update(decision="INDEPENDENT_TECHNICAL_REVIEW_PASS",reviewerKind="AI_TECHNICAL_NOT_GITHUB_HUMAN",implementationAgent=False,unresolvedFindings=[])
        self.r["rulesVerifier"].update(ruleId=80256091,completeEffectiveReadback=True,humanApprovalRequired=False,requiredChecks=["validate / validate"],noBypass=True,requirePullRequest=True,requireUpToDate=True,requireResolvedConversations=True,linearHistory=True,forcePush=False,delete=False,repositoryRulesets=[],organizationRulesets=[])
        self.r["scannerVerifier"].update(incidentId=43959665,providerResolutionAuthenticated=True,disposition="RESOLVED_FALSE_POSITIVE",exactHeadCheck="success",suppressionUsed=False)
        self.r["nativeVerifier"].update(rawReceiptManifestSha256=self.p["nativeRawReceiptManifestSha256"],allNativeSourceContracts=True,ordinary="success",atomicAggregator="success",actualPeerContracts="success",noPublication=True,unresolvedChangeRequests=[])
        self.bind_owner()
    def bind_owner(self):
        self.r["owner"].update(decision="EXPLICIT_FINAL_HEAD_QUALIFICATION_APPROVED",reviewDigest=v.digest(self.r["reviewer"]),rulesDigest=v.digest(self.r["rulesVerifier"]),scannerDigest=v.digest(self.r["scannerVerifier"]))
    def signed(self):
        out={}
        for role,r in self.r.items():
            body=self.root/"body";body.write_bytes(v.canonical(r));key=self.root/(role+".pem")
            sig=subprocess.check_output(["openssl","pkeyutl","-sign","-inkey",str(key),"-rawin","-in",str(body)])
            out[role]={"record":copy.deepcopy(r),"signature":base64.b64encode(sig).decode()}
        return out
    def verify(self):return v.validate_signed_evidence(self.p,self.signed(),self.now)
    def test_synthetic_valid_evidence_never_admits(self):
        self.assertEqual(self.verify(),{"signedEvidenceValid":True,"admissionGranted":False,"deploymentAuthorized":False})
    def test_actual_anchor_unprovisioned(self):
        with self.assertRaises(ValueError):v.validate_signed_evidence(pin,{},self.now)
    def test_bad_signature(self):
        r=self.signed();r["owner"]["record"]["decision"]="changed"
        with self.assertRaises(ValueError):v.validate_signed_evidence(self.p,r,self.now)
    def test_distinct_identity_and_keys(self):
        for field in ("identity","publicKeySha256"):
            p=copy.deepcopy(self.p);p["approvalAuthorities"]["reviewer"][field]=p["approvalAuthorities"]["owner"][field]
            with self.assertRaises(ValueError):v.validate_signed_evidence(p,self.signed(),self.now)
    def test_head_tree_control_drift(self):
        for field in ("head","tree","controlDigest"):
            with self.subTest(field=field):
                old=self.r["reviewer"]["binding"][field];self.r["reviewer"]["binding"][field]="0"*40;self.bind_owner()
                with self.assertRaises(ValueError):self.verify()
                self.r["reviewer"]["binding"][field]=old
    def test_stale_and_future_evidence(self):
        for ts in ("2026-12-23T05:59:00Z","2026-12-23T07:01:00Z"):
            self.r["scannerVerifier"]["observedUtc"]=ts;self.bind_owner()
            with self.assertRaises(ValueError):self.verify()
    def test_scanner_false_positive_not_disposition(self):
        for k,val in (("providerResolutionAuthenticated",False),("disposition","LIKELY_FALSE_POSITIVE"),("suppressionUsed",True),("exactHeadCheck","failure")):
            old=self.r["scannerVerifier"][k];self.r["scannerVerifier"][k]=val;self.bind_owner()
            with self.assertRaises(ValueError):self.verify()
            self.r["scannerVerifier"][k]=old
    def test_actual_aggregator_required_even_not_branch_required(self):
        self.r["nativeVerifier"]["atomicAggregator"]="failure"
        with self.assertRaises(ValueError):self.verify()
    def test_live_rules_unknown_or_human_deny(self):
        for k,val in (("completeEffectiveReadback",False),("humanApprovalRequired",True),("noBypass",False),("requireResolvedConversations",False)):
            old=self.r["rulesVerifier"][k];self.r["rulesVerifier"][k]=val;self.bind_owner()
            with self.assertRaises(ValueError):self.verify()
            self.r["rulesVerifier"][k]=old
    def test_independent_review_blockers(self):
        for k,val in (("implementationAgent",True),("unresolvedFindings",["financial"])):
            old=self.r["reviewer"][k];self.r["reviewer"][k]=val;self.bind_owner()
            with self.assertRaises(ValueError):self.verify()
            self.r["reviewer"][k]=old
    def test_owner_binding_review_digest(self):
        self.r["reviewer"]["observedUtc"]="2026-12-23T06:58:00Z"
        with self.assertRaises(ValueError):self.verify()
    def test_final_native_authenticated_run_and_job_gates(self):
        def fake(path):
            rid=1 if "/runs/1" in path else 2
            if "/jobs?" in path:return {"total_count":1,"jobs":[{"name":"validate / validate" if rid==1 else "atomic-protocol","status":"completed","conclusion":"success"}]}
            role="ordinary" if rid==1 else "atomic";w=self.p["workflowPins"][role]
            return {"id":rid,"head_sha":self.p["head"],"event":"pull_request","status":"completed","conclusion":"success","workflow_id":w["id"],"path":w["path"],"run_attempt":w["attempt"],"head_branch":self.p["headBranch"],"repository":{"full_name":self.p["repository"]},"head_repository":{"full_name":self.p["repository"]}}
        self.assertFalse(v.final_native_required(self.p,fake,{"ordinary":1,"atomic":2})["admissionGranted"])
        for change in ("head","job","run","workflow_id","path","run_attempt","head_branch","repository","head_repository"):
            def bad(path):
                r=fake(path)
                if "/runs/2" in path:
                    if "/jobs?" in path:
                        if change=="job":r["jobs"][0]["conclusion"]="failure"
                    elif change=="head":r["head_sha"]="b"*40
                    elif change=="run":r["conclusion"]="failure"
                    elif change in r:r[change]=None
                return r
            with self.subTest(change=change),self.assertRaises(ValueError):v.final_native_required(self.p,bad,{"ordinary":1,"atomic":2})
    def two_stage_fixture(self):
        self.p["reviewAuthority"]=self.p["approvalAuthorities"]["reviewer"]
        b=v.phase_binding(self.p)
        rr={"role":"reviewer","identity":self.p["reviewAuthority"]["identity"],"binding":b,"observedUtc":"2026-12-23T06:40:00Z","reviewerKind":"AI_TECHNICAL_NOT_GITHUB_HUMAN","implementationAgent":False,"decision":"VALIDATION_ONLY_REVIEW_PASS","unresolvedFindings":[]}
        rr["effectiveRules"]={"ruleId":80256091,"authorizedReadback":True,"completeEffectiveReadback":True,"readbackArtifactSha256":"a"*64,"humanApprovalRequired":False,"ownerActorAdminVerified":True,"requiredChecks":["validate / validate"],"noBypass":True,"requirePullRequest":True,"requireUpToDate":True,"requireResolvedConversations":True,"linearHistory":True,"forcePush":False,"delete":False,"repositoryRulesets":[],"organizationRulesets":[]}
        rr["scanner"]={"incidentId":43959665,"providerResolutionAuthenticated":True,"providerReceiptSha256":"b"*64,"disposition":"RESOLVED_FALSE_POSITIVE","exactHeadCheck":"success","suppressionUsed":False}
        return rr
    def sign_reviewer(self,r):
        p=self.root/"phase";p.write_bytes(v.canonical(r));sig=subprocess.check_output(["openssl","pkeyutl","-sign","-inkey",str(self.root/"reviewer.pem"),"-rawin","-in",str(p)])
        return {"record":copy.deepcopy(r),"signature":base64.b64encode(sig).decode()}
    def owner_comment(self,id,body,ts):
        text=json.dumps(body,sort_keys=True)
        actor=self.p["actualOwnerObserved"]
        c={"id":id,"body":text,"issue_url":"https://api.github.com/repos/"+self.p["repository"]+"/issues/"+str(self.p["pr"]),"user":{"id":actor["id"],"login":actor["login"],"type":"User"},"author_association":"MEMBER","created_at":ts,"updated_at":ts}
        return {"commentId":id,"expectedBodySha256":hashlib.sha256(text.encode()).hexdigest()},c
    def scanner_check(self):return {"total_count":1,"check_runs":[{"name":"GitGuardian Security Checks","head_sha":self.p["head"],"status":"completed","conclusion":"success"}]}
    def stage_a(self):
        r=self.two_stage_fixture();rec={"schema":3,"phase":"VALIDATION_ONLY","binding":v.phase_binding(self.p),"reviewDigest":v.digest(r),"authorization":"RUN_ORIGINAL_FINANCIAL_AND_PEER_NATIVE_VALIDATION_ONLY_NO_PUBLICATION"}
        ref,c=self.owner_comment(100,rec,"2026-12-23T06:41:00Z")
        signed=self.sign_reviewer(r)
        result=v.validation_only_phase(self.p,signed,ref,lambda path:self.scanner_check() if "/check-runs" in path else c,self.now)
        return r,signed,ref,c,result
    def test_stage_A_no_atomic_success_required(self):
        _,_,_,_,a=self.stage_a()
        self.assertTrue(a["validationEvidenceValid"])
        self.assertFalse(a["executionAuthorized"]);self.assertFalse(a["admissionGranted"])
    def test_stage_A_owner_identity_and_body_mutation(self):
        _,signed,ref,c,_=self.stage_a()
        for change in ("id","edited","pr"):
            x=copy.deepcopy(c)
            if change=="id":x["user"]["id"]=999
            if change=="edited":x["updated_at"]="2026-12-23T06:42:00Z"
            if change=="pr":x["issue_url"]+="9"
            with self.assertRaises(ValueError):v.validation_only_phase(self.p,signed,ref,lambda path:self.scanner_check() if "/check-runs" in path else x,self.now)
    def test_stage_B_requires_separate_owner_native_digest_and_actual_success(self):
        r,signed,ref,c,a=self.stage_a(); ids={"ordinary":1,"atomic":2}
        nr={"role":"reviewer","identity":self.p["reviewAuthority"]["identity"],"binding":v.phase_binding(self.p),"observedUtc":"2026-12-23T06:50:00Z","decision":"FINAL_NATIVE_RAW_INDEPENDENT_REVIEW_PASS","stageAOwnerRecord":a["ownerRecord"],"stageAReviewDigest":a["reviewDigest"],"nativeRunIds":ids,"rawReceiptManifestSha256":self.p["nativeRawReceiptManifestSha256"],"freshNativeRawArtifactDigests":["a"*64],"allOriginalContracts":True,"actualPeerContracts":True,"noPublication":True,"unresolvedFindings":[],"unresolvedChangeRequests":[]}
        final={"schema":3,"phase":"FINAL_ADMISSION_REVIEW","binding":v.phase_binding(self.p),"validationOwnerRecord":a["ownerRecord"],"validationReviewDigest":a["reviewDigest"],"nativeReviewDigest":v.digest(nr),"nativeRunIds":ids,"authorization":"EXPLICIT_EXACT_HEAD_FINAL_ADMISSION_REVIEW_NO_DEPLOYMENT"}
        fref,fc=self.owner_comment(101,final,"2026-12-23T06:51:00Z")
        def fake(path,failed=False):
            if "/check-runs" in path:return self.scanner_check()
            if path.endswith("/100"):return c
            if path.endswith("/101"):return fc
            rid=1 if "/runs/1" in path else 2
            role="ordinary" if rid==1 else "atomic";w=self.p["workflowPins"][role]
            if "/jobs?" in path:return {"total_count":1,"jobs":[{"name":w["job"],"status":"completed","conclusion":"failure" if failed and rid==2 else "success"}]}
            return {"id":rid,"head_sha":self.p["head"],"event":"pull_request","status":"completed","conclusion":"success","workflow_id":w["id"],"path":w["path"],"run_attempt":w["attempt"],"head_branch":self.p["headBranch"],"repository":{"full_name":self.p["repository"]},"head_repository":{"full_name":self.p["repository"]}}
        result=v.final_phase(self.p,a,signed,ref,fref,self.sign_reviewer(nr),ids,fake,self.now)
        self.assertTrue(result["finalEvidenceValid"]);self.assertFalse(result["admissionGranted"])
        with self.assertRaises(ValueError):v.final_phase(self.p,a,signed,ref,ref,self.sign_reviewer(nr),ids,fake,self.now)
        with self.assertRaises(ValueError):v.final_phase(self.p,a,signed,ref,fref,self.sign_reviewer(nr),ids,lambda p:fake(p,True),self.now)
        nr["freshNativeRawArtifactDigests"]=["b"*64]
        with self.assertRaises(ValueError):v.final_phase(self.p,a,signed,ref,fref,self.sign_reviewer(nr),ids,fake,self.now)
    def test_missing_record_and_duplicate_key(self):
        r=self.signed();del r["nativeVerifier"]
        with self.assertRaises(ValueError):v.validate_signed_evidence(self.p,r,self.now)
        with self.assertRaises(ValueError):v.unique([("a",1),("a",2)])
if __name__=="__main__":unittest.main(verbosity=2)
