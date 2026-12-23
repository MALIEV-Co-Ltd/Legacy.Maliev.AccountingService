import copy,hashlib,importlib.util,json,pathlib,tempfile,unittest
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("owner_policy",HERE/"sole-owner-policy.py");policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
raw=(HERE/"sole-owner-policy.json").read_bytes();digest=hashlib.sha256(raw).hexdigest();record=json.loads(raw)
class Test(unittest.TestCase):
    def test_exact_policy_draft_only(self):
        self.assertEqual(policy.read_policy(HERE/"sole-owner-policy.json",digest),record)
    def mutate(self,fn,rehash=False):
        d=copy.deepcopy(record);fn(d)
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"policy.json";p.write_text(json.dumps(d));h=hashlib.sha256(p.read_bytes()).hexdigest() if rehash else digest
            with self.assertRaises(ValueError):policy.read_policy(p,h)
    def test_candidate_digest_and_identity(self):
        self.mutate(lambda d:d["sourceCandidate"].update(commit="0"*40),True)
        self.mutate(lambda d:d["effectiveRulesObserved"].update(humanApprovalRequired=True))
    def test_no_future_payloads(self):
        for key in policy.PENDING:
            with self.subTest(key=key):self.mutate(lambda d:d.update({key:{"approved":True}}),True)
    def test_no_enable(self):
        for key in ("admissionGranted","deploymentAuthorized","departureFromHistoricalHumanReviewEnabled"):
            with self.subTest(key=key):self.mutate(lambda d:d.update({key:True}),True)
    def test_duplicate_field(self):
        with self.assertRaises(ValueError):policy.unique([("a",1),("a",2)])
    def test_exact_main_target_draft_still_denied(self):
        head="a"*40;tree="b"*40
        pr={"base":{"ref":"main","repo":{"full_name":record["repository"]}},"head":{"sha":head,"repo":{"full_name":record["repository"]}},"state":"open","draft":True}
        with self.assertRaisesRegex(ValueError,"SOLE_OWNER_DRAFT_NOT_ADMITTED"):policy.verify_proposal_event(pr,head,tree,record)
        for mutate in (lambda p:p["head"].update(sha="c"*40),lambda p:p.update(draft=False),lambda p:p["base"].update(ref="develop")):
            p=copy.deepcopy(pr);mutate(p)
            with self.assertRaises(ValueError):policy.verify_proposal_event(p,head,tree,record)
if __name__=="__main__":unittest.main(verbosity=2)
