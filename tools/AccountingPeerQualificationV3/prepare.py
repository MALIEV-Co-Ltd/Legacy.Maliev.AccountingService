"""Stage the exact Accounting current-peer sources. No execution or admission authority."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "AccountingNet11CompileAuditV4"
MANIFEST = "c1f0d0939aeb544532aae7937923777642cce4223e2b50e94a6a1a9ec864d968"
HARNESS = "CommerceCurrentPeerHarness"
DEFAULTS = "Legacy.Maliev.ServiceDefaults"
AUTH = "Legacy.Maliev.AuthService"
ACCOUNTING = "Legacy.Maliev.AccountingService"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def git(folder, *args):
    return subprocess.check_output(
        ["git", "-C", str(folder), *args], text=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
    ).strip()


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def pinned(path, digest):
    raw = path.read_bytes()
    check(hashlib.sha256(raw).hexdigest() == digest, f"manifest mismatch: {path.name}")
    return json.loads(raw)


def read_plan():
    plan = pinned(HERE / "peer-source.json", MANIFEST)
    old = pinned(BASE / "exact-fresh-main-peer-proposal-v2.json", plan["baseline"]["manifestSha256"])
    prior = {r["repository"]: r["commit"] for r in old["repositories"]}
    prior[HARNESS] = old["fixtureHarnessCommit"]
    sources = {r["repository"]: r for r in plan["sources"]}
    check(len(sources) == 6 and sources.keys() == prior.keys(), "wrong graph membership")
    changed = {k for k in prior if prior[k] != sources[k]["commit"]}
    check(changed == {DEFAULTS}, "only Defaults may advance from the V2 fixture")
    check(sources[ACCOUNTING]["tree"] == old["exactCandidateSourceTree"], "Accounting drift")
    return plan, old


def control_identity(plan):
    root = HERE.parents[1]
    check(git(root, "rev-parse", "--show-toplevel") == str(root), "control root mismatch")
    parent = plan["baseline"]["control"]
    check(git(root, "show", "-s", "--format=%P", "HEAD") == parent, "wrong control baseline")
    additions = {f"A\ttools/{HERE.name}/{p}" for p in (
        "prepare.py", "peer-source.json", "test_prepare.py", "README.md",
    )}
    changes = git(root, "diff", "--no-renames", "--name-status", parent, "HEAD")
    check(set(changes.splitlines()) == additions, "unexpected control delta")
    check(not git(root, "status", "--porcelain", "--untracked-files=all", "--ignored=matching"),
          "unclean source control")
    return {"commit": git(root, "rev-parse", "HEAD"), "tree": git(root, "rev-parse", "HEAD^{tree}")}


def paths(root, plan):
    return {r["repository"]: root if r["repository"] == HARNESS
            else root / ".joined-current" / r["repository"] for r in plan["sources"]}


def verify_clean(root, plan):
    folders = paths(root, plan)
    other = sorted(f"?? .joined-current/{k}/" for k in folders if k != HARNESS)
    for item in plan["sources"]:
        name = item["repository"]
        path = folders[name]
        check(path.is_dir() and path.resolve() == path and (path / ".git").is_dir(),
              f"expected a separate checkout for {name}")
        check(git(path, "rev-parse", "--show-toplevel") == str(path), f"{name} root mismatch")
        check(git(path, "rev-parse", "HEAD", "HEAD^{tree}").splitlines()
              == [item["commit"], item["tree"]], f"{name} source mismatch")
        files = git(path, "status", "--porcelain", "--untracked-files=all", "--ignored=matching")
        check(sorted(files.splitlines()) == (other if name == HARNESS else []),
              f"unexpected workspace changes in {name}")
    return folders


def check_inventory(folders, plan, old):
    for row in old["fixtureHarnessSourceInventory"] + old["sourceInventory"]:
        path = folders[row.get("repository", HARNESS)] / row["path"]
        check(blob(path.read_bytes()) == row["blob"], f"source mismatch: {path.name}")
    project = plan["defaultsProject"]
    data = (folders[DEFAULTS] / project["path"]).read_bytes()
    check(blob(data) == project["blob"], "Defaults project mismatch")
    marker = b'Include="Microsoft.Bcl.Cryptography" Version="11.0.1"'
    previous = marker.replace(b"11.0.1", b"10.0.16")
    check(data.count(marker) == 1 and blob(data.replace(marker, previous)) == project["previousBlob"],
          "unexpected change to the Defaults project")


def replace_once(data, before, after):
    check(data.count(before) == 1 and after not in data, "ambiguous package edit")
    result = data.replace(before, after)
    check(result.replace(after, before) == data, "package edit is not reversible")
    return result


def version(data, change):
    def reference(key):
        return 'Include="{}" Version="{}"'.format(change["package"], change[key]).encode()
    return replace_once(data, reference("from"), reference("to"))


def overlays(folders, old):
    """Reuse the exact V2 project bytes without importing or rewriting the V2 control."""
    changes = {}
    for row in old["packageOnlyOverlay"]:
        key = row["repository"], row["path"]
        data = (folders[key[0]] / key[1]).read_bytes()
        check(blob(data) == row["beforeBlob"], "unexpected API project")
        for change in row["versions"]:
            data = version(data, change)
        check(blob(data) == row["afterBlob"], "wrong API package set")
        changes[key] = data

    backport = old["securityBackport"]
    path = backport["path"]
    data = (folders[AUTH] / path).read_bytes()
    check(blob(data) == backport["beforeBlob"], "unexpected Auth infrastructure project")
    anchor = b'    <PackageReference Include="Google.Apis.Auth" Version="1.78.0" />\n'
    addition = b'    <PackageReference Include="Microsoft.Bcl.Cryptography" Version="10.0.16" />\n'
    data = replace_once(data, anchor, addition + anchor)
    check(blob(data) == backport["afterBlob"], "wrong Auth backport")
    for name in ("freshJwtOverlay", "freshTokensOverlay"):
        data = version(data, old[name]["version"])
        check(blob(data) == old[name]["afterBlob"], f"wrong {name} result")
    changes[AUTH, path] = data
    return changes


def prepare(source, output):
    plan, old = read_plan()
    identity = control_identity(plan)
    inputs = verify_clean(source, plan)
    check_inventory(inputs, plan, old)
    check(not output.exists() and not output.is_symlink(), "output must be new")
    check(not output.is_relative_to(source) and not output.is_relative_to(HERE.parents[1]),
          "output must be separate from the fixture and control")
    with TemporaryDirectory(dir=output.parent) as temp:
        root = Path(temp) / "fixture"
        copies = paths(root, plan)
        # The harness is the parent checkout. Create it before the five nested clones.
        for name in [HARNESS, *sorted(set(inputs) - {HARNESS})]:
            git(output.parent, "clone", "-q", "--no-checkout", "--no-hardlinks",
                str(inputs[name]), str(copies[name]))
            git(copies[name], "checkout", "-q", "--detach", git(inputs[name], "rev-parse", "HEAD"))
        verify_clean(root, plan)
        check_inventory(copies, plan, old)
        changes = overlays(copies, old)
        modified = []
        for (name, path), data in sorted(changes.items()):
            file = copies[name] / path
            modified.append({"repository": name, "path": path, "beforeBlob": blob(file.read_bytes()),
                             "afterBlob": blob(data), "sha256": hashlib.sha256(data).hexdigest()})
            file.write_bytes(data)
            check(file.read_bytes() == data, "incomplete package edit")
        for name, copy in copies.items():
            expected = sorted(path for repo, path in changes if repo == name)
            check(git(copy, "diff", "--name-only", "HEAD").splitlines() == expected,
                  f"unexpected project delta in {name}")
        proof = {
            "status": "PEER_V3_DISPOSABLE_SOURCE_ONLY_NOT_ADMITTED",
            "control": identity, "manifestSha256": MANIFEST, "baseline": plan["baseline"],
            "sources": plan["sources"], "modifiedProjects": modified,
            "fixtureChecks": len(old["fixtureHarnessSourceInventory"]),
            "sourceChecks": len(old["sourceInventory"]),
            "packageVersionChanges": sum(len(r["versions"]) for r in old["packageOnlyOverlay"]) + 2,
            "securityBackports": 1, "executionAuthorized": False,
            "productionAcceptance": False, "deploymentAuthorized": False,
        }
        (root / "peer-v3-source.json").write_text(json.dumps(proof, indent=2) + "\n")
        verify_clean(source, plan)
        check(not output.exists(), "output appeared during preparation")
        root.rename(output)
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        prepare(args.fixture.resolve(strict=True), args.output.parent.resolve(strict=True) / args.output.name)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"Source preparation refused: {error}\n")
