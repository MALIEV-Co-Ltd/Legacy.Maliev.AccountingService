"""Mutation tests for proposed graph selector; all approval fixtures synthetic."""
import copy,hashlib,importlib.util,json,pathlib,sys,unittest
from unittest.mock import patch
sys.dont_write_bytecode=True
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("selector",HERE/"select-atomic-graph.py")
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

class DeltaTests(unittest.TestCase):
    def setUp(self):
        self.c={".github/workflows/atomic-protocol-validation.yml":"100644 blob "+"1"*40}
        self.c.update({f"source/{i}.cs":"100644 blob "+"2"*40 for i in range(352)})
        self.n=copy.deepcopy(self.c)
        self.n[".github/workflows/atomic-protocol-validation.yml"]="100644 blob "+"3"*40
        for p in v.ALLOWED_ADDED:self.n[p]="100644 blob "+"4"*40
    def check(self):v.require_delta(self.c,self.n)
    def test_exact_allowed_delta(self):self.check()
    def test_unknown_modified_producer(self):
        self.n["source/1.cs"]="100644 blob "+"5"*40
        with self.assertRaises(ValueError):self.check()
    def test_unknown_extra_control(self):
        self.n["tools/AccountingSuccessorGraph/extra.py"]="100644 blob "+"5"*40
        with self.assertRaises(ValueError):self.check()
    def test_removed_original_file(self):
        self.n.pop("source/1.cs")
        with self.assertRaises(ValueError):self.check()
    def test_mode_drift(self):
        self.n[next(iter(v.ALLOWED_ADDED))]="100755 blob "+"4"*40
        with self.assertRaises(ValueError):self.check()
    def test_no_control_delta(self):
        self.n=copy.deepcopy(self.c)
        with self.assertRaises(ValueError):self.check()

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.head="a"*40
        self.pr={"base":{"ref":"main","repo":{"full_name":v.REPO}},"head":{"sha":self.head,"repo":{"full_name":v.REPO}},"state":"open","draft":False,"user":{"login":"author"}}
        self.rows=[{"id":1,"state":"APPROVED","commit_id":self.head,"user":{"login":"reviewer","type":"User"},"author_association":"MEMBER"}]
    def check(self):return v.verify_reviews(self.pr,self.rows,self.head)
    def test_synthetic_review_precondition(self):self.assertEqual(self.check(),[1])
    def test_draft(self):
        self.pr["draft"]=True
        with self.assertRaises(ValueError):self.check()
    def test_nonmain(self):
        self.pr["base"]["ref"]="codex/isolated"
        with self.assertRaises(ValueError):self.check()
    def test_foreign_repo(self):
        self.pr["head"]["repo"]["full_name"]="other/repo"
        with self.assertRaises(ValueError):self.check()
    def test_stale_head(self):
        self.rows[0]["commit_id"]="b"*40
        with self.assertRaises(ValueError):self.check()
    def test_self_approval(self):
        self.rows[0]["user"]["login"]="author"
        with self.assertRaises(ValueError):self.check()
    def test_bot_approval(self):
        self.rows[0]["user"]["type"]="Bot"
        with self.assertRaises(ValueError):self.check()
    def test_unauthorized_approval(self):
        self.rows[0]["author_association"]="NONE"
        with self.assertRaises(ValueError):self.check()
    def test_unresolved_old_bot_change_request(self):
        row=copy.deepcopy(self.rows[0]);row["id"]=2;row["state"]="CHANGES_REQUESTED";row["commit_id"]="b"*40;row["user"]={"login":"authorized-bot","type":"Bot"};self.rows.append(row)
        with self.assertRaises(ValueError):self.check()
    def test_dismissed_approval(self):
        row=copy.deepcopy(self.rows[0]);row["id"]=2;row["state"]="DISMISSED";self.rows.append(row)
        with self.assertRaises(ValueError):self.check()
    def test_duplicate_review(self):
        self.rows.append(copy.deepcopy(self.rows[0]))
        with self.assertRaises(ValueError):self.check()
    def test_owner_disposition_not_supplied(self):
        with self.assertRaises(ValueError):v.require_owner_disposition(None,"fixture")
    def owner_fixture(self):
        body="GitGuardian incident 43959665 OWNER_AUTHORIZED_FALSE_POSITIVE_DISPOSITION"
        record={"incidentId":43959665,"commentId":123,"expectedBodySha256":hashlib.sha256(body.encode()).hexdigest(),"expectedAuthor":"owner","disposition":"OWNER_AUTHORIZED_FALSE_POSITIVE_DISPOSITION"}
        comment={"id":123,"body":body,"author_association":"OWNER","user":{"type":"User","login":"owner"},"created_at":"2026-12-23T00:00:00Z","updated_at":"2026-12-23T00:00:00Z"}
        return record,comment
    def test_synthetic_owner_identity_record(self):
        r,c=self.owner_fixture()
        with patch.object(v,"api",return_value=c):v.require_owner_disposition(r,"fixture")
    def test_mutated_owner_record_body(self):
        r,c=self.owner_fixture();c["body"]+=" drift"
        with patch.object(v,"api",return_value=c):
            with self.assertRaises(ValueError):v.require_owner_disposition(r,"fixture")
    def test_edited_owner_record(self):
        r,c=self.owner_fixture();c["updated_at"]="2026-12-24T00:00:00Z"
        with patch.object(v,"api",return_value=c):
            with self.assertRaises(ValueError):v.require_owner_disposition(r,"fixture")
    def test_nonowner_record(self):
        r,c=self.owner_fixture();c["author_association"]="MEMBER"
        with patch.object(v,"api",return_value=c):
            with self.assertRaises(ValueError):v.require_owner_disposition(r,"fixture")
    def test_pending_envelope_cannot_claim_acceptance(self):
        m=v.load_envelope(HERE/"graph-envelope.json")
        self.assertIsNone(m["policy"]["ownerDispositionRecord"])
        self.assertFalse(m["policy"]["alternateReviewPolicyAuthorized"])
        self.assertFalse(m["policy"]["deploymentAuthorized"])
        self.assertEqual(m["status"],"PROPOSED_NOT_ADMITTED")

class HistoricalWorkflowTests(unittest.TestCase):
    def test_original_archive_byte_exact(self):
        self.assertEqual(v.sha(HERE/"historical-atomic-protocol-validation.yml"),v.HISTORICAL_WORKFLOW_SHA)
    def test_original_native_job_steps_and_env_preserved(self):
        old=(HERE/"historical-atomic-protocol-validation.yml").read_text().split("jobs:\n",1)[1]
        expected=old.replace("  atomic-protocol:\n    runs-on","  historical-protocol:\n    needs: graph-selection\n    if: needs.graph-selection.outputs.graph == 'historical'\n    runs-on",1)
        actual=HERE.parents[1]/".github/workflows/atomic-protocol-validation.yml"
        if not actual.is_file():actual=HERE/"atomic-protocol-validation.proposed.yml"
        self.assertIn(expected,actual.read_text())
        self.assertIn('assert os.environ["SUCCESSOR_FINANCIAL_RESULT"]==os.environ["SUCCESSOR_RECEIPTS_RESULT"]=="success"',actual.read_text())
        self.assertIn('assert os.environ["HISTORICAL_RESULT"]=="success"',actual.read_text())

if __name__=="__main__":unittest.main(verbosity=2)
