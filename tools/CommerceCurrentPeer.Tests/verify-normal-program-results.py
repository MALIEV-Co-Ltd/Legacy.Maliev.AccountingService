"""Fail closed unless two exact normal-Program integration cases ran with raw coverage."""
import collections, hashlib, json, pathlib, sys
import xml.etree.ElementTree as ET
root = pathlib.Path(sys.argv[1])
files = list(root.rglob("*.trx")); assert len(files) == 1
doc = ET.parse(files[0])
c = doc.find(".//{*}Counters"); assert c is not None
counts = {k:int(c.attrib[k]) for k in ("total","executed","passed","failed","notExecuted")}
assert counts == {"total":2,"executed":2,"passed":2,"failed":0,"notExecuted":0}
prefix="Commerce.CurrentPeer.Tests.CurrentPeerNormalProgramTests."
expected=collections.Counter({prefix+"NormalPrograms_EmployeeLoginAttachmentExchangeAndOwningQuotationReplay":1,
    prefix+"NormalPrograms_LiveEmployeeDenialAndUnauthorizedReadbackFailClosed":1})
actual = doc.findall(".//{*}UnitTestResult")
assert collections.Counter(x.attrib["testName"] for x in actual)==expected
assert all(x.get("outcome")=="Passed" for x in actual)
raw = list(root.rglob("coverage.cobertura.xml"))
digests = {hashlib.sha256(x.read_bytes()).hexdigest() for x in raw}
assert len(digests)==1
assert ET.parse(raw[0]).getroot().findall("./packages/package/classes/class/lines/line")
receipt={"status":"NORMAL_PROGRAM_SYNTHETIC_EXTERNAL_IAM_AND_ORDER_NOT_ADMITTED","counters":counts,
 "actualCases":dict(expected),"trxSha256":hashlib.sha256(files[0].read_bytes()).hexdigest(),"rawSha256":next(iter(digests)),
 "actualRemoteIamOrderOrProductionAcceptance":False}
(root/"normal-program-proof.json").write_text(json.dumps(receipt,indent=2)+"\n")
print(json.dumps(receipt))
