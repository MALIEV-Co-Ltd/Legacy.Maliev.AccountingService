# Accounting .NET 11 peer compilation

This diagnostic checks whether the exact Accounting source from [#114](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/114) compiles with the five nested checkouts and reviewed disposable project edits described in [#170](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/170). It builds the fixture and both Contracts targets without invoking a test runner. The protected branch, original qualification lanes, manual decisions and deployment controls remain unchanged.

The [previous comparison](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/166) used ServiceDefaults `322b973e`. The [immutable source verifier](../AccountingPeerQualificationV3/peer-source.json) uses `a13ac5fa`. This moves Microsoft.Bcl.Cryptography from 10.0.16 to 11.0.1 in five project inventories. The Auth infrastructure backport still resolves 10.0.16. Keep the earlier 177-version graph and the new 178-version graph distinct.

## Reproduce in isolation

Start with a clean, disposable Linux checkout of the V3 verifier at `059781e3db88c1f184a829bcbe64cdb63d01c28b` with its parent, in `$selector`. Follow [its checkout instructions](../AccountingPeerQualificationV3/README.md) for the six clean Git trees at `$inputs`. Keep the diagnostic in a separate checkout at `$diagnostic`. Set `$work` to an empty private directory outside both checkouts. Use .NET SDK 11.0.100, Git and Python 3.11 or later.

```bash
set -euo pipefail
control="$diagnostic/tools/AccountingPeerCompileV5"
python3 -B "$selector/tools/AccountingPeerQualificationV3/prepare.py" "$inputs" "$work/fixture"
export PEER_BUILD="$work/fixture" PEER_PROOF="$work/proof"
export NUGET_PACKAGES="$work/packages" NUGET_HTTP_CACHE_PATH="$work/http"
export DOTNET_CLI_UI_LANGUAGE=en-US DOTNET_PROCESSOR_COUNT=1
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
export UseSharedCompilation=false BuildInParallel=false
mkdir "$PEER_PROOF"
cd "$PEER_BUILD"
bash "$control/compile.sh" "$PEER_PROOF" restore
bash "$control/compile.sh" "$PEER_PROOF" compile
python3 -B "$control/test_verify.py" -v
```

The last command runs offline Python regression cases against the real build. The hosted diagnostic runs only restore, compilation, package checks and evidence collection. The SDK build uses the local project selector from #166. Its values apply to MSBuild evaluations and package list commands only. The workflow verifies the actual GitHub event separately.

## Read the evidence

Compare `resolved-joined-inventory.json` and `resolved-union-inventory.json` before and after restoring Contracts separately. Both must match the independently recorded [graph](graph.json) and the final build. The [verifier](verify.py) computes each project digest from its project file SHA-256, exact direct dependency requests, target packages, target project identities and relative project paths. It computes the package digest from each ID/version, raw archive SHA-512 and NuGet content SHA-512. All digests use SHA-256 of compact, sorted UTF-8 JSON. The two SDK reference downloads are tracked separately. The project list names each project and labels its SHA-256 digest explicitly. Map the disposable build directory to `/_/AccountingPeers` and the package cache to `/_/NuGet`. The test SDK supplies a C# entry point from the package cache. Mapping both paths keeps the generated source location consistent across checkouts.

All 15 restores use warnings as errors and audit all dependency levels at low severity. The extra package-list checks cover only the joined root and the two Contracts targets. These expose 125 and 11 unique versions respectively, 132 in total. Other restored dependencies are covered by the restore audits. The final report records the hashes of 16 Release assemblies. Preserve the original attempts, advisories, graphs and archived logs separately.

Compare `releaseSha256` from two separate checkouts to confirm whether their 16 outputs are byte-identical. The verifier checks the graph and records the observed assemblies for each run.

A successful result confirms this pinned fixture only. The workflow does not obtain credentials for other services, access live data, run a host, start a database, publish, authorize native tests or grant admission. The separate package-only and native proofs remain necessary. Never merge this diagnostic into the protected source.
