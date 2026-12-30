import copy, importlib.util, json, pathlib, sys, unittest, tempfile
from unittest.mock import patch
sys.dont_write_bytecode=True
HERE=pathlib.Path(__file__).resolve().parent
def load(name):
    s=importlib.util.spec_from_file_location(name,HERE/(name+".py"))
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
source=load("verify-successor-source");review=load("verify-independent-review")
class SourceTests(unittest.TestCase):
    def setUp(self):
        self.m=json.loads((HERE/"source-admission.json").read_text())
        self.old={r["path"]:r["mode"]+" blob "+r["blob"] for r in json.loads((HERE/"base-tree.json").read_text())}
        self.new=copy.deepcopy(self.old)
        for row in self.m["exactChangedFiles"]:self.new[row["path"]]="100644 blob "+row["newGitBlob"]
    def check(self):return source.compare(self.old,self.new,self.m)
    def test_exact_tree(self):self.check()
    def test_noop_rejected(self):
        self.new=copy.deepcopy(self.old)
        with self.assertRaises(ValueError):self.check()
    def test_unreviewed_protected_change(self):
        self.new["Directory.Build.props"]="100644 blob "+("1"*40)
        with self.assertRaises(ValueError):self.check()
    def test_extra_path(self):
        self.new["extra"]="100644 blob "+("1"*40)
        with self.assertRaises(ValueError):self.check()
    def test_removed_path(self):
        self.new.pop("Directory.Build.props")
        with self.assertRaises(ValueError):self.check()
    def test_wrong_mode(self):
        self.new["Directory.Build.props"]=self.new["Directory.Build.props"].replace("100644","100755")
        with self.assertRaises(ValueError):self.check()
    def test_unreviewed_nonfinancial_change(self):
        self.new["AGENTS.md"]="100644 blob "+("1"*40)
        with self.assertRaises(ValueError):self.check()
    def test_untracked_build_input_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d).resolve()
            with patch.object(source,"git",return_value="?? Directory.Build.targets\0"):
                with self.assertRaises(ValueError):source.check_worktree(root)
    def test_ignored_build_input_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d).resolve()
            with patch.object(source,"git",return_value="!! Legacy.Maliev.AccountingService.Api/extra.cs\0"):
                with self.assertRaises(ValueError):source.check_worktree(root)
    def test_duplicate_manifest_path(self):
        self.m["exactChangedFiles"].append(self.m["exactChangedFiles"][0])
        with self.assertRaises(ValueError):self.check()

    def test_exact_isolated_checkout(self):
        repo = {"id": 1301261058, "full_name": "MALIEV-Co-Ltd/Legacy.Maliev.AccountingService"}
        base = {"repo": repo, "ref": "codex/accounting-clean-successor-source-20261223", "sha": source.CANDIDATE}
        head = {"repo": repo, "ref": "codex/accounting-exact-successor-qualification-20261223", "sha": "a" * 40}
        event = {"action": "synchronize", "pull_request": {"number": 110, "base": base, "head": head}}
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d).resolve()
            def inspect(actual, dirty="", parent="56b496148c651727384a08bc554c7fb0cdc28f5f"):
                replies = [str(root), dirty, actual, "parent " + parent, "b" * 40]
                with patch.object(source.subprocess, "check_output", side_effect=replies):
                    return source.read_control(root, event)
            self.assertEqual(inspect(head["sha"]), {"controlHead": head["sha"], "controlTree": "b"*40})
            with self.assertRaises(ValueError):
                inspect("c"*40)
            with self.assertRaises(ValueError):
                inspect(head["sha"], "!! injected")
            with self.assertRaises(ValueError):
                inspect(head["sha"], parent="d"*40)
            base["ref"] = "main"
            with self.assertRaises(ValueError):
                inspect(head["sha"])

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.head="a"*40;self.candidate=review.CANDIDATE
        self.pr={"base":{"ref":"main","repo":{"full_name":review.REPO}},"head":{"sha":self.head,"repo":{"full_name":review.REPO}},"state":"open","draft":False,"user":{"login":"author"}}
        self.rows=[{"id":1,"state":"APPROVED","commit_id":self.head,"user":{"login":"independent","type":"User"},"author_association":"MEMBER"}]
    def check(self):return review.evaluate(self.pr,self.rows,self.head,self.candidate)
    def test_review_precondition_only_never_admission(self):
        self.assertFalse(self.check()["admissionGranted"])
        self.assertFalse(self.check()["deploymentAuthorized"])
    def test_isolated_branch_never_accepts(self):
        self.pr["base"]["ref"]="codex/accounting-clean-successor-source-20261223"
        with self.assertRaises(ValueError):self.check()
    def test_draft_rejected(self):
        self.pr["draft"]=True
        with self.assertRaises(ValueError):self.check()
    def test_missing_review(self):
        self.rows=[]
        with self.assertRaises(ValueError):self.check()
    def test_self_review(self):
        self.rows[0]["user"]["login"]="author"
        with self.assertRaises(ValueError):self.check()
    def test_stale_review(self):
        self.rows[0]["commit_id"]="b"*40
        with self.assertRaises(ValueError):self.check()
    def test_bot_review(self):
        self.rows[0]["user"]["type"]="Bot"
        with self.assertRaises(ValueError):self.check()
    def test_untrusted_association(self):
        self.rows[0]["author_association"]="NONE"
        with self.assertRaises(ValueError):self.check()
    def test_dismissed_review(self):
        x=copy.deepcopy(self.rows[0]);x["id"]=2;x["state"]="DISMISSED";self.rows.append(x)
        with self.assertRaises(ValueError):self.check()
    def test_changes_requested_even_with_other_approval(self):
        x=copy.deepcopy(self.rows[0]);x["id"]=2;x["user"]["login"]="second";x["state"]="CHANGES_REQUESTED";self.rows.append(x)
        with self.assertRaises(ValueError):self.check()
    def test_older_unresolved_change_request(self):
        x=copy.deepcopy(self.rows[0]);x["id"]=2;x["user"]["login"]="second";x["state"]="CHANGES_REQUESTED";x["commit_id"]="b"*40;self.rows.append(x)
        with self.assertRaises(ValueError):self.check()
    def test_duplicate_review_identity(self):
        self.rows.append(copy.deepcopy(self.rows[0]))
        with self.assertRaises(ValueError):self.check()
    def test_wrong_candidate(self):
        self.candidate="b"*40
        with self.assertRaises(ValueError):self.check()
if __name__=="__main__":unittest.main(verbosity=2)
