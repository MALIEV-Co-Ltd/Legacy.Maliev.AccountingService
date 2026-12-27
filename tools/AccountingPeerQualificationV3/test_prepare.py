"""Exercise the real disposable source preparation using pinned local checkouts."""

import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import prepare as peer


class PeerPreparation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ["ACCOUNTING_PEER_SOURCE"]).resolve(strict=True)
        cls.plan, cls.old = peer.read_plan()
        cls.inputs = peer.verify_clean(cls.source, cls.plan)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.output = self.directory / "prepared"

    def test_current_graph_prepares_only_three_exact_disposable_projects(self):
        proof = peer.prepare(self.source, self.output)
        self.assertEqual(proof, json.loads((self.output / "peer-v3-source.json").read_bytes()))
        self.assertEqual([proof[k] for k in ("fixtureChecks", "sourceChecks", "packageVersionChanges",
                                            "securityBackports")], [9, 21, 20, 1])
        for flag in ("executionAuthorized", "deploymentAuthorized", "productionAcceptance"):
            self.assertIs(proof[flag], False)
        expected = {(r["repository"], r["path"]): r["afterBlob"]
                    for r in self.old["packageOnlyOverlay"] + [self.old["freshTokensOverlay"]]}
        self.assertEqual(len(expected), 3)
        copies = peer.paths(self.output, self.plan)
        self.assertEqual({(r["repository"], r["path"]): r["afterBlob"]
                          for r in proof["modifiedProjects"]}, expected)
        for row in proof["modifiedProjects"]:
            name, path = row["repository"], row["path"]
            self.assertEqual(peer.git(self.inputs[name], "rev-parse", f"HEAD:{path}"), row["beforeBlob"])
            self.assertEqual(peer.git(copies[name], "hash-object", path), expected[name, path])
            digest = hashlib.sha256((copies[name] / path).read_bytes()).hexdigest()
            self.assertEqual(digest, row["sha256"])
        for name in copies:
            self.assertEqual(peer.git(copies[name], "rev-parse", "HEAD"),
                             peer.git(self.inputs[name], "rev-parse", "HEAD"))
            self.assertEqual(set(peer.git(copies[name], "diff", "--name-only").splitlines()),
                             {path for repo, path in expected if repo == name})
        peer.verify_clean(self.source, self.plan)

    def test_rejects_unreceipted_manifest_bytes(self):
        alternate = self.directory / "edited.json"
        alternate.write_bytes((peer.HERE / "peer-source.json").read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "manifest mismatch"):
            peer.pinned(alternate, peer.MANIFEST)

    def test_preserves_existing_destination(self):
        self.output.mkdir()
        marker = self.output / "peer-v3-source.json"
        marker.write_text("prior result")
        with self.assertRaisesRegex(ValueError, "output must be new"):
            peer.prepare(self.source, self.output)
        self.assertEqual(marker.read_text(), "prior result")

    def test_rejects_source_as_workspace(self):
        target = self.source / "prepared"
        with self.assertRaisesRegex(ValueError, "separate"):
            peer.prepare(self.source, target)
        self.assertFalse(target.exists())

    def test_rejects_wrong_revision_even_if_the_tree_is_identical(self):
        inputs = self.directory / "source"
        shutil.copytree(self.source, inputs)
        project = peer.paths(inputs, self.plan)[peer.DEFAULTS]
        peer.git(project, "-c", "user.name=Local fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-q", "-m", "Local fixture")
        self.assertEqual(peer.git(project, "rev-parse", "HEAD^{tree}"),
                         peer.git(self.inputs[peer.DEFAULTS], "rev-parse", "HEAD^{tree}"))
        with self.assertRaisesRegex(ValueError, "ServiceDefaults source mismatch"):
            peer.prepare(inputs, self.output)
        self.assertFalse(self.output.exists())

    def test_refuses_modified_or_untracked_build_inputs_before_writing(self):
        inputs = self.directory / "source"
        shutil.copytree(self.source, inputs)
        project = peer.paths(inputs, self.plan)[peer.DEFAULTS]
        for subpath in [self.plan["defaultsProject"]["path"], "Directory.Build.targets", "obj/extra.targets"]:
            path = project / subpath
            prior = path.read_bytes() if path.is_file() else None
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"<Project />")
            with self.subTest(subpath=subpath), self.assertRaisesRegex(ValueError, "workspace changes"):
                peer.prepare(inputs, self.output)
            self.assertFalse(self.output.exists())
            if prior is None:
                path.unlink()
            else:
                path.write_bytes(prior)


if __name__ == "__main__":
    unittest.main()
