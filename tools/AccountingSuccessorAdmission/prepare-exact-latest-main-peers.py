"""Read-only branch admission precheck; only exact disposable known package pins may change."""
from pathlib import Path
import hashlib, json, re, subprocess


def read_control(path, event):
    import re
    import subprocess
    def checked(ok):
        if not ok:
            raise ValueError("wrong exact isolated qualification checkout")
    def command(*args):
        return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()
    checked(path.is_dir() and not path.is_symlink() and path.resolve() == path)
    checked(command("rev-parse", "--show-toplevel") == str(path))
    checked(not command("status", "--porcelain", "--untracked-files=all", "--ignored=matching"))
    pr = event["pull_request"]
    base, head = pr["base"], pr["head"]
    checked(event["action"] == "synchronize" and pr["number"] == 111)
    checked(base["repo"]["full_name"] == head["repo"]["full_name"] == "MALIEV-Co-Ltd/Legacy.Maliev.AccountingService")
    checked(base["repo"]["id"] == head["repo"]["id"] == 1301261058)
    checked(base["ref"] == "codex/accounting-exact-successor-qualification-20261223" and base["sha"] == "27171b5acb3194c2b0eebf86c8831237a0d77eaa")
    checked(head["ref"] == "codex/accounting-exact-latest-current-main-20261223" and head["sha"] == command("rev-parse", "HEAD"))
    checked(all(re.fullmatch("[0-9a-f]{40}", q["sha"]) for q in (base, head)))
    # cat-file retains literal parents in a depth-one checkout.
    commit = command("cat-file", "commit", "HEAD").split("\n\n", 1)[0]
    checked([x[7:] for x in commit.splitlines() if x.startswith("parent ")] == ["fe60ec4a36f8a51c2ce87631d2a75b95b11f923b", base["sha"]])
    return {"controlHead": head["sha"], "controlTree": command("rev-parse", "HEAD^{tree}")}


def apply_exact(project, change, before, after):
    assert blob(project) == before
    package = change["package"]
    old = f'Include="{package}" Version="{change["from"]}"'.encode()
    new = f'Include="{package}" Version="{change["to"]}"'.encode()
    assert project.count(old) == 1 and new not in project
    changed = project.replace(old, new)
    assert changed.replace(new, old) == project and blob(changed) == after
    return changed

import os

# Frozen fixture plus Accounting, Auth, Quotation, Defaults and Contracts.
# Compare the working bytes and their Git blob IDs before writing, then read
# them all back. In particular, SDK wildcard compilation must never see an
# undeclared source file outside the original nine named fixture checks.
def fingerprint(entries):
    encoded = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def inventory(root, repositories, changes, expected, edits=()):
    import stat
    root = root.resolve(strict=True)
    excluded = {root / ".git", root / ".successor-control"}
    excluded.update(path / ".git" for path in repositories.values())
    assert len(excluded) == 7
    assert all(p.is_dir() and not p.is_symlink() and p.resolve(strict=True) == p for p in excluded)
    def error(exception):
        raise exception
    # Git's canonical index is intentionally different from the workstation
    # projection for the 24 PowerShell sources with a CRLF checkout contract.
    index = {}
    for repo in [root, *repositories.values()]:
        entries = subprocess.check_output(["git", "-C", str(repo), "ls-files", "--stage", "-z"])
        assert entries.endswith(b"\0")
        for row in entries[:-1].decode("utf-8").split("\0"):
            descriptor, name = row.split("\t")
            mode, oid, stage = descriptor.split()
            key = (repo / name).relative_to(root).as_posix()
            assert mode == "100644" and stage == "0" and key not in index
            assert re.fullmatch("[0-9a-f]{40}", oid)
            index[key] = oid
    assert len(index) == 1932
    files, objects, canonical = {}, {}, {}
    line_endings = 0
    for folder, dirs, names in os.walk(root, onerror=error, followlinks=False):
        base = Path(folder)
        for name in dirs.copy():
            child = base / name
            assert not child.is_symlink()
            if child in excluded:
                dirs.remove(name)
        for name in names:
            child = base / name
            info = child.lstat()
            assert stat.S_ISREG(info.st_mode) and not info.st_mode & 0o111 and info.st_nlink == 1
            key = child.relative_to(root).as_posix()
            assert key not in files and len(files) < 1932
            content = changes[child] if child in changes else child.read_bytes()
            files[key] = hashlib.sha256(content).hexdigest()
            objects[key] = blob(content)
            canonical[key] = objects[key]
            if index[key] != objects[key]:
                if child.suffix == ".ps1":
                    assert b"\r\n" in content and blob(content.replace(b"\r\n", b"\n")) == index[key]
                    line_endings += 1
                    canonical[key] = index[key]
                else:
                    assert child in edits and child.suffix == ".csproj"
    assert line_endings == 24 and files.keys() == index.keys()
    assert fingerprint(index) == data["sourceInventoryEvidence"]["original"]["gitObjectsSha256"]
    assert all(p.relative_to(root).as_posix() in files for p in changes)
    result = {"files":len(files), "bytesSha256":fingerprint(files), "gitObjectsSha256":fingerprint(canonical),
              "worktreeGitObjectsSha256":fingerprint(objects)}
    assert result == expected
    return result


def project_exporter(project, change, before):
    assert blob(project) == before
    name = change["package"]
    old = f'Include="{name}" Version="{change["from"]}"'.encode()
    new = f'Include="{name}" Version="{change["to"]}"'.encode()
    assert project.count(old) == 1 and new not in project
    changed = project.replace(old, new)
    assert changed.count(new) == 1 and changed.replace(new, old) == project
    # The full projected Git object inventory must pass before any edit.
    return changed

if not __debug__:
    raise ValueError("qualification requires all input assertions")
root = Path.cwd()
controls = root / ".successor-control"
assert Path(__file__).resolve().parents[2] == controls
assert os.environ["GITHUB_EVENT_NAME"] == "pull_request"
event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
observed = read_control(controls, event)
assert hashlib.sha256((Path(__file__).resolve().parent / "exact-latest-main-peer-proposal.json").read_bytes()).hexdigest() == "e359078b812b3955c3b041941423adde4d27e7a9cd061c889519f8a4e5e47b42"
data = json.loads((Path(__file__).resolve().parent / "exact-latest-main-peer-proposal.json").read_text())
assert data["status"] == "PROPOSED_CURRENT_MAIN_FIXTURE_NOT_ADMITTED"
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

evidence = data["sourceInventoryEvidence"]
observed_inputs = inventory(root, paths, {}, evidence["original"])
changes = {}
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
    if repo == "Legacy.Maliev.AuthService":
        assert data["exporter"] == {"package": "OpenTelemetry.Exporter.Prometheus.AspNetCore",
                                    "from": "1.14.0-beta.1", "to": "1.22.0-beta.1"}
        assert data["exporter"]["package"] not in packages
        patched = project_exporter(patched, data["exporter"], entry["afterBlob"])
    changes[paths[repo] / path] = patched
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
previous = backport["afterBlob"]
for key, start, package in (
    ("freshJwtOverlay", "afterBackportBlob", "System.IdentityModel.Tokens.Jwt"),
    ("freshTokensOverlay", "afterJwtBlob", "Microsoft.IdentityModel.Tokens"),
):
    entry = data[key]
    assert entry["path"] == infra and entry["repository"] == backport["repository"]
    assert entry[start] == previous
    assert entry["version"] == {"package": package, "from": "8.25.0", "to": "8.26.0"}
    patched = apply_exact(patched, entry["version"], previous, entry["afterBlob"])
    previous = entry["afterBlob"]
changes[peer / infra] = patched
assert len(changes) == 3
projected = inventory(root, paths, changes, evidence["prepared"], set(changes))
for file, content in changes.items():
    assert file.write_bytes(content) == len(content)
observed_outputs = inventory(root, paths, {}, evidence["prepared"], set(changes))
assert projected == observed_outputs
for repo, folder in paths.items():
    permitted = sorted(path.relative_to(folder).as_posix() for path in changes if path.is_relative_to(folder))
    assert git(folder, "diff", "--name-only").splitlines() == permitted
    assert not git(folder, "diff", "--cached", "--name-only")
assert not git(root, "diff", "HEAD", "--name-only")
assert read_control(controls, event) == observed
assert set(git(peer, "diff", "--name-only").splitlines()) == {infra, "Legacy.Maliev.AuthService.Api/Legacy.Maliev.AuthService.Api.csproj"}
print("Exact current-main-peer source and 21 source files verified; 21 direct version floors and one BCL security backport in three disposable project files. No peer C# changes, no production grant.")

proof = {
    "status":"EXACT_LATEST_CURRENT_PEER_SOURCE_NOT_ADMITTED",
    "candidateSourceCommit":git(paths["Legacy.Maliev.AccountingService"],"rev-parse","HEAD"),
    "candidateSourceTree":git(paths["Legacy.Maliev.AccountingService"],"rev-parse","HEAD^{tree}"),
    "fixtureHarnessCommit":git(root,"rev-parse","HEAD"),
    **observed,
    "sourceInventoryEvidence":{"original":observed_inputs,"prepared":observed_outputs},
    "manifestSha256":hashlib.sha256((Path(__file__).resolve().parent/"exact-latest-main-peer-proposal.json").read_bytes()).hexdigest(),
    "actualRepositories":[{"repository":name,"commit":git(path,"rev-parse","HEAD")} for name,path in sorted(paths.items())],
    "fixtureHarnessSourceInventory":data["fixtureHarnessSourceInventory"],
    "exactSourceCheckCount":len(data["sourceInventory"]),
    "packageOverlayCount":21,
    "securityBackportCount":1,
    "productionAcceptance":False,
}
with (root/"current-source-proof.json").open("x") as output:
    output.write(json.dumps(proof,indent=2)+"\n")
