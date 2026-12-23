"""Prepare a review-only candidate without changing historical assertion bytes."""
import hashlib
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path.cwd() / "scripts"))
from verify_atomic_producer_inputs import tracked_inputs, require_equal, require_dependency_pins

root = pathlib.Path.cwd()
manifest = json.loads((pathlib.Path(__file__).resolve().parent / "exact-historical-successor-proposal.json").read_text())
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
    # Historical peer source remains immutable. Adapt ONLY the exact direct package
    # versions that blocked the native restore, in disposable clone working trees.
    expected_peers = {
        "Legacy.Maliev.AuthService": ("Legacy.Maliev.AuthService.Api/Legacy.Maliev.AuthService.Api.csproj", 17),
        "Legacy.Maliev.QuotationService": ("Legacy.Maliev.QuotationService.Api/Legacy.Maliev.QuotationService.Api.csproj", 1),
    }
    seen = set()
    assert len(manifest["peerPackageOverlay"]) == 2
    for entry in manifest["peerPackageOverlay"]:
        assert set(entry) == {"repository", "commit", "path", "beforeBlob", "afterBlob", "packageVersions"}
        repository = entry["repository"]
        assert repository not in seen and repository in expected_peers
        seen.add(repository)
        path, expected_count = expected_peers[repository]
        assert entry["path"] == path and entry["commit"] == references[repository]
        assert len(entry["packageVersions"]) == expected_count
        repo_root = root / ".joined-public" / repository
        assert not subprocess.check_output(["git", "-C", str(repo_root), "diff", "--name-only"], text=True).strip()
        def blob(data):
            return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        file = repo_root / path
        original = file.read_bytes()
        actual = original
        assert re.fullmatch(r"[0-9a-f]{40}", entry["beforeBlob"]) and blob(original) == entry["beforeBlob"]
        assert re.fullmatch(r"[0-9a-f]{40}", entry["afterBlob"])
        edits = []
        packages = set()
        for version in entry["packageVersions"]:
            assert set(version) == {"package", "from", "to"}
            package = version["package"]
            assert re.fullmatch(r"[A-Za-z0-9_.-]+", package) and package not in packages
            packages.add(package)
            assert re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", version["from"])
            assert re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", version["to"])
            assert tuple(map(int, version["from"].split("."))) < tuple(map(int, version["to"].split(".")))
            before = f'Include="{package}" Version="{version["from"]}"'.encode()
            after = f'Include="{package}" Version="{version["to"]}"'.encode()
            assert actual.count(before) == 1
            actual = actual.replace(before, after)
            edits.append((before, after))
        assert blob(actual) == entry["afterBlob"]
        inverse = actual
        for before, after in reversed(edits):
            assert inverse.count(after) == 1
            inverse = inverse.replace(after, before)
        assert inverse == original
        file.write_bytes(actual)
        assert subprocess.check_output(["git", "-C", str(repo_root), "diff", "--name-only"], text=True).splitlines() == [path]
    # Carry the one package audited in the 1661-case predecessor fixture. It
    # resolves the now-vulnerable transitive 10.0.2 package without suppression.
    backport = manifest["peerSecurityBackport"]
    assert backport["repository"] == "Legacy.Maliev.AuthService"
    assert backport["commit"] == references[backport["repository"]]
    assert backport["package"] == "Microsoft.Bcl.Cryptography"
    assert backport["directFixedVersion"] == "10.0.16"
    peer_root = root / ".joined-public" / backport["repository"]
    infra = "Legacy.Maliev.AuthService.Infrastructure/Legacy.Maliev.AuthService.Infrastructure.csproj"
    assert backport["path"] == infra
    target = peer_root / infra
    original = target.read_bytes()
    assert blob(original) == backport["beforeBlob"]
    anchor = b'    <PackageReference Include="Google.Apis.Auth" Version="1.77.0" />\n'
    addition = b'    <PackageReference Include="Microsoft.Bcl.Cryptography" Version="10.0.16" />\n'
    assert original.count(anchor) == 1 and addition not in original
    patched = original.replace(anchor, addition + anchor)
    assert patched.replace(addition, b"") == original and blob(patched) == backport["afterBlob"]
    target.write_bytes(patched)
    assert set(subprocess.check_output(["git", "-C", str(peer_root), "diff", "--name-only"], text=True).splitlines()) == {expected_peers[backport["repository"]][0], infra}
    print("18 explicit direct version increases and one exact prior BCL security backport in three disposable peer project files; exact inverse byte equality, no peer C# source differences.")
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
