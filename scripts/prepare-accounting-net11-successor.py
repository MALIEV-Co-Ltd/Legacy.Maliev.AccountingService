"""Prepare a review-only candidate without changing historical assertion bytes."""
import hashlib
import json
import pathlib
import re
import subprocess
import sys

from verify_atomic_producer_inputs import tracked_inputs, require_equal, require_dependency_pins

root = pathlib.Path.cwd()
manifest = json.loads((root / "tools/CommerceAtomicProtocol.Tests/net11-successor-proposal.json").read_text())
assert manifest["status"] == "PROPOSED_NOT_APPROVED"
def unique_records(rows, key, value, pattern):
    out = {}
    for row in rows:
        assert set(row) == {key, value}, row
        assert isinstance(row[key], str) and row[key] and row[key] not in out
        assert re.fullmatch(pattern, row[value]), key
        out[row[key]] = row[value]
    assert len(out) == len(rows)
    return out


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def head(path):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()

def validate():
    historical = root / ".reviewed-atomic-producer"
    assert head(historical) == manifest["previousAccounting"]
    references = unique_records(manifest["candidateReferences"], "repository", "commit", r"[0-9a-f]{40}")
    assert set(references) == {"Legacy.Maliev.AccountingService", "Legacy.Maliev.AuthService",
                               "Legacy.Maliev.QuotationService", "Legacy.Maliev.ServiceDefaults",
                               "Legacy.Maliev.CompatibilityContracts"}
    for repo, commit in references.items():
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
    immutable = unique_records(manifest["immutableFiles"], "path", "sha256", r"[0-9a-f]{64}")
    assert len(immutable) == 15
    for file, sha in immutable.items():
        assert digest(root / file) == sha, file
    expected = {k: references[k] for k in ("Legacy.Maliev.ServiceDefaults", "Legacy.Maliev.CompatibilityContracts")}
    for workflow in ("_build-and-test.yml", "atomic-focused-validation.yml"):
        require_dependency_pins((root / ".github/workflows" / workflow).read_text(), expected)
    # Only test project metadata may change in this disposable checkout.
    overlays = set()
    assert len(manifest["testProjectOverlay"]) == 2
    for entry in manifest["testProjectOverlay"]:
        assert set(entry) == {"path", "beforeSha256", "afterSha256", "replacements"}
        file = entry["path"]
        assert file not in overlays and file in immutable
        overlays.add(file)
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
