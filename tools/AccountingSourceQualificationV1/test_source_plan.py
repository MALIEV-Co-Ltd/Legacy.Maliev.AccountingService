"""These tests read the four independent, immutable source checkouts."""
import os
import subprocess
import tempfile
from pathlib import Path
import unittest

import source_plan as plan


class OriginalSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = plan.pins()
        cls.roots = {k: Path(os.environ["ACCOUNTING_" + k.upper()]).resolve(strict=True)
                     for k in cls.data["roles"]}
        cls.trees = {k: plan.checkout(v, cls.data["roles"][k]) for k, v in cls.roots.items()}

    def test_original_producer_source_and_integration(self):
        self.assertEqual(plan.compare(self.roots, self.trees, self.data), {
            "changedInputs": 7, "unchangedInputs": 115, "immutableFiles": 15,
            "sourceChanges": 38, "integrationChanges": 9,
        })

    def test_draft_cannot_supply_original_source(self):
        with self.assertRaisesRegex(ValueError, "Revision"):
            plan.checkout(self.roots["integration"], self.data["roles"]["subject"])

    def test_tracked_source_cannot_be_marked_ignored(self):
        # Exercise actual index flags in a disposable checkout. Git status alone
        # reports a clean worktree in both cases.
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp).resolve() / "subject"
            subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", "--no-checkout",
                            self.roots["subject"], copy], check=True)

            def git(*args):
                subprocess.run(["git", "-C", copy, *args], check=True)

            expected = self.data["roles"]["subject"]
            git("checkout", "--quiet", "--detach", expected["head"])
            self.assertEqual(plan.checkout(copy, expected), self.trees["subject"])
            for flag in ("assume-unchanged", "skip-worktree"):
                with self.subTest(flag=flag):
                    git("update-index", "--" + flag, "--", "README.md")
                    try:
                        with self.assertRaisesRegex(ValueError, "index"):
                            plan.checkout(copy, expected)
                    finally:
                        git("update-index", "--no-" + flag, "--", "README.md")
            git("config", "core.filemode", "false")
            (copy / "README.md").chmod(0o755)
            with self.assertRaisesRegex(ValueError, "mode"):
                plan.checkout(copy, expected)

    def test_missing_sole_owner_control(self):
        rows = dict(self.trees["integration"])
        del rows[plan.GRAPH + "test-sole-owner-policy.py"]
        with self.assertRaisesRegex(ValueError, "Integration control"):
            plan.compare(self.roots, dict(self.trees, integration=rows), self.data)

    def test_changed_production_file_not_in_review(self):
        rows = dict(self.trees["subject"])
        rows["Legacy.Maliev.AccountingService.Data/Foreign.cs"] = "100644 blob " + "a" * 40
        mutated = dict(self.trees, subject=rows, integration=dict(self.trees["integration"], **rows))
        with self.assertRaisesRegex(ValueError, "Protected input set"):
            plan.compare(self.roots, mutated, self.data)

    def test_all_original_validation_definitions(self):
        raw = Path(os.environ["ACCOUNTING_REGISTRY"]).read_bytes()
        result = plan.project(self.roots, raw)
        self.assertEqual(len(result["workflowIds"]), 21)
        self.assertEqual(len(result["laneLabels"]), 22)
        self.assertIn("payment-date-currency-bangkok", result["laneLabels"])
        self.assertIn("payment-date-currency-utc", result["laneLabels"])
        self.assertIn("master-source-strings", result["laneLabels"])
        jobs = result["jobs"]
        self.assertEqual(jobs.keys(), set(result["laneLabels"]))
        self.assertEqual(jobs["ordinary"]["jobName"], "validate / validate")
        self.assertEqual(jobs["master-source-strings"]["timezone"], "UTC")
        for suffix, zone in [("utc", "UTC"), ("bangkok", "Asia/Bangkok")]:
            item = jobs["payment-date-currency-" + suffix]
            self.assertEqual(item, {"jobName": f"validate ({zone}, {suffix})", "timezone": zone,
                                    "workflowId": result["workflowIds"][plan.MATRIX], "path": plan.MATRIX})
        self.assertEqual(sum(row["jobName"] == "validate" for row in jobs.values()), 19)
        self.assertNotIn(plan.ATOMIC, result["workflowIds"])
        self.assertNotIn(plan.WORKFLOWS + "publish-image.yml", result["workflowIds"])
        self.assertEqual(result["workflowIds"][plan.WORKFLOWS + "ci-main.yml"], 313492628)
        self.assertEqual(result["branch"], "codex/accounting-net11-oneclick-source-v1")
        self.assertFalse(result["nativeExecutionAuthorized"] or result["nativeExecuted"] or
                         result["admissionGranted"] or result["publicationAuthorized"] or
                         result["deploymentAuthorized"])

    def test_mixed_powershell_line_endings(self):
        key = "tooling/prepare-delegation-auth-proof.ps1"
        raw = (self.roots["subject"] / key).read_bytes().replace(b"\r\n", b"\n")
        entry = self.trees["subject"][key]
        self.assertEqual(plan.blob_content(key, raw, entry), raw)
        self.assertEqual(plan.blob_content(key, raw.replace(b"\n", b"\r\n"), entry), raw)
        with self.assertRaises(ValueError):
            plan.blob_content(key, raw.replace(b"\n", b"\r\n", 1), entry)
        with self.assertRaises(ValueError):
            plan.blob_content(key, raw + b"\n", entry)


class Registry(unittest.TestCase):
    def setUp(self):
        self.data = plan.pins()
        self.observation = plan.parse(Path(os.environ["ACCOUNTING_REGISTRY"]).read_bytes())
        self.row, = [w for w in self.observation["workflows"] if w["path"] == plan.MATRIX]

    def test_inactive_or_recreated_workflow(self):
        for change in ({"state": "disabled_manually"}, {"id": 1}, {"id": True},
                       {"id": str(self.row["id"])}, {"path": "publish.yml"}):
            with self.subTest(change=change):
                original = self.row.copy()
                self.row.update(change)
                with self.assertRaises(ValueError):
                    plan.catalog(self.observation, self.data)
                self.row.update(original)

    def test_swapped_active_ids(self):
        other, = [w for w in self.observation["workflows"]
                  if w["path"] == plan.WORKFLOWS + "ci-main.yml"]
        other["id"], self.row["id"] = self.row["id"], other["id"]
        with self.assertRaises(ValueError):
            plan.catalog(self.observation, self.data)

    def test_truncated_workflow_list(self):
        self.observation["total_count"] += 1
        with self.assertRaises(ValueError):
            plan.catalog(self.observation, self.data)

    def test_reused_id_under_different_name(self):
        self.observation["workflows"].append(dict(self.row, path="other.yml"))
        self.observation["total_count"] += 1
        with self.assertRaises(ValueError):
            plan.catalog(self.observation, self.data)

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            plan.parse(b'{"workflows":[],"workflows":[]}')
