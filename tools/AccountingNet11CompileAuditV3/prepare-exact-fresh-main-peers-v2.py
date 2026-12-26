"""Read-only branch admission precheck; only exact disposable known package pins may change."""
from pathlib import Path
import hashlib, json, re, subprocess

if not __debug__:
    raise RuntimeError("Optimized execution denied for exact source checks")

root = Path.cwd()
data = json.loads((Path(__file__).resolve().parent / "exact-fresh-main-peer-proposal-v2.json").read_text())
assert data["status"] == "PROPOSED_FRESH_CURRENT_MAIN_FIXTURE_V2_NOT_ADMITTED"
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
assert git(root, "rev-parse", "HEAD") == data["fixtureHarnessCommit"]
assert not git(root, "diff", "HEAD", "--name-only")
fixture_paths = set()
for entry in data["fixtureHarnessSourceInventory"]:
    path = entry["path"]
    assert path not in fixture_paths and path.startswith("tools/CommerceCurrentPeer.Tests/")
    fixture_paths.add(path)
    assert blob((root / path).read_bytes()) == entry["blob"]
assert len(fixture_paths) == 9
paths = {}
for repo, commit in refs.items():
    path = root / ".joined-current" / repo
    assert git(path, "rev-parse", "HEAD") == commit
    assert git(path, "status", "--porcelain", "--untracked-files=all", "--ignored=matching") == ""
    paths[repo] = path
assert git(paths["Legacy.Maliev.AccountingService"], "rev-parse", "HEAD^{tree}") == data["exactCandidateSourceTree"]
seen = set()
assert len(data["sourceInventory"]) == 21
for entry in data["sourceInventory"]:
    assert set(entry) == {"repository", "path", "blob"}
    identity = (entry["repository"], entry["path"])
    assert identity not in seen and entry["repository"] in paths
    seen.add(identity)
    assert blob((paths[entry["repository"]] / entry["path"]).read_bytes()) == entry["blob"]

seen = set()
expected = {"Legacy.Maliev.AuthService": 17, "Legacy.Maliev.QuotationService": 1}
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
backport = data["securityBackport"]
assert backport["repository"] == "Legacy.Maliev.AuthService" and backport["commit"] == refs[backport["repository"]]
assert backport["package"] == "Microsoft.Bcl.Cryptography" and backport["fixedVersion"] == "10.0.16"
infra = "Legacy.Maliev.AuthService.Infrastructure/Legacy.Maliev.AuthService.Infrastructure.csproj"
assert backport["path"] == infra
peer = paths[backport["repository"]]
original = (peer / infra).read_bytes()
assert blob(original) == backport["beforeBlob"]
anchor = b'    <PackageReference Include="Google.Apis.Auth" Version="1.78.0" />\n'
extra = b'    <PackageReference Include="Microsoft.Bcl.Cryptography" Version="10.0.16" />\n'
assert original.count(anchor) == 1 and extra not in original
patched = original.replace(anchor, extra + anchor)
assert patched.replace(extra, b"") == original and blob(patched) == backport["afterBlob"]
jwt = data["freshJwtOverlay"]
assert jwt["repository"] == backport["repository"] and jwt["path"] == infra
assert jwt["afterBackportBlob"] == backport["afterBlob"] and blob(patched) == jwt["afterBackportBlob"]
assert jwt["version"] == {"package":"System.IdentityModel.Tokens.Jwt", "from":"8.25.0", "to":"8.26.0"}
old = b'Include="System.IdentityModel.Tokens.Jwt" Version="8.25.0"'
new = b'Include="System.IdentityModel.Tokens.Jwt" Version="8.26.0"'
assert patched.count(old) == 1 and new not in patched
updated = patched.replace(old, new)
assert updated.replace(new, old) == patched and blob(updated) == jwt["afterBlob"]
tokens = data["freshTokensOverlay"]
assert tokens["repository"] == jwt["repository"] and tokens["path"] == infra
assert tokens["afterJwtBlob"] == jwt["afterBlob"] and blob(updated) == tokens["afterJwtBlob"]
assert tokens["version"] == {"package":"Microsoft.IdentityModel.Tokens", "from":"8.25.0", "to":"8.26.0"}
old_tokens = b'Include="Microsoft.IdentityModel.Tokens" Version="8.25.0"'
new_tokens = b'Include="Microsoft.IdentityModel.Tokens" Version="8.26.0"'
assert updated.count(old_tokens) == 1 and new_tokens not in updated
final = updated.replace(old_tokens, new_tokens)
assert final.replace(new_tokens, old_tokens) == updated and blob(final) == tokens["afterBlob"]
(peer / infra).write_bytes(final)
assert set(git(peer, "diff", "--name-only").splitlines()) == {infra, "Legacy.Maliev.AuthService.Api/Legacy.Maliev.AuthService.Api.csproj"}
print("Exact current-main-peer source and 21 source files verified; 20 direct version floors and one BCL security backport in three disposable project files. No peer C# changes, no production grant.")

proof = {
    "status":"EXACT_FRESH_CURRENT_PEER_SOURCE_V2_NOT_ADMITTED",
    "candidateSourceCommit":git(paths["Legacy.Maliev.AccountingService"],"rev-parse","HEAD"),
    "candidateSourceTree":git(paths["Legacy.Maliev.AccountingService"],"rev-parse","HEAD^{tree}"),
    "fixtureHarnessCommit":git(root,"rev-parse","HEAD"),
    "controlHead":git(root/".successor-control","rev-parse","HEAD"),
    "manifestSha256":hashlib.sha256((Path(__file__).resolve().parent/"exact-fresh-main-peer-proposal-v2.json").read_bytes()).hexdigest(),
    "actualRepositories":[{"repository":name,"commit":git(path,"rev-parse","HEAD")} for name,path in sorted(paths.items())],
    "fixtureHarnessSourceInventory":data["fixtureHarnessSourceInventory"],
    "exactSourceCheckCount":len(data["sourceInventory"]),
    "packageOverlayCount":20,
    "securityBackportCount":1,
    "productionAcceptance":False,
}
(root/"current-source-proof.json").write_text(json.dumps(proof,indent=2)+"\n")
