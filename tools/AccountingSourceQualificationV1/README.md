# Accounting .NET 11 source and validation inputs

This offline tool compares the exact original producer, protected source, .NET 11 source and policy integration for [#98](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/issues/98). It checks their contents against the [pinned identities](inputs.json) and the [#114](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/114) graph. Keep the tool on its separate review branch. Do not merge it into the service, alter #114, or use it to trigger a run.

## Scope

| Role | Commit | What is compared |
| --- | --- | --- |
| Original producer | `6c668ea8a16cbc14ba92d5a17f9fe04d85826eed` | 352 files, original protected build and source inputs |
| Protected main at review | `04780ec77eb451a1fa103dc7488d1cdc1435c51d` | 353 files, five .NET 10 projects |
| Literal .NET 11 source | `2c7d2fe512a34b11151f1337313ab2529e7c8ca0` | 353 files, five .NET 11 projects, 38 changes from main |
| Draft integration | `6d4dfdc54d65dbd840c7a81ee9ab33b3d7d56ed1` | 361 files, eight new controls and one changed workflow |

The producer and main agree on all 122 protected inputs. The source retains 115 and changes seven. The same seven changes apply to the integration. The original 15 immutable files include the atomic workflow, preserved at its exact historical location within the graph controls in the integration. Its separate successor must include the sole-owner policy test.

The 21 no-input validation workflow definitions are active in the reviewed catalog. The ordinary entry point is `ci-main.yml`, which calls the exact reusable `_build-and-test.yml` job. The 20 focused definitions include two distinct payment date jobs. The 22 jobs use SDK 11.0.100 with the original reviewed Defaults and Contracts. The current-peer fixture in [#172](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/172) has its own pins. No publisher, IAM, native financial, atomic successor or ordinary validation job is invoked here.

The master-string and payment-date verifiers check the actual GitHub event SHA against the checkout. A pull request's synthetic merge and an external controller dispatch each have their own identity. The original workflows expose a dispatch form capable of preserving a literal subject. This comparison records that form without running it. The effective actor, branch locks, before and after refs, workflow scope and separate review remain required. Neither the review branch in [#167](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/167) nor a prior Ready event is a grant.

## Run the comparison

Use Python 3.11 or newer and Git on Linux. Supply four independent clean checkouts of the pinned commits. Keep build output, the registry and all results outside these checkouts. The reader checks all files, modes and stage-zero entries, including index flags, before and after its comparison. It permits the declared Git conversion of PowerShell line endings. The `treeListingSHA256` field covers the raw output of `git ls-tree -rz HEAD`. The actual index is compared separately.

An authorized reviewer can obtain the list of registered workflows with a read-only GitHub query. Use the complete response. If the catalog grows beyond one page, collect all pages and combine the workflow rows with their original total count. The comparison rejects incomplete lists and changed workflow identifiers. Preserve the original response and authenticated repository observation outside this package. A list of registrations alone cannot prove repository ownership, the live ref, a signed review or authorization.

```sh
set -eu
out=$(mktemp -d)
export ACCOUNTING_REGISTRY="$out/workflows.json"
gh api --method GET 'repos/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/actions/workflows?per_page=100' > "$ACCOUNTING_REGISTRY"
```

Export `ACCOUNTING_PRODUCER`, `ACCOUNTING_MAIN`, `ACCOUNTING_SUBJECT` and `ACCOUNTING_INTEGRATION` with the four local paths. In this directory run the tests and the checker. The index test uses a private disposable clone of the local subject.

```sh
python3 -B -W error -m unittest -v test_source_plan
python3 -B -O -W error -m unittest -v test_source_plan
python3 -I -B source_plan.py --producer "$ACCOUNTING_PRODUCER" \
  --main "$ACCOUNTING_MAIN" --subject "$ACCOUNTING_SUBJECT" \
  --integration "$ACCOUNTING_INTEGRATION" --registry "$ACCOUNTING_REGISTRY" \
  > "$out/source-comparison.json"
```

A matching report has `result` equal to `SOURCE_COMPARISON_ONLY`. It lists 21 registered workflow IDs and 22 job identities, including exact GitHub display names and explicit time zones where set. A comparison error, missing receipt or nonzero exit leaves the inputs unverified. Read the [result comparison contract](results/README.md) separately.

## Remaining requirements

Keep the [original #112 provider failure](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/runs/158326988192), original guard and #114 selection failure. Neither the [#156 provider success](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/runs/160381548099) nor [#169 diagnostic](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/169) resolves the historical incident. Preserve the separate reviewed owner action, independent attestation, current security and rule checks, exact provenance and native tests. Keep the historical 17 and nine cases, the current nine and two peer cases, publisher parity and the independent original receipt replay separate. The final atomic route, protected validation and review still apply. No source comparison or archive replay can supply them.
