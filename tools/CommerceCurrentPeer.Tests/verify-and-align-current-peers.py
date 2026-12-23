"""Read-only branch admission precheck; only exact disposable known package pins may change."""
from pathlib import Path
import hashlib, json, re, subprocess

root = Path.cwd()
data = json.loads((root / "tools/CommerceCurrentPeer.Tests/current-peer-proposal.json").read_text())
assert data["status"] == "PROPOSED_TEST_FIXTURE_NOT_ADMITTED"
refs = {}
for entry in data["repositories"]:
    assert set(entry) == {"repository", "commit"} and entry["repository"] not in refs
    assert re.fullmatch(r"[0-9a-f]{40}", entry["commit"])
    refs[entry["repository"]] = entry["commit"]
assert len(refs) == 5
def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()
def blob(b):
    return hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()
paths = {}
for repo, commit in refs.items():
    path = root / ".joined-current" / repo
    assert git(path, "rev-parse", "HEAD") == commit
    assert git(path, "status", "--porcelain") == ""
    paths[repo] = path
seen = set()
assert len(data["sourceInventory"]) == 19
for entry in data["sourceInventory"]:
    assert set(entry) == {"repository", "path", "blob"}
    identity = (entry["repository"], entry["path"])
    assert identity not in seen and entry["repository"] in paths
    seen.add(identity)
    assert blob((paths[entry["repository"]] / entry["path"]).read_bytes()) == entry["blob"]

seen = set()
expected = {"Legacy.Maliev.AuthService": 16, "Legacy.Maliev.QuotationService": 1}
assert len(data["packageOnlyOverlay"]) == 2
for entry in data["packageOnlyOverlay"]:
    repo = entry["repository"]
    assert repo in expected and repo not in seen
    seen.add(repo)
    path = entry["path"]
    assert path == f"{repo}.Api/{repo}.Api.csproj"
    original = (paths[repo] / path).read_bytes()
    assert blob(original) == entry["beforeBlob"]
    patched = original
    packages = set()
    edits = []
    assert len(entry["versions"]) == expected[repo]
    for change in entry["versions"]:
        assert set(change) == {"package", "from", "to"}
        pkg = change["package"]
        assert re.fullmatch(r"[A-Za-z0-9_.-]+", pkg) and pkg not in packages
        packages.add(pkg)
        assert re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", change["from"])
        assert re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", change["to"])
        assert tuple(map(int, change["from"].split("."))) < tuple(map(int, change["to"].split(".")))
        old = f'Include="{pkg}" Version="{change["from"]}"'.encode()
        new = f'Include="{pkg}" Version="{change["to"]}"'.encode()
        assert patched.count(old) == 1
        patched = patched.replace(old, new)
        edits.append((old, new))
    assert blob(patched) == entry["afterBlob"]
    inverse = patched
    for old, new in reversed(edits):
        assert inverse.count(new) == 1
        inverse = inverse.replace(new, old)
    assert inverse == original
    (paths[repo] / path).write_bytes(patched)
    assert git(paths[repo], "diff", "--name-only").splitlines() == [path]
print("Exact current-peer source identities and 19 source files verified; 17 known direct package-only upgrades in two disposable API project files. No peer C# changes, no production grant.")
