"""Existing exact named .NET10 workflow and authority contracts; no financial qualification."""
import hashlib,json,pathlib,sys,xml.etree.ElementTree as E
EXPECTED={
 "BuildAndTest_SatisfiesStructuralContract":1,
 "MainManualAcceptance_UsesUnfilteredFullValidationWithoutReleaseAuthority":1,
 "HistoricalJoinedDiagnostic_IsManualAndKeepsStrictReproduction":1,
 "CurrentAtomicAcceptance_CoversProductionChangesAndMainPushWithProducerGuard":1,
 "DependabotConfiguration_ScansOnlyIndependentlyResolvableProjectDirectories":1,
 "DependabotConfiguration_AllowsCoordinatedEfUpdates":1,
 "BuildAndTest_RejectsSharedActionMainWithPinnedShaComment":1,
 "BuildAndTest_RejectsCommentedDependencySha":1,
 "ApiProject_UsesOnlyLegacyServiceDefaults":1,
 "EfDesignDependency_IsOwnedByDataProjectOnly":1,
 "BuildAndTest_RejectsJobPermissionEscalation":1,
 "BuildAndTest_RejectsSecretReferenceAnywhere":1,
 "BuildAndTest_RejectsSecretExpressionInJobEnvironment":2,
 "BuildAndTest_RejectsWhitespaceObfuscatedRestoreCommand":1,
 "BuildAndTest_RejectsMissingLocalDependencyOptIn":1,
 "BuildAndTest_RejectsReservedGitHubActionsOverride":1,
 "PublishWorkflow_ScopesOidcToPublishJobs":1,
}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def verify_trx(root):
    files=list(root.rglob("*.trx"));need(len(files)==1,"expected one exact native TRX")
    xml=E.parse(files[0]).getroot();unit={n.attrib["id"]:next(x for x in n if x.tag.endswith("TestMethod")) for n in xml.iter() if n.tag.endswith("UnitTest")}
    results=[n for n in xml.iter() if n.tag.endswith("UnitTestResult")];need(len(results)==sum(EXPECTED.values()),"focused native execution count differs")
    counts={}
    for r in results:
        need(r.attrib["outcome"]=="Passed","native failure/skip")
        t=unit[r.attrib["testId"]];cl=t.attrib["className"].split(",")[0]
        need(cl in ("Legacy.Maliev.AccountingService.Tests.Workflows.WorkflowContractTests","Legacy.Maliev.AccountingService.Tests.PublishWorkflowPermissionContractTests"),"foreign focused class")
        name=t.attrib["name"];need(name in EXPECTED,"unexpected native case "+name);counts[name]=counts.get(name,0)+1
    need(counts==EXPECTED,"focused named inventory mismatch")
    return {"status":"REGISTRATION_LEGACY_AUTHORITY_FOCUSED_ONLY_NOT_REGISTERED","passed":len(results),"failed":0,"skipped":0,"counts":counts,"trxSha256":hashlib.sha256(files[0].read_bytes()).hexdigest(),"admissionGranted":False,"deploymentAuthorized":False}
if __name__=="__main__":print(json.dumps(verify_trx(pathlib.Path(sys.argv[1])),sort_keys=True))
