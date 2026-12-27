"""Check the restored peer graph and Release artifacts. No authorization or test execution."""

import base64
import hashlib
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

LOCK = Path(__file__).with_name("graph.json")
LOCK_SHA = "edac88e685d9da52a7e833bd4b44d4e6aafb98eea110b33a01c81e7d660cac18"
SOURCE_SHA = "05b7bd9c615dd5c603334a216271c2d595ac9a822ca1edbdb131afdeab69a443"
FEED = "https://api.nuget.org/v3/index.json"
CONTRACTS = "Legacy.Maliev.CompatibilityContracts"
FRAMEWORKS = ["net10.0", "net11.0"]
API_PROJECT = "tools/CommerceCurrentPeer.Tests/Commerce.CurrentPeer.Tests.csproj"
CONTRACT_PROJECT = f".joined-current/{CONTRACTS}/src/{CONTRACTS}/{CONTRACTS}.csproj"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksum(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check_archive(cache, identity):
    directory = cache / identity.lower()
    require(directory.resolve().is_relative_to(cache) and directory.resolve() == directory,
            "unexpected package location")
    name, version = identity.lower().split("/")
    package = directory / f"{name}.{version}.nupkg"
    metadata = read(directory / ".nupkg.metadata")
    require(metadata.get("source") == FEED and metadata.get("version") == 2,
            f"unexpected source for {identity}")
    with package.open("rb") as stream:
        raw = base64.b64encode(hashlib.file_digest(stream, "sha512").digest()).decode()
    require(package.with_suffix(".nupkg.sha512").read_text().strip() == raw,
            f"unexpected archive bytes for {identity}")
    with ZipFile(package) as archive:
        require(archive.namelist().count(".signature.p7s") == 1, f"missing signature for {identity}")
    return {"archive": raw, "content": metadata["contentHash"]}


def project_graph(root, project, report):
    full = root / project
    restore = report["project"]["restore"]
    require(Path(restore["projectPath"]) == full and restore["sources"] == {FEED: {}},
            f"unexpected source or project for {project}")
    require(not report.get("logs") and restore["warningProperties"]["allWarningsAsErrors"] is True
            and restore["restoreAuditProperties"] == {
                "enableAudit": "true", "auditLevel": "low", "auditMode": "all"
            }, f"restore warnings or incomplete audit for {project}")
    refs = []
    for lib in report["libraries"].values():
        if lib["type"] == "project":
            refs.append((full.parent / lib["path"]).resolve().relative_to(root).as_posix())
    targets = {}
    for framework, entries in report["targets"].items():
        targets[framework] = {
            "packages": sorted(k for k, item in entries.items() if item["type"] == "package"),
            "projects": sorted(k for k, item in entries.items() if item["type"] == "project"),
        }
        require(sum(map(len, targets[framework].values())) == len(entries), "unknown asset type")
    frameworks = report["project"]["frameworks"]
    require(set(frameworks) == set(targets) and
            all(row.get("targetAlias") == key for key, row in frameworks.items()),
            f"framework alias mismatch in {project}")
    requests = {k: v.get("dependencies", {}) for k, v in frameworks.items()}
    return {"file": sha(full), "requests": requests, "targets": targets, "references": sorted(refs)}


def verify_graph(root, cache, lock):
    projects = {row["project"]: row["sha256"] for row in lock["projects"]}
    require(lock["schema"] == 1 and len(projects) == len(lock["projects"]) == 15,
            "duplicate or incomplete project pins")
    assets = {(root / p).parent / "obj/project.assets.json": p for p in projects}
    require(len(assets) == 15 and set(root.rglob("project.assets.json")) == set(assets),
            "incomplete project inventory")
    graph, packages, downloads = {}, {}, {}
    for path, project in assets.items():
        report = read(path)
        require([Path(p) for p in report["packageFolders"]] == [cache], "wrong package cache")
        row = project_graph(root, project, report)
        require(checksum(row) == projects[project], f"dependency drift in {project}")
        graph[project] = row
        used = {p for t in row["targets"].values() for p in t["packages"]}
        libs = report["libraries"]
        require(used == {k for k, v in libs.items() if v["type"] == "package"},
                "package outside declared targets")
        for identity in sorted(used):
            if identity not in packages:
                packages[identity] = check_archive(cache, identity)
            require(libs[identity]["path"] == identity.lower()
                    and libs[identity]["sha512"] == packages[identity]["content"],
                    f"content mismatch for {identity}")
        for target in report["project"]["frameworks"].values():
            for pack in target.get("downloadDependencies", []):
                name = pack["name"].lower() + "/10.0.15"
                require(pack["version"] == "[10.0.15, 10.0.15]" and name in lock["downloadPacks"],
                        "unexpected SDK targeting pack")
                if name not in downloads:
                    downloads[name] = check_archive(cache, name)["archive"]
    require(len(packages) == 178 and checksum(packages) == lock["packagesSha256"],
            "resolved package bytes differ from the reviewed graph")
    require(downloads == lock["downloadPacks"], "targeting pack archive mismatch")
    return {"projects": graph, "packages": packages, "downloadPacks": downloads}


def check_list(data, project, vulnerable):
    def inspect(item):
        if isinstance(item, dict):
            for key, value in item.items():
                require(key not in ("errors", "problems", "vulnerabilities") or not value,
                        "NuGet reported a problem")
                inspect(value)
        elif isinstance(item, list):
            for value in item:
                inspect(value)

    inspect(data)
    flag = "--vulnerable " if vulnerable else ""
    require(type(data["version"]) is int and data["version"] == 1
            and data["parameters"] == flag + "--include-transitive",
            "unexpected package-list mode")
    entry, = data["projects"]
    require(Path(entry["path"]) == project, "unexpected package-list project")
    if vulnerable:
        require(data.get("sources") == [FEED] and not entry.get("frameworks"),
                "incomplete or non-clean vulnerability check")
    return entry


def builds(root, out, graph):
    outputs = {}
    for role, project in (("joined", API_PROJECT), ("contracts", CONTRACT_PROJECT)):
        path = root / project
        check_list(read(out / f"{role}-vulnerabilities.json"), path, True)
        data = check_list(read(out / f"{role}-packages.json"), path, False)
        targets = graph["projects"][project]["targets"]
        require(sorted(f["framework"] for f in data["frameworks"]) == sorted(targets),
                "missing or repeated framework")
        for item in data["frameworks"]:
            tfm = item["framework"]
            top = item["topLevelPackages"]
            requested = graph["projects"][project]["requests"][tfm]
            require(sorted(p["id"] for p in top) == sorted(requested), "direct package mismatch")
            packages = top + item.get("transitivePackages", [])
            actual = sorted(p["id"] + "/" + p["resolvedVersion"] for p in packages)
            require(top and actual == targets[tfm]["packages"], "package list disagrees with assets")
            if role == "contracts":
                require(any(p["id"] == "Microsoft.EntityFrameworkCore" and
                            p["resolvedVersion"] == "10.0.16" for p in top), "missing Contracts EF")
        log = (out / f"{role}-build.log").read_text()
        lines = {line.strip() for line in log.splitlines()}
        require({"Build succeeded.", "0 Warning(s)", "0 Error(s)"} <= lines,
                "missing clean build output")
    for project in graph["projects"]:
        path = root / project
        for target in FRAMEWORKS if project == CONTRACT_PROJECT else ["net11.0"]:
            dll = path.parent / "bin/Release" / target / (path.stem + ".dll")
            outputs[dll.relative_to(root).as_posix()] = sha(dll)
    return outputs


def verify(root, cache, out, phase):
    require(sha(root / "peer-v3-source.json") == sha(out / "peer-v3-source.json") == SOURCE_SHA,
            "source comparison receipt mismatch")
    require(sha(LOCK) == LOCK_SHA, "reviewed graph changed")
    refs = read(out / "defaults-local-reference.json")["Items"]["ProjectReference"]
    require([Path(item["FullPath"]) for item in refs] == [root / CONTRACT_PROJECT],
            "wrong Contracts project reference")
    graph = verify_graph(root, cache, read(LOCK))
    for stage in ("joined", "union"):
        path = out / f"resolved-{stage}-inventory.json"
        if stage == phase:
            with path.open("x") as stream:
                json.dump(graph, stream, sort_keys=True, indent=2)
                stream.write("\n")
            return
        require(read(path) == graph, f"graph changed since {stage} restore")
    require(phase == "built", "unknown phase")
    result = {"schema": 5, "sdk": "11.0.100", "sourceSha256": SOURCE_SHA, "lockSha256": LOCK_SHA,
              "graphSha256": checksum(graph), "releaseSha256": builds(root, out, graph),
              "nativeTests": False, "admissionGranted": False, "deploymentAuthorized": False}
    with (out / "compile-proof.json").open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    stage, dest = sys.argv[1:]
    verify(Path.cwd(), Path(os.environ["NUGET_PACKAGES"]).resolve(), Path(dest), stage)
    print(f"Verified {stage} graph. Compile and package evidence only.")
