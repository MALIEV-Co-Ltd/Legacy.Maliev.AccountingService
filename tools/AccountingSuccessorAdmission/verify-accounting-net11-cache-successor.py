"""Run original nine-case receipt verifier using exact observed successor provenance."""
import importlib.util
import json
import pathlib
import re
import subprocess
import sys

root = pathlib.Path.cwd()
manifest = json.loads((pathlib.Path(__file__).resolve().parent / "exact-historical-successor-proposal.json").read_text())
path = root / ".joined-public/Legacy.Maliev.ServiceDefaults"
head = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
records = manifest["candidateReferences"]
references = {}
for entry in records:
    if set(entry) != {"repository", "commit"} or entry["repository"] in references or not re.fullmatch(r"[0-9a-f]{40}", entry["commit"]):
        raise SystemExit("Duplicate or malformed exact candidate record")
    references[entry["repository"]] = entry["commit"]
if len(references) != 5 or head != references.get("Legacy.Maliev.ServiceDefaults"):
    raise SystemExit("Defaults exact candidate identity mismatch")
spec = importlib.util.spec_from_file_location("historical_verifier", root / "scripts/verify-defaults-cache-compat-results.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
result_root = pathlib.Path(sys.argv[1])
proof = module.verify(result_root)
# The historical verifier is used only for its strict counters, names, build and raw hashes.
proof["historicalVerifierExpectedCommit"] = proof.pop("defaultsCommit")
proof["defaultsCommit"] = head
proof["runtimeTarget"] = "net11.0"
proof["independentAdmission"] = "pending"
(result_root / "defaults-cache-successor-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
print(json.dumps(proof))
