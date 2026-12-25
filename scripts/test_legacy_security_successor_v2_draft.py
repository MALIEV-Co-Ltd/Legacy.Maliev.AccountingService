"""Pure source-checker mutations only. No Git checkout, DB or financial behavior."""
import copy, hashlib, importlib.util, json, pathlib, sys
p=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location('selector',p/'verify_legacy_security_successor_v2_draft.py');s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
def run_fixture(fixture):
 raw=bytes.fromhex(fixture['contractBytesHex']);expected=fixture['contractSHA256'];c=s.verify_contract(raw,expected)
 base=fixture['base'];candidate=fixture['candidate'];peers=fixture['peers'];tree=fixture['externallyReviewedTree']
 s.need(s.verify_snapshot(c,base,candidate,peers,tree)['admissionGranted'] is False,'draft source verifier attempted admission')
 failures=[]
 def deny(name,fn):
  try:fn()
  except ValueError:failures.append(name);return
  raise RuntimeError('unexpected acceptance '+name)
 def contract_mut(name,fn):
  v=copy.deepcopy(c);fn(v);b=s.canonical(v);deny(name,lambda:s.verify_contract(b,s.sha(b)))
 contract_mut('registration grant',lambda x:x.update(registrationAuthorized=True))
 contract_mut('execution grant',lambda x:x.update(executionAuthorized=True))
 contract_mut('admission grant',lambda x:x.update(admissionGranted=True))
 contract_mut('deployment grant',lambda x:x.update(deploymentAuthorized=True))
 contract_mut('type lookalike false',lambda x:x.update(admissionGranted=0))
 contract_mut('owner Stage A',lambda x:x.update(ownerStageA={'approved':True}))
 contract_mut('owner Stage B',lambda x:x.update(ownerStageB={'approved':True}))
 contract_mut('unexpected key',lambda x:x.update(other=True))
 contract_mut('changed graph digest',lambda x:x.update(actualGraphSHA256='0'*64))
 def recomputed_wrong_graph(x):
  x['actualGraph']['references'][0]['commit']='0'*40;x['actualGraphSHA256']=s.sha(s.canonical(x['actualGraph']))
 contract_mut('caller recomputed wrong graph',recomputed_wrong_graph)
 contract_mut('ordinary unauthorized path',lambda x:x['changedExistingFiles'][0].update(path='production.cs'))
 contract_mut('review unauthorized extra path',lambda x:x['addedReviewFiles'].append('workflow.yml'))
 contract_mut('original guard omitted',lambda x:x['originalControls'].pop('scripts/verify_atomic_producer_inputs.py'))
 deny('wrong external contract hash',lambda:s.verify_contract(raw,'0'*64))
 deny('duplicate contract key',lambda:s.read(b'{"key":1,"key":2}'))
 def snap(name,fn):
  b,a,ps=copy.deepcopy((base,candidate,peers));fn(b,a,ps);deny(name,lambda:s.verify_snapshot(c,b,a,ps,tree))
 snap('wrong candidate parent',lambda b,a,p:a.update(parents=['0'*40]))
 snap('wrong candidate tree',lambda b,a,p:a.update(tree='0'*40))
 snap('dirty candidate',lambda b,a,p:a.update(clean=False))
 snap('base drift',lambda b,a,p:b.update(tree='0'*40))
 snap('extra tracked file',lambda b,a,p:a['tracked'].update({'unapproved.txt':['100644','0'*40]}))
 snap('changed financial code',lambda b,a,p:a['tracked'].update({'Legacy.Maliev.AccountingService.Api/Program.cs':['100644','0'*40]}))
 snap('changed original manifest',lambda b,a,p:a['tracked'].update({'tools/CommerceAtomicProtocol.Tests/public-graph.json':['100644','0'*40]}))
 snap('changed original guard',lambda b,a,p:a['tracked'].update({'scripts/verify_atomic_producer_inputs.py':['100644','0'*40]}))
 snap('wrong old test patch',lambda b,a,p:a['tracked'].update({c['changedExistingFiles'][0]['path']:['100644','0'*40]}))
 snap('wrong new review file mode',lambda b,a,p:a['tracked'].update({c['addedReviewFiles'][0]:['100755','0'*40]}))
 snap('missing peer',lambda b,a,p:p.pop('Legacy.Maliev.AuthService'))
 snap('wrong actual Auth commit',lambda b,a,p:p['Legacy.Maliev.AuthService'].update(commit='0'*40))
 snap('dirty Defaults',lambda b,a,p:p['Legacy.Maliev.ServiceDefaults'].update(clean=False))
 snap('wrong actual Quotation tree',lambda b,a,p:p['Legacy.Maliev.QuotationService'].update(tree='0'*40))
 print(f'{len(failures)} fail-closed source-only mutations denied; no execution or admission')
if __name__=='__main__':run_fixture(json.loads(pathlib.Path(sys.argv[1]).read_text()))
