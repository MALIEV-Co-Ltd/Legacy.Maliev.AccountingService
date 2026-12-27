"""Inspect the immutable Accounting inputs and the existing workflow catalog.

This tool only reads local files and local Git objects. It cannot trigger a job,
admit a financial graph, issue an authorization or update a repository.
"""
import argparse
import fnmatch
import hashlib
import json
from pathlib import Path
import subprocess
from xml.etree import ElementTree

PINS_SHA256 = "5a36d541949401de8b3fe65e40260d71100e35d78e5e6e0c3b001ddeb614a382"
GRAPH = "tools/AccountingSuccessorGraph/"
WORKFLOWS = ".github/workflows/"
ATOMIC = WORKFLOWS + "atomic-protocol-validation.yml"
SHARED = WORKFLOWS + "_build-and-test.yml"
MATRIX = WORKFLOWS + "payment-date-currency.yml"
PROJECT = "Legacy.Maliev.AccountingService."
PRODUCTION = tuple(PROJECT + suffix + "/" for suffix in ("Api", "Application", "Domain", "Data"))
ROOT_INPUTS = ("directory.build.*", "directory.packages.*", "global.json", "nuget.config", "*.slnx")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parse(raw):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate record field")
        return result

    def invalid(value):
        raise ValueError("Non-finite number")

    require(isinstance(raw, bytes) and 0 < len(raw) <= 2_000_000, "Metadata size")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid)


def pins():
    raw = Path(__file__).with_name("inputs.json").read_bytes()
    require(digest(raw) == PINS_SHA256, "Changed input ledger")
    return parse(raw)


def blob_content(name, data, entry):
    """Check the Git object identity, tolerating only the exact declared CRLF conversion."""
    if name.endswith(".ps1"):
        original = data.replace(b"\r\n", b"\n")
        require(data in (original, original.replace(b"\n", b"\r\n")), "Mixed line endings")
        data = original
    oid = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    require(entry == "100644 blob " + oid, "File content")
    return data


def checkout(root, expected):
    """Bind HEAD, the entire index and all worktree bytes, without loading project code."""
    root = Path(root).absolute()
    require(root.resolve() == root and root.is_dir(), "Require canonical checkout root")

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "--no-optional-locks", "-C", root,
             "-c", "core.fsmonitor=false", *args], timeout=30
        )

    require(git("rev-parse", "--show-toplevel").decode().rstrip("\n") == str(root), "Wrong repository")
    revision = [expected["head"], expected["tree"]]
    require(git("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines() == revision, "Revision")
    listing = git("ls-tree", "-rz", "HEAD")
    require(digest(listing) == expected["treeListingSHA256"], "Tracked tree")
    items = listing.removesuffix(b"\0").split(b"\0")
    require(len(items) == expected["entries"], "File count")
    entries = {}
    for item in items:
        meta, name = item.decode().split("\t", 1)
        require(meta.startswith("100644 blob ") and name not in entries, "Invalid entry")
        entries[name] = meta
    expected_index = b"".join(
        f"H 100644 {entries[key].split()[-1]} 0\t{key}\0".encode() for key in sorted(entries)
    )
    # Require stage zero and all ordinary tracked flags, including paths which
    # would otherwise be hidden by assume-unchanged or skip-worktree.
    require(git("ls-files", "--stage", "-v", "-z") == expected_index, "Unexpected index or flags")
    seen = set()
    pending = [root]
    while pending:
        parent = pending.pop()
        for path in parent.iterdir():
            if path == root / ".git":
                continue
            require(not path.is_symlink(), "Unexpected link")
            if path.is_dir():
                pending.append(path)
                continue
            key = path.relative_to(root).as_posix()
            require(path.is_file() and key in entries, "Unexpected file")
            require(not path.stat().st_mode & 0o111, "Unexpected executable mode")
            seen.add(key)
            blob_content(key, path.read_bytes(), entries[key])
    require(seen == entries.keys(), "Missing tracked path")
    require(not git("status", "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=all"),
            "Uncommitted change")
    require(git("rev-parse", "HEAD").decode().strip() == revision[0], "Moved checkout")
    return entries


def changed(left, right):
    return {key for key in left.keys() | right.keys() if left.get(key) != right.get(key)}


def production(items):
    return {key: value for key, value in items.items()
            if key.startswith(PRODUCTION) or ("/" not in key and
                any(fnmatch.fnmatchcase(key.lower(), pat) for pat in ROOT_INPUTS))}


def check_producer(trees, policy):
    before = production(trees["producer"])
    after = production(trees["subject"])
    require(before == production(trees["main"]) and after == production(trees["integration"]),
            "Unexpected producer or integration delta")
    require(before.keys() == after.keys() and len(before) == 122, "Protected input set")
    delta = changed(before, after)
    differences = [{"path": k, "old": before[k], "candidate": after[k]} for k in sorted(delta)]
    require(differences == policy["changedInputs"] and len(differences) == 7, "Protected input delta")
    same = {k: v for k, v in before.items() if k not in delta}
    require(len(same) == policy["unchangedInputCount"] == 115, "Protected input count")
    exact = json.dumps(same, separators=(",", ":"), sort_keys=True).encode()
    require(digest(exact) == policy["unchangedInputsSha256"], "Protected input identity")


def compare(roots, trees, ledger):
    """Reconcile the actual nine controls, including the draft-only policy test."""
    def read(role, path):
        return blob_content(path, (roots[role] / path).read_bytes(), trees[role][path])

    original = trees["main"]
    source = trees["subject"]
    draft = trees["integration"]
    raw = read("integration", GRAPH + "graph-envelope.json")
    require(digest(raw) == ledger["graph"], "Graph envelope")
    graph = parse(raw)
    roles = ledger["roles"]
    require(graph["sourceCandidate"] == {"commit": roles["subject"]["head"], "tree": roles["subject"]["tree"]},
            "Graph subject")
    require(graph["historical"]["producer"] == roles["producer"]["head"] and
            graph["historical"]["originalMain"] == roles["main"]["head"], "History")
    require(graph["status"] == "PROPOSED_NOT_ADMITTED", "Original review status")
    policy = graph["protectedProducer"]
    check_producer(trees, policy)
    changes = graph["qualifiedSourceChanges"]
    require(len(changes) == len(changed(original, source)) == 38 and
            {c["path"] for c in changes} == changed(original, source), "Source delta")
    for row in changes:
        path = row["path"]
        require(source[path] == "100644 blob " + row["newGitBlob"] and
                digest(read("main", path)) == row["oldSha256"] and
                digest(read("subject", path)) == row["newSha256"], "Changed file")
    added = set(graph["allowedIntegrationAdded"])
    require(len(added) == 8 and added == draft.keys() - source.keys() and
            graph["allowedIntegrationModified"] == [ATOMIC] and changed(source, draft) == added | {ATOMIC},
            "Integration control delta")
    require(GRAPH + "test-sole-owner-policy.py" in added and
            b"test-sole-owner-policy.py" in read("integration", ATOMIC), "Policy test")
    immutable = policy["immutableFiles"]
    require(len({row["path"] for row in immutable}) == len(immutable) == 15, "Immutable controls")
    for row in immutable:
        path = row["path"]
        archived = GRAPH + "historical-atomic-protocol-validation.yml" if path == ATOMIC else path
        require(digest(read("main", path)) == digest(read("subject", path)) ==
                digest(read("integration", archived)) == row["sha256"], "Historical controls")
    common = {row["repository"].removeprefix("Legacy.Maliev."): row["commit"]
              for row in graph["candidateBuildReferences"]}
    require(common == ledger["buildPins"], "Build dependency drift")
    for role, framework in (("main", "net10.0"), ("subject", "net11.0"), ("integration", "net11.0")):
        for suffix in ("Api", "Application", "Data", "Domain", "Tests"):
            name = PROJECT + suffix
            project = ElementTree.fromstring(read(role, f"{name}/{name}.csproj"))
            require([e.text for e in project.iter("TargetFramework")] == [framework] and
                    not project.findall(".//TargetFrameworks"), "Target framework")
    return {"changedInputs": 7, "unchangedInputs": 115, "immutableFiles": len(immutable),
            "sourceChanges": len(changes), "integrationChanges": len(added) + 1}


def catalog(registry, ledger):
    """Project only registered read-only workflows present at both reviewed revisions."""
    require(type(registry.get("total_count")) is int and isinstance(registry["workflows"], list)
            and registry["total_count"] == len(registry["workflows"]), "Incomplete catalog")
    current = {}
    ids = set()
    for row in registry["workflows"]:
        path, identifier = row["path"], row["id"]
        require(isinstance(path, str) and path and type(identifier) is int and identifier > 0,
                "Workflow record")
        require(path not in current and identifier not in ids, "Ambiguous workflow")
        ids.add(identifier)
        current[path] = row
    chosen = {}
    for path, expected in ledger["workflows"].items():
        row = current.get(path)
        require(row and row["id"] == expected["id"] and row["state"] == "active", "Workflow drift")
        chosen[path] = row["id"]
    return chosen


def check_events(roots, ledger):
    """Match byte-for-byte definitions. Only ci-main calls the original reusable build."""
    names = set()
    for path, workflow in ledger["workflows"].items():
        for role in ("main", "subject", "integration"):
            raw = (roots[role] / path).read_bytes()
            key = "main" if role == "main" else "subject"
            require(digest(raw) == workflow[key], "Unrecognized workflow")
            require(raw.splitlines().count(b"  workflow_dispatch:") == 1, "Dispatch surface")
        lanes = workflow["lanes"]
        require(not names.intersection(lanes), "Ambiguous lane")
        names.update(lanes)
        require(len(lanes) == (2 if path == MATRIX else 1), "Job count")
        if path == WORKFLOWS + "ci-main.yml":
            require(lanes == ["ordinary"] and ("    uses: ./" + SHARED).encode() in raw.splitlines(),
                    "Ordinary build wrapper")
            path = SHARED
            raw = (roots["subject"] / path).read_bytes()
            require(digest(raw) == ledger["sharedWorkflow"] == digest((roots["integration"] / path).read_bytes()),
                    "Reusable build")
        require(raw.count(ledger["action"].encode()) == 1 and raw.count(b"dotnet-version: 11.0.100") == 1,
                "Validation action")
        for repo, commit in ledger["buildPins"].items():
            binding = "repository: MALIEV-Co-Ltd/Legacy.Maliev." + repo + "\n          ref: " + commit + "\n"
            require(raw.count(binding.encode()) == 1, "Package producer")
    require(len(ledger["workflows"]) == 21 and len(names) == 22, "Expected 21 workflows and 22 jobs")
    return names


def job(label, path, workflow_id):
    """Translate the comparison labels to the exact API names, including both matrix rows."""
    name = "validate"
    zone = "UTC" if label == "master-source-strings" else None
    if path == MATRIX:
        suffix = label.removeprefix("payment-date-currency-")
        zone = {"utc": "UTC", "bangkok": "Asia/Bangkok"}[suffix]
        name = f"validate ({zone}, {suffix})"
    elif label == "ordinary":
        name = "validate / validate"
    return {"workflowId": workflow_id, "path": path, "jobName": name, "timezone": zone}


def project(roots, registry):
    ledger = pins()
    require(roots.keys() == ledger["roles"].keys(), "Checkout roles")
    trees = {k: checkout(root, ledger["roles"][k]) for k, root in roots.items()}
    comparison = compare(roots, trees, ledger)
    workflows = catalog(parse(registry), ledger)
    names = check_events(roots, ledger)
    for role, root in roots.items():
        require(checkout(root, ledger["roles"][role]) == trees[role], "Input drift during comparison")
    return {
        "schema": 1,
        "result": "SOURCE_COMPARISON_ONLY",
        "inputsSHA256": PINS_SHA256,
        "registrySHA256": digest(registry),
        "repository": ledger["repo"],
        "repositoryId": ledger["repositoryId"],
        "roles": ledger["roles"],
        "branch": ledger["sourceBranch"],
        "event": "workflow_dispatch",
        "workflowIds": workflows,
        "laneLabels": sorted(names),
        "jobs": {label: job(label, path, workflows[path])
                 for path, row in ledger["workflows"].items() for label in row["lanes"]},
        "comparison": comparison,
        "nativeExecuted": False,
        "nativeExecutionAuthorized": False,
        "admissionGranted": False,
        "publicationAuthorized": False,
        "deploymentAuthorized": False,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    roles = tuple(pins()["roles"])
    for name in roles + ("registry",):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    roots = {k: getattr(args, k).resolve(strict=True) for k in roles}
    try:
        print(json.dumps(project(roots, args.registry.read_bytes()), sort_keys=True, indent=2))
    except (OSError, ValueError, KeyError, AttributeError, IndexError, TypeError, subprocess.SubprocessError) as error:
        cli.exit(1, f"Source comparison failed ({type(error).__name__}). No authorization.\n")


if __name__ == "__main__":
    main()
