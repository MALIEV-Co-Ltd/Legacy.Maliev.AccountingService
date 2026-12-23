"""Prepare a review-only candidate without changing historical assertion bytes."""
import hashlib
import json
import pathlib
import subprocess
import sys

from verify_atomic_producer_inputs import tracked_inputs, require_equal, require_dependency_pins

root = pathlib.Path.cwd()
manifest = json.loads((root / "tools/CommerceAtomicProtocol.Tests/net11-successor-proposal.json").read_text())
assert manifest["status"] == "PROPOSED_NOT_APPROVED"
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def head(path):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()

def validate():
    historical = root / ".reviewed-atomic-producer"
    assert head(historical) == manifest["previousAccounting"]
    for repo, commit in manifest["candidateReferences"].items():
        path = root / ".joined-public" / repo
        assert head(path) == commit, repo
    candidate = root / ".joined-public/Legacy.Maliev.AccountingService"
    old = tracked_inputs(historical)
    new = tracked_inputs(candidate)
    require_equal(tracked_inputs(root), new)
    assert len(old) == len(new) == 122
    changes = [{"path": p, "old": old.get(p), "candidate": new.get(p)}
               for p in sorted(set(old) | set(new)) if old.get(p) != new.get(p)]
    assert changes == manifest["changedInputs"]
    same = {p: old[p] for p in old if old[p] == new.get(p)}
    assert len(same) == 115
    assert hashlib.sha256(json.dumps(same, separators=(",", ":"), sort_keys=True).encode()).hexdigest() == manifest["unchangedInputsSha256"]
    for file, sha in manifest["immutableFiles"].items():
        assert digest(root / file) == sha, file
    expected = {k: manifest["candidateReferences"][k] for k in ("Legacy.Maliev.ServiceDefaults", "Legacy.Maliev.CompatibilityContracts")}
    for workflow in ("_build-and-test.yml", "atomic-focused-validation.yml"):
        require_dependency_pins((root / ".github/workflows" / workflow).read_text(), expected)
    # Only test project metadata may change in this disposable checkout.
    for file, entry in manifest["testProjectOverlay"].items():
        p = root / file
        assert digest(p) == entry["beforeSha256"]
        data = p.read_bytes()
        for old, new in entry["replacements"]:
            assert data.count(old.encode()) == 1
            data = data.replace(old.encode(), new.encode())
        p.write_bytes(data)
        assert digest(p) == entry["afterSha256"]
    print("Exact seven reviewed-for-qualification input differences; 115 retained; 17-case assertion bytes and original nine-case verifier unchanged. Proposal remains pending independent approval.")

if __name__ == "__main__":
    validate()
