"""Exact ordinary pin-only disposable overlay and named focused native proof."""
import hashlib,json,pathlib,subprocess,sys,xml.etree.ElementTree as E
HEAD="2c7d2fe512a34b11151f1337313ab2529e7c8ca0"
TREE="b81253cfa7e3f1d6ea9ce21da48e6790c15eb1ea"
PATHS={
 ".github/workflows/_build-and-test.yml":("83cf02e8615c96f49bc42ab157317fa863fa98c1","9305eb23d6b71944dae53aa75c8a4ae851aa361e"),
 "Legacy.Maliev.AccountingService.Tests/Workflows/WorkflowContractTests.cs":("8fef833ed0ccffab4726f8ae32a902c9ed3f30d2","19c3ce4c6e98445bef3fcebdc7ec4895883bd7bc")}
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
def git(root,*a):return subprocess.check_output(["git","-C",str(root),*a],text=True).strip()
def blob(path):
    raw=path.read_bytes();return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def prepare(root,patch):
    need(git(root,"rev-parse","HEAD")==HEAD and git(root,"rev-parse","HEAD^{tree}")==TREE,"wrong candidate checkout")
    need(not git(root,"diff","HEAD","--name-only"),"candidate tracked files dirty")
    for p,(before,after) in PATHS.items():need(blob(root/p)==before,"unexpected initial file "+p)
    subprocess.run(["git","-C",str(root),"apply","--check",str(patch)],check=True)
    subprocess.run(["git","-C",str(root),"apply",str(patch)],check=True)
    need(set(git(root,"diff","HEAD","--name-only").splitlines())==set(PATHS),"foreign source mutation")
    for p,(before,after) in PATHS.items():need(blob(root/p)==after,"unexpected transformed file "+p)
    subprocess.run(["git","-C",str(root),"apply","--reverse","--check",str(patch)],check=True)
    return {"sourceHead":HEAD,"sourceTree":TREE,"files":[{"path":k,"before":v[0],"after":v[1]} for k,v in PATHS.items()],"admissionGranted":False}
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
    return {"status":"ORDINARY_ARTIFACT_PIN_CONTRACT_FOCUSED_ONLY_NOT_ADMITTED","passed":len(results),"failed":0,"skipped":0,"counts":counts,"trxSha256":hashlib.sha256(files[0].read_bytes()).hexdigest(),"admissionGranted":False,"deploymentAuthorized":False}
if __name__=="__main__":
    if sys.argv[1]=="prepare":print(json.dumps(prepare(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]).resolve()),sort_keys=True))
    else:print(json.dumps(verify_trx(pathlib.Path(sys.argv[2])),sort_keys=True))
