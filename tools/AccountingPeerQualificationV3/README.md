# Accounting .NET 11 peer fixture V3

This source-only step stages a disposable copy of the 9 dispatch and 2 normal Program test inputs. It does not execute tests, provision a database, read credentials, contact GitHub or authorize a workflow. No check on protected main consumes its output.

[PR 166](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/166) compiled the V2 fixture against ServiceDefaults `322b973e`. Its exact source check correctly rejects the later `a13ac5fa` revision. [PR 114](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/114) still has its original candidate build and historical receipt pins. This separate comparison binds the same clean Accounting source `2c7d2fe5` to a newer set of peer checkouts. The production and historical inputs stay unchanged.

Use Python 3.11 or newer and Git. Start with six clean, isolated local Git checkouts at the commit and tree pairs in [peer-source.json](peer-source.json). Put the harness at `$fixture` and each named repository at `$fixture/.joined-current/<repository>`. Keep the control checkout separate with its parent available. The output path must be new, outside both trees and inside an existing private scratch directory. Run from the control repository root.

```sh
control=tools/AccountingPeerQualificationV3
ACCOUNTING_PEER_SOURCE="$fixture" python3 -B "$control/test_prepare.py" -v
python3 -B "$control/prepare.py" "$fixture" "$scratch/prepared"
```

The check rejects extra changes and stale commits. It verifies all 21 original source and nine harness blobs. Reversing the single Microsoft.Bcl.Cryptography change from 11.0.1 to 10.0.16 in memory must recover the prior Defaults project blob. The disposable fixture retains the 20 direct version changes and the Auth infrastructure backport from the pinned V2 manifest. All three resulting project blobs must match V2 exactly. Review `peer-v3-source.json` in the output before using that copy for separately approved validation.

The receipt records the actual local control commit and tree. It cannot prove the latest remote branches, a GitHub event, a scanner decision, a package restore or an independent review. A reviewed external controller must separately authenticate the control, provider, owner, live protected revisions and required native evidence. Do not reuse this file as an admission receipt.
