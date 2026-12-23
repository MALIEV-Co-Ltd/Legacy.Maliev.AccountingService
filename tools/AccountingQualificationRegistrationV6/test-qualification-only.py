import base64,copy,hashlib,importlib.util,json,pathlib,re,unittest
from datetime import datetime,timezone
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("g",HERE/"qualification-gate.py");g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
pin=json.loads((HERE/"qualification-pin.json").read_text())
workflow=HERE.parents[1]/".github/workflows/accounting-qualification-only-v5.yml"
if not workflow.is_file():workflow=HERE/"qualification-only-v5.yml"
actual=workflow.read_text()
class Test(unittest.TestCase):
    def test_draft_denies_actual_events(self):
        for e in ("pull_request","workflow_dispatch"):
            with self.assertRaisesRegex(ValueError,"QUALIFICATION_ONLY_NOT_AUTHORIZED"):g.draft_gate(pin,e)
    def test_authority_mutations_denied(self):
        for k in ("qualificationActivation","ownerStageA","rootManualEvidence","scannerIncidentResolution","registrationDefaultBranchReviewed","rootEffectiveConversationReceipt","executionAuthorized","admissionGranted","deploymentAuthorized"):
            p=copy.deepcopy(pin);p[k]=True
            with self.subTest(k=k),self.assertRaises(ValueError):g.draft_gate(p,"workflow_dispatch")
    def test_exact_historical_ordinary_container_bodies(self):
        source=(HERE/"stage-one-original.yml").read_text()
        stage=source.split("jobs:\n",1)[1].split("  qualification-summary-not-admission:",1)[0]
        start=stage.index("      - name: Refuse any main-target");end=stage.index("      - name: Checkout immutable clean candidate source",start)
        expected=(stage[:start]+stage[end:]).replace("  source-gate:\n","  source-gate:\n    needs: manual-qualification-gate\n",1).replace("${{ github.event.pull_request.head.sha }}",pin["nativeControlPins"]["historical"])
        self.assertIn(expected,actual)
    def test_exact_current_peer_lane_body(self):
        expected=(HERE/"current-peer-original.yml").read_text().split("jobs:\n",1)[1].replace("  current-main:\n","  current-main:\n    needs: source-gate\n",1).replace("${{ github.event.pull_request.head.sha }}",pin["nativeControlPins"]["current"])
        self.assertIn(expected,actual)
    def test_original_raw_receipt_replay(self):
        expected="  successor-receipts:"+(HERE/"graph-original.yml").read_text().split("  successor-receipts:",1)[1].split("  atomic-protocol:",1)[0]
        expected=expected.replace("    needs: graph-selection\n    if: needs.graph-selection.outputs.graph == 'successor'\n","    needs: source-gate\n")
        self.assertIn(expected,actual)
    def test_immutable_original_workflow_hashes(self):
        for name,sha in pin["originalWorkflowSha256"].items():
            self.assertEqual(hashlib.sha256((HERE/name).read_bytes()).hexdigest(),sha)
    def test_no_publishing_permissions_and_gate_dependencies(self):
        for prohibited in ("id-token: write","packages: write","contents: write","secrets: inherit","docker push","docker login","kubectl apply","gcloud auth","permissions: write-all","pull_request_target"):
            self.assertNotIn(prohibited,actual)
        self.assertIn("branches: [codex/accounting-qualification-only-v5-review-20261223]",actual)
        self.assertIn("if: github.event_name == 'workflow_dispatch'",actual)
        self.assertIn("needs: manual-qualification-gate",actual)
        self.assertEqual(actual.count("needs: source-gate"),5)
        self.assertIn("needs: [manual-qualification-gate, source-gate, ordinary, historical-financial, publisher, current-main, successor-receipts]",actual)
        self.assertIn("if any(v!='success' for v in lanes.values()):raise ValueError",actual)
    def synthetic(self):
        r={"scope":g.exact_scope(pin),"phase":"VALIDATION_ONLY","ownerCommentId":999,"ownerCommentDigest":"a"*64,"ownerChatConfirmationDigest":"b"*64,"independentReviewDigest":"c"*64,"privatePacketDigest":"d"*64,"freshRulesReceiptDigest":"e"*64,"scannerProviderDispositionDigest":"f"*64}
        o={"exactOwnerCommentId":999,"exactOwnerCommentDigest":"a"*64,"head":pin["head"],"tree":pin["tree"],"peerMainPins":pin["peerMainPins"],"exactScannerGreen":True,"providerIncidentResolved":pin["historicalIncident"],"nativeOriginalGatesPreserved":True}
        return r,o
    def test_synthetic_shape_not_authority(self):
        r,o=self.synthetic();self.assertTrue(g.future_receipt_preflight(pin,r,o)["receiptShapeValid"]);self.assertFalse(g.future_receipt_preflight(pin,r,o)["executionAuthorized"])
    def test_synthetic_missing_or_drift_denied(self):
        for k in ("ownerChatConfirmationDigest","independentReviewDigest","scannerProviderDispositionDigest","scope"):
            r,o=self.synthetic();r[k]=None
            with self.subTest(k=k),self.assertRaises(ValueError):g.future_receipt_preflight(pin,r,o)
        for k in ("providerIncidentResolved","exactScannerGreen","tree","peerMainPins","nativeOriginalGatesPreserved","exactOwnerCommentId"):
            r,o=self.synthetic();o[k]=None
            with self.subTest(k=k),self.assertRaises(ValueError):g.future_receipt_preflight(pin,r,o)
    def test_synthetic_future_dispatch_gate_has_functional_success_and_drift_denial(self):
        p=copy.deepcopy(pin);r,o=self.synthetic();p["status"]="QUALIFICATION_ONLY_ACTIVATION_EXTERNALLY_REVIEWED";p["approvedDispatchRef"]="refs/heads/codex/synthetic-review-only"
        body={"schema":4,"phase":"VALIDATION_ONLY","binding":{"repository":p["repository"],"pr":p["pr"],"base":p["base"],"head":p["head"],"tree":p["tree"],"sourceCandidate":p["sourceCandidate"],"policyVersion":p["policyVersion"],"controlManifestDigest":g.digest(p["controlBlobs"])},"privatePacketSha256":r["privatePacketDigest"],"independentReviewDigest":r["independentReviewDigest"],"decision":"AUTHORIZE_EXACT_NATIVE_VALIDATION_ONLY_NO_PUBLISH_NO_DEPLOY"}
        text=json.dumps(body);r["ownerCommentDigest"]=hashlib.sha256(text.encode()).hexdigest()
        p["qualificationActivation"]={"decision":"ROOT_VERIFIED_OWNER_STAGE_A_VALIDATION_ONLY","receipt":r}
        p["rootManualEvidence"]={k:r[k] for k in ("ownerChatConfirmationDigest","independentReviewDigest","privatePacketDigest","freshRulesReceiptDigest")};p["rootManualEvidence"]["status"]="ROOT_INDEPENDENTLY_VERIFIED_PRIVATE_AUTHENTICATED_RECORDS"
        p["scannerIncidentResolution"]={"incidentId":p["historicalIncident"],"providerDispositionDigest":r["scannerProviderDispositionDigest"],"status":"PROVIDER_AUTHENTICATED_RESOLVED_NO_SUPPRESSION"}
        p["ownerStageA"]={"commentId":r["ownerCommentId"],"bodySha256":r["ownerCommentDigest"]}
        p["registrationDefaultBranchReviewed"]={"mainCommit":p["base"],"workflowPath":".github/workflows/accounting-qualification-only-v5.yml","stubSha256":p["registrationStubSha256"],"status":"ROOT_VERIFIED_ACTUAL_DEFAULT_BRANCH_REGISTRATION"}
        p["rootEffectiveConversationReceipt"]={"status":"ROOT_VERIFIED_EFFECTIVE_RULES_AND_RESOLVED_CONVERSATIONS","mainCommit":p["base"],"head":p["head"],"receiptDigest":r["freshRulesReceiptDigest"]}
        actor={"login":p["actualOwnerObserved"]["login"],"id":str(p["actualOwnerObserved"]["id"]),"triggeringActor":p["actualOwnerObserved"]["login"],"repository":p["repository"],"attempt":"1"}
        def fake(repo,path):
            if path.startswith("/pulls/"):return {"base":{"ref":"main","sha":p["base"],"repo":{"full_name":p["repository"]}},"head":{"sha":p["head"],"repo":{"full_name":p["repository"]}},"state":"open"}
            if path.startswith("/git/commits/"):return {"tree":{"sha":p["tree"]}}
            if path.startswith("/issues/comments/"):return {"id":r["ownerCommentId"],"issue_url":"https://api.github.com/repos/"+p["repository"]+"/issues/"+str(p["pr"]),"user":{"id":p["actualOwnerObserved"]["id"],"login":p["actualOwnerObserved"]["login"],"type":"User"},"author_association":"MEMBER","created_at":"2026-12-23T08:01:00Z","updated_at":"2026-12-23T08:01:00Z","body":text}
            if path.startswith("/git/ref/"):return {"object":{"sha":p["base"] if repo==p["repository"] else next(x["commit"] for x in p["peerMainPins"] if x["repository"]==repo)}}
            if path.startswith("/contents/"):return {"encoding":"base64","content":base64.b64encode((HERE/"registration-stub.yml").read_bytes()).decode()}
            return {"total_count":1,"check_runs":[{"name":"GitGuardian Security Checks","head_sha":p["head"],"status":"completed","conclusion":"success"}]}
        now=datetime(2026,12,23,8,2,tzinfo=timezone.utc)
        x=g.future_dispatch_gate(p,"workflow_dispatch",p["approvedDispatchRef"],fake,now,actor)
        self.assertTrue(x["executionAuthorized"]);self.assertFalse(x["admissionGranted"]);self.assertFalse(x["deploymentAuthorized"])
        for mutation in ("event","ref","incident","chat","peer","head","scanner","owner","main","actor","rerun","registration","conversation","stub"):
            q=copy.deepcopy(p)
            def bad(repo,path):
                x=fake(repo,path)
                if mutation=="peer" and repo!=p["repository"] and path.startswith("/git/ref/"):x["object"]["sha"]="0"*40
                if mutation=="head" and path.startswith("/pulls/"):x["head"]["sha"]="0"*40
                if mutation=="scanner" and "/check-runs" in path:x["check_runs"][0]["conclusion"]="failure"
                if mutation=="owner" and path.startswith("/issues/comments/"):x["user"]["id"]=0
                if mutation=="main" and repo==p["repository"] and path.startswith("/git/ref/"):x["object"]["sha"]="0"*40
                if mutation=="stub" and path.startswith("/contents/"):x["content"]=base64.b64encode(b"not dormant registration").decode()
                return x
            if mutation=="incident":q["scannerIncidentResolution"]=None
            if mutation=="chat":q["rootManualEvidence"]["ownerChatConfirmationDigest"]="0"*64
            if mutation=="registration":q["registrationDefaultBranchReviewed"]=None
            if mutation=="conversation":q["rootEffectiveConversationReceipt"]=None
            act=copy.deepcopy(actor)
            if mutation=="actor":act["id"]="999"
            if mutation=="rerun":act["attempt"]="2"
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):g.future_dispatch_gate(q,"pull_request" if mutation=="event" else "workflow_dispatch","refs/heads/main" if mutation=="ref" else q["approvedDispatchRef"],bad,now,act)
    def test_registration_stub_cannot_execute(self):
        stub=(HERE/"registration-stub.yml").read_text()
        self.assertEqual(hashlib.sha256(stub.encode()).hexdigest(),pin["registrationStubSha256"])
        self.assertIn("workflow_dispatch:",stub);self.assertIn("exit 1",stub);self.assertIn("activation=null",stub)
        for term in ("checkout","uses:","secrets","id-token","packages:","docker","kubectl","publish:","pull_request:","push:"):
            self.assertNotIn(term,stub)
if __name__=="__main__":unittest.main(verbosity=2)
