"""Read-only regression cases against a real disposable Release build and its archived reports."""

import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import verify as audit


class PeerEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["PEER_BUILD"]).resolve(strict=True)
        cls.reports = Path(os.environ["PEER_PROOF"]).resolve(strict=True)
        cls.cache = Path(os.environ["NUGET_PACKAGES"]).resolve(strict=True)
        cls.graph = audit.read(cls.reports / "resolved-union-inventory.json")

    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.out = Path(work.name)
        for source in self.reports.iterdir():
            if source.name != "compile-proof.json":
                shutil.copyfile(source, self.out / source.name)

    def change(self, path, mutate):
        file = self.out / path
        report = audit.read(file)
        mutate(report)
        file.write_text(json.dumps(report))

    def built(self):
        return audit.builds(self.root, self.out, self.graph)

    def test_full_graph_and_assembly_identity(self):
        audit.verify(self.root, self.cache, self.out, "built")
        actual = audit.read(self.out / "compile-proof.json")
        self.assertEqual(actual, audit.read(self.reports / "compile-proof.json"))
        self.assertEqual(len(actual["releaseSha256"]), 16)
        self.assertFalse(actual["nativeTests"] or actual["admissionGranted"] or actual["deploymentAuthorized"])

    def test_disposable_source_receipt_is_bound(self):
        self.change("peer-v3-source.json", lambda r: r.update(packageVersionChanges=19))
        with self.assertRaisesRegex(ValueError, "source comparison"):
            audit.verify(self.root, self.cache, self.out, "built")

    def test_defaults_requires_one_exact_contracts_reference(self):
        self.change("defaults-local-reference.json", lambda r: r["Items"]["ProjectReference"].clear())
        with self.assertRaisesRegex(ValueError, "Contracts project"):
            audit.verify(self.root, self.cache, self.out, "built")

    def test_repeated_project_pin_is_rejected(self):
        lock = audit.read(audit.LOCK)
        lock["projects"].append(lock["projects"][0])
        with self.assertRaisesRegex(ValueError, "project pins"):
            audit.verify_graph(self.root, self.cache, lock)

    def test_rejects_prior_package_set(self):
        lock = audit.read(audit.LOCK)
        lock["packagesSha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "resolved package"):
            audit.verify_graph(self.root, self.cache, lock)

    def test_rejects_different_sdk_pack(self):
        lock = audit.read(audit.LOCK)
        lock["downloadPacks"]["microsoft.netcore.app.ref/10.0.15"] = "different archive"
        with self.assertRaisesRegex(ValueError, "targeting pack"):
            audit.verify_graph(self.root, self.cache, lock)

    def test_rejects_inconsistent_target_alias(self):
        asset = (self.root / audit.CONTRACT_PROJECT).parent / "obj/project.assets.json"
        report = audit.read(asset)
        report["project"]["frameworks"]["net10.0"]["targetAlias"] = "net11.0"
        with self.assertRaisesRegex(ValueError, "framework alias"):
            audit.project_graph(self.root, audit.CONTRACT_PROJECT, report)

    def test_direct_references_cannot_be_reclassified_as_transitive(self):
        def move(data):
            framework = data["projects"][0]["frameworks"][0]
            framework["transitivePackages"].append(framework["topLevelPackages"].pop())

        self.change("joined-packages.json", move)
        with self.assertRaisesRegex(ValueError, "direct package"):
            self.built()

    def test_packages_cannot_substitute_another_version_at_the_same_count(self):
        def change_version(data):
            item = data["projects"][0]["frameworks"][0]["transitivePackages"][0]
            item["resolvedVersion"] = "0.0.1"

        self.change("joined-packages.json", change_version)
        with self.assertRaisesRegex(ValueError, "package list"):
            self.built()

    def test_contracts_require_both_target_reports(self):
        self.change("contracts-packages.json", lambda d: d["projects"][0]["frameworks"].pop())
        with self.assertRaisesRegex(ValueError, "framework"):
            self.built()

    def test_clean_report_cannot_hide_a_problem(self):
        self.change("joined-vulnerabilities.json", lambda d: d.update(problems=["audit unavailable"]))
        with self.assertRaisesRegex(ValueError, "NuGet reported"):
            self.built()

    def test_invalid_report_version_is_not_a_valid_audit(self):
        self.change("contracts-vulnerabilities.json", lambda d: d.update(version=True))
        with self.assertRaisesRegex(ValueError, "package-list mode"):
            self.built()

    def test_audit_must_use_reviewed_source(self):
        self.change("contracts-vulnerabilities.json", lambda d: d.update(sources=[]))
        with self.assertRaisesRegex(ValueError, "vulnerability check"):
            self.built()

    def test_build_must_be_warning_free(self):
        log = self.out / "joined-build.log"
        log.write_text(log.read_text().replace("0 Warning(s)", "1 Warning(s)"))
        with self.assertRaisesRegex(ValueError, "clean build"):
            self.built()


if __name__ == "__main__":
    unittest.main()
