"""Require exact 9 named native executions; no skip, no missing TRX, no false admission."""
import collections, hashlib, json, pathlib, sys
import xml.etree.ElementTree as ET

root = pathlib.Path(sys.argv[1])
reports = list(root.rglob("*.trx"))
assert len(reports) == 1, "Expected exactly one current-peer TRX"
doc = ET.parse(reports[0])
counters = doc.find(".//{*}Counters")
assert counters is not None
actual = {k: int(counters.attrib[k]) for k in ("total", "executed", "passed", "failed", "notExecuted")}
assert actual == {"total":9,"executed":9,"passed":9,"failed":0,"notExecuted":0}
results = doc.findall(".//{*}UnitTestResult")
prefix = "Commerce.CurrentPeer.Tests.CurrentPeerBindingTests."
expected = collections.Counter(prefix + name for name in (
    "AccountingPersistedOwnership_ActualAuthReadMint_AccountingVerifierRejectsChangedBinding",
    "RealQuotationRepository_PartialRetryAndCompletedReadback_AccountingClientVerifiesOneOwningOperation",
    "LostDecisionAcknowledgment_ActualOwnerReadbackRecoversWithoutSecondPut",
    "ActualOperationStore_CompetingClaimAndIncompleteCompletionFailClosed",
))
for mode in ("wrong-invoice","wrong-operation","wrong-binding","live-denied","live-unavailable"):
    expected[prefix + f'QuotationOwningReadbackRejectsForeignAuthorityWithoutEffects(mutation: "{mode}")'] += 1
assert collections.Counter(x.attrib["testName"] for x in results) == expected
assert all(x.get("outcome") == "Passed" for x in results)
raw = list(root.rglob("coverage.cobertura.xml"))
digests = {hashlib.sha256(x.read_bytes()).hexdigest() for x in raw}
assert len(digests) == 1
assert ET.parse(raw[0]).getroot().findall("./packages/package/classes/class/lines/line")
proof = {"status":"CURRENT_PEER_FIXTURE_ONLY_NOT_ADMITTED","counters":actual,
    "trxSha256":hashlib.sha256(reports[0].read_bytes()).hexdigest(),"rawSha256":next(iter(digests)),
    "exactCases":dict(expected),"ordinaryMiddlewareOrLiveIAMAcceptance":False}
(root/"current-peer-proof.json").write_text(json.dumps(proof,indent=2)+"\n")
print(json.dumps(proof))
