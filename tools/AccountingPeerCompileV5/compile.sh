#!/usr/bin/env bash
# Compile the prepared, disposable #170 fixture. Never start a service or test host.
set -euo pipefail

control="$(cd "$(dirname "$0")" && pwd)"
out="${1:?missing empty proof directory}"
phase="${2:?missing phase}"
fixture=tools/CommerceCurrentPeer.Tests/Commerce.CurrentPeer.Tests.csproj
export MalievWorkspaceRoot="$PWD/.joined-current"
defaults=Legacy.Maliev.ServiceDefaults
contracts=Legacy.Maliev.CompatibilityContracts
default_project="$MalievWorkspaceRoot/$defaults/src/$defaults/$defaults.csproj"
contract_project="$MalievWorkspaceRoot/$contracts/src/$contracts/$contracts.csproj"

test "$(dotnet --version)" = 11.0.100
test -d "$out" && test -f peer-v3-source.json
echo '05b7bd9c615dd5c603334a216271c2d595ac9a822ca1edbdb131afdeab69a443  peer-v3-source.json' | sha256sum --check

# Preserve #166's local-project graph. The shared Defaults project selects its
# reviewed Contracts reference by MSBuild property. Keep the actual event intact.
# The test SDK contributes its entry-point source from the package cache.
# Encode the separator so MSBuild receives both compiler mappings together.
options=(-p:GITHUB_ACTIONS=false -p:UseLocalMalievDependencies=true -p:TreatWarningsAsErrors=true
         "-p:PathMap=$PWD=/_/AccountingPeers%2C${NUGET_PACKAGES:?}=/_/NuGet" -p:Deterministic=true
         -warnaserror -m:1 -p:UseSharedCompilation=false --disable-build-servers)
restore=(--configfile "$PWD/nuget.config" --disable-parallel --no-http-cache --force
         -p:NuGetAudit=true -p:NuGetAuditMode=all -p:NuGetAuditLevel=low)
case "$phase" in
  restore)
    test ! -e "${NUGET_PACKAGES:?missing private package directory}"
    test -z "$(ls -A "$out")"
    cp peer-v3-source.json "$out/"
    dotnet --info > "$out/sdk.txt"
    dotnet restore "$fixture" "${options[@]}" "${restore[@]}" | tee "$out/joined-restore.log"
    dotnet msbuild "$default_project" -nologo -p:TargetFramework=net11.0 -p:GITHUB_ACTIONS=false \
      -p:MalievWorkspaceRoot="$MalievWorkspaceRoot" -getItem:ProjectReference > "$out/defaults-local-reference.json"
    ;;
  compile)
    python3 -B "$control/verify.py" joined "$out"
    dotnet restore "$contract_project" "${options[@]}" "${restore[@]}" | tee "$out/contracts-restore.log"
    python3 -B "$control/verify.py" union "$out"
    dotnet build "$fixture" -c Release --no-restore "${options[@]}" | tee "$out/joined-build.log"
    dotnet build "$contract_project" -c Release --no-restore "${options[@]}" | tee "$out/contracts-build.log"
    for role in joined contracts; do
      project="$fixture"
      if [[ $role == contracts ]]; then project="$contract_project"; fi
      # The package-list command re-evaluates MSBuild conditions and does not
      # accept -p properties. Scope the same project selector to these reads.
      report=(dotnet list "$project" package --include-transitive --format json --output-version 1 --no-restore)
      env GITHUB_ACTIONS=false UseLocalMalievDependencies=true "${report[@]}" > "$out/$role-packages.json"
      env GITHUB_ACTIONS=false UseLocalMalievDependencies=true "${report[@]}" --vulnerable > "$out/$role-vulnerabilities.json"
    done
    python3 -B "$control/verify.py" built "$out"
    ;;
  *) echo 'Expected restore or compile' >&2; exit 2 ;;
esac
