# Accounting #114 ordinary and focused evidence comparison

This offline module reads original local evidence. It has no service, database, runner, provider or authorization interface. A completed comparison records structural agreement only. It always returns null qualification and false trust, authentication, admission, execution and deployment flags. No current group, independently approved pin, checkout observations or upload bindings are supplied.

## Portable files

Use Python 3.11 or later and the standard library. Place the following siblings together in a reviewed directory.

- ordinary_consumer.py provides ReviewPin, historical and compare_batch. The script also supports direct local invocation.
- ordinary_evidence.py reads ZIP members in memory and parses native TRX and Cobertura. Each TRX report must have exactly one `TestSettings` record with a nonzero GUID. The reader rejects empty GUIDs and invalid offsets, including `+06:60` and offsets beyond ±14 hours. UTC comparisons retain all seven fractional digits of .NET timestamps. Each test duration must fit a nonnegative .NET TimeSpan at 100 ns precision. The adapter can measure duration independently of wall-clock timestamps.
- ordinary_contract.json holds the literal source, expected 22 lanes, raw report schemas, immutable baseline and retired evidence.
- retired.sha256 holds the digests of 4,828 previous native session and execution IDs.
- retired-107.sha256 holds the 3,254 SHA-256 digests from the 22 original [#107](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/107) uploads. The reader also excludes those 21 runs and 22 jobs by their numeric IDs.
- retired-114.sha256 supplements the original denial list with 3,254 SHA-256 digests of public [#114](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/114) historical evidence. Missing or changed supplemental data prevents comparison of a fresh group.
- interface.json lists the exact field names. It contains no active pin.

The public tests need only the portable files, test_public.py, test_retired_workflows.json and test_retired_transport.json. The one-case XML example exercises the reader in isolation. None of these fixtures represents a current run or a grant.

    python3 -B test_public.py
    python3 -B -O test_public.py

## Historical replay

    python3 -B ordinary_consumer.py historical "$ARCHIVES/17629995167.zip"

The module function historical(archive_bytes) accepts only the original #110 artifact from run 51251972303. It checks the observed job, step names, pinned ZIP and contents, original 1,661 executions and the assembly-level coverage record. It returns historical-only with freshResult null, regardless of expiration. Historical workflow head 56b49614 and source 2c7d2fe5 remain distinct. The original #114 checks on 6d4dfdc5 checked out 3210717a. Those checks and the .NET 10 V7 evidence cannot provide fresh runs.

## Future comparison contract

    from ordinary_consumer import ReviewPin, compare_batch

    result = compare_batch(metadata_bytes, archives_by_artifact_id,
                           pin=review_pin, observed_at=independent_aware_datetime)

An alternative local command reads a separate pin JSON document, exact metadata bytes and a directory containing only the 22 original downloads named by decimal artifact ID with a .zip suffix.

    python3 -B ordinary_consumer.py compare --pin "$PIN" --metadata "$METADATA" \
      --archives "$ARCHIVES" --observed-at "$OBSERVED_AT"

The caller supplies an offset-aware observed_at from an independent clock. Missing links, invalid inputs and partial sets stop comparison. Treat all exceptions or nonzero process exits as no comparison. No CLI call acquires or creates inputs. Process exit zero is never an authorization or a native gate outcome.

- The separately reviewed ReviewPin fixes the controller commit, tree and SHA-256, branch, earliest admissible timestamp, exact metadata bytes, hosted step inventory and 21 path-to-workflow-ID/run-ID associations. It must remain independent of candidate input. The script cannot authenticate a caller, prove ownership or determine a permitted time window.
- The registered workflow map must match the retained active catalog. Canonical SHA-256 of the path-to-numeric-workflow-ID object is 77d426cafeee3090991b2620a1ea0a0cc1f919834eeaa7f5474ce1ae919d2ab5. The ordinary ci-main wrapper uses the local _build-and-test job. Twenty focused definitions include the UTC and Asia/Bangkok matrix. All 21 have a no-input workflow_dispatch form at the source. This fact conveys no authority to use them.
- Project only the listed REST fields from every page of each completed run, job, step and artifact collection. Preserve original numeric IDs, timestamps, event names and digest prefixes. All 21 runs must be successful first attempts for repository 1301261058 at branch codex/accounting-net11-oneclick-source-v1 and commit 2c7d2fe512a34b11151f1337313ab2529e7c8ca0. The controller is separate. The 22 job and artifact IDs must be distinct. Two different workflows upload the same accounting-focused name, so identity includes the run and the independent upload observation.
- A run-level artifact list does not identify the uploading job or the original checkout. Supply separate job-specific checkout and upload observations in the exact attachment schema. Each observationSHA256 refers to independently retained job-specific evidence. Do not derive a missing observation from a job label, upload name, run scope or expected value. The caller must validate the original observation bytes and custody independently. This comparator checks field consistency, digest format, uniqueness and binding to the separately reviewed metadata bytes.
- checkout.source must match the literal source object, including both peer pins, SDK 11.0.100, framework net11.0 and the shared action. github_sha must independently match the checkout and event. timezone is null when the source declares none. stepsSourceSHA256 binds the source's ordered steps. The separate hosted steps_sha256 covers the job names, ordered step names and actual step numbers, including nonconsecutive post steps. interface.json defines its exact encoding.
- The parser checks 1,661 ordinary and 1,483 focused executions across 22 TRX files. It binds result, definition and entry IDs, method and assembly identities, names, stable xUnit IDs, clocks, offsets and both raw coverage copies. The ordinary gate requires 80% for each owned production assembly with zero exclusions. Focused jobs retain their original filters without that percentage test. Both paths reconcile the raw Cobertura lines-valid and lines-covered totals across every class, including dependencies. For each owned class, the line numbers and hit counts must agree with its method records. Each method can report a source line only once. Different methods may contribute to the same line. The ordinary gate still counts distinct file and line pairs. Applicable lanes include Employee 168, invoice/receipt File 46, payment File 23 and PaidInvoice 6. Ordinary evidence also binds the native wire proof to six exact payload hashes. Both 56-case payment lanes and the 474-case master-string lane require the actual event SHA, run, attempt, timezone and static source bindings. The historical ZIPs cannot supply these fresh reports.
- The successful return kind is untrusted-structure-only. Independent workflow and package provenance, provider authenticity and live status, observer trust, separate peer and security work, current owner authorization, release and deployment decisions remain outside this module. Never combine a historical receipt with a partial new group.

## Reconstruct the two step digests

The reviewer reads the tracked workflow bytes at the subject commit and checks the workflow and job-definition SHA-256 values first. Use the `validate` job from the local reusable definition for the ordinary job and from each focused workflow for the others. Read YAML scalars as strings. Preserve the steps in source order.

1. For each step record `label` from `name` and the Boolean `implicitSuccess` indicating that `if` is absent. When `if` exists, record its exact text as `when`.
2. For action steps record `actionRef` from `uses` and `arguments` from the complete `with` mapping. For a shell step use `commandText` from the decoded `run` string, `commandSHA256` of its UTF-8 bytes, and `sourceFiles` in command order. In these pinned commands the sole whitespace-delimited token ending in `.py` names a tracked script. Prefix `scripts/` if missing. Verify the original script bytes separately.
3. Hash each resulting array as compact JSON with sorted object keys, ASCII escaping, no padding or trailing newline, using SHA-256 in lowercase hexadecimal. This produces that lane’s `stepsSourceSHA256`.
4. Build the separate hosted projection in `interface.json` from observed API rows. Hash the whole object keyed by lane with the same encoding to get `steps_sha256`. The source array cannot supply hosted step numbers or post-job entries.

Use independently verified, complete original records for each projection. Keep the corresponding raw responses and observation bytes under their existing custody. This tool neither authenticates them nor supplies a review pin.

## Local verification and scope

The ordinary and focused reports use the deployment directory declared by the single TRX `TestSettings/Deployment` element. The report must be named `<runDeploymentRoot>_net11.0.trx` and its attached coverage must be at `<runDeploymentRoot>/In/<collector host>/coverage.cobertura.xml`. The host must match the result records. The assembly path must end in `Legacy.Maliev.AccountingService.Tests/bin/Release/net11.0/Legacy.Maliev.AccountingService.Tests.dll`. The checkout prefix may vary and the TRX storage path may differ in case.

The pinned Ubuntu jobs check out both dependencies under the Accounting workspace. Within each job the single Cobertura source root must match the checkout containing the TRX test assembly. Compare the original case-sensitive codeBase path, allowing an optional final slash on the coverage root. Different jobs may use different workspaces.

The pinned Data project declares ModelRules as a file-local type in AccountingDbContexts.cs. Its compiler-generated class name in coverage includes the uppercase SHA-256 of the UTF-8 absolute source path. The reader compares this value to the path under the same job’s checkout. This identifies disagreements even when the TRX and coverage root agree. Path agreement alone cannot authenticate file contents. Verify the actual source bytes and loaded files independently.

The first line of the session's `ResultSummary/Output/StdOut` must identify the pinned xUnit VSTest adapter v3.1.4+50e68bbb8b and a 64-bit .NET 11.0 release runtime. Individual test output is separate. A missing or repeated session banner, a different adapter or a .NET 10 runtime contradicts this project's validation inputs. Both 11.0.0 and 11.0.1 are valid runtime patches for this structural comparison. Preserve the exact runtime observation and verify the selected SDK, runtime, loaded files and provenance independently. This rule applies only to the Accounting test project in these 22 lanes.

The pinned Ubuntu jobs use case-sensitive paths with forward slashes. Each of the four owned projects compiles its own C# source. A coverage entry for a non-generated class must use a relative .cs path beginning with that project’s exact directory name. A different project, an absolute path, a backslash or an empty, dot or parent component can attribute a line to the wrong project or split a single source into separate file and line pairs. This check compares path structure only. Verify the individual filenames and contents against the approved source independently.

Generated coverage files in an owned project must identify the same Release and net11.0 target as the test assembly. For example, a file under the Data project’s obj/Release/net10.0 directory belongs to a different build even if the TRX names net11.0. This check leaves dependency targets, generated line counts and the existing per-assembly thresholds unchanged.

Each owned assembly must have a single coverage package. Every owned class must have a nonempty name without leading or trailing whitespace. The reader rejects repeated class names within one document in that package, even if the line totals agree. A partial type may appear in several documents, and one document may declare several types. These checks cannot prove which source file the compiler used. Dependency rows still contribute to the raw totals.

The default and optimized Python interpreters each passed 89 reader checks, including 34 public tests, the 14 original archive checks and four checks of the earlier PR #107 uploads. The private checks require the exact historical ZIPs. The 12 source checks passed separately in each mode. Keep the native XML, ZIPs and original bindings under their established custody.

The public event fixture separates the 21 earlier passing #114 PR runs from the prior protected-main push. [PR job 158370333935](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/actions/runs/51269409409/job/158370333935) used pr-validation.yml (313492632). [Push job 123419995295](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/actions/runs/40865753399/job/123419995295) used ci-main.yml (313492628). Both use the same reusable job. Only ci-main.yml supports manual dispatch. Both earlier runs and jobs are excluded. The transport fixture includes the [#114 child-list job](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/actions/runs/51269409425/job/158370331751), the [V7 Employee job](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/actions/runs/51809533126/job/160171177527) and upload 17857418552. The child-list job uses its own validation step name. Each validation window is selected by the label of the pinned shared action in that exact workflow. Post-job steps cannot supply that window. These historical projections confer no new event or upload identity.

No complete fresh 21-event set has been observed. Full native acceptance still requires independently verified current inputs.

## Reproduce the supplemental digests

Use the 22 original Accounting uploads for the 21 retired PR #114 runs in test_retired_workflows.json. Include the ordinary PR wrapper and both payment jobs. Exclude the distinct ci-main push. Confirm each GitHub repository, run, job, upload, name, byte count and SHA-256 against the independently retained record first. This list is an additional denial check. It cannot prove a new result.

For each original upload, include the SHA-256 of its ZIP bytes and the SHA-256 of the ASCII decimal artifact ID. Include the SHA-256 of each uncompressed TRX and its raw coverage bytes, counting the two identical coverage copies once. Hash the exact ASCII values of the TRX root id and each result executionId separately. Preserve all 22 sessions and 3,144 executions. Sort the resulting 3,254 distinct lowercase hashes lexicographically, one per line with a final LF. The 211,510 bytes have SHA-256 `0a772c6cf4ab21b52cbd40f3fec05d2466753d49885ccda6780fef2a9997d04b`. The original retired.sha256 file and ordinary contract remain unchanged.

For retired-107.sha256, repeat the same steps independently on [#107](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/107) at 1fe6b9b8ae322781d7f64858100626ce090691c7. Use the 21 first-attempt pull request runs and 22 jobs listed in ordinary_consumer.py. Their event merge was 7cfdcfbede811088e7903fdf408422884ddce7a0. Match each workflow path to its own run, including pr-validation.yml for the ordinary job. Keep both payment jobs and the two distinct accounting-focused uploads. The [ordinary job](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/actions/runs/51236168978/job/158261192948) passed 1,661 cases. A [contemporary update](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/pull/107#issuecomment-7977824570) reported 1,427 focused executions. The 21 original focused reports contain 1,483, including both [56-case payment jobs](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.AccountingService/actions/runs/51236168694).

The separate #107 file also contains 3,254 distinct hashes in 211,510 bytes. Its SHA-256 is `927e7b111db08998d4897ef8fbf5d47f38cbbae201d8a11a0508f6d1e1005cdb`. Both supplemental files must match before comparing a fresh group. These old PR reports cannot establish a new checkout, dispatch or validation result.
