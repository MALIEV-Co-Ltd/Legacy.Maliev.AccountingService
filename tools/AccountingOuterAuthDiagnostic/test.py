import json,pathlib,verify
s=json.loads((pathlib.Path(__file__).parent/'fixture-sources.json').read_text())
a=s['authBefore'].encode();d=s['defaultsBefore'].encode()
fixed_a=verify.overlay(a,verify.BEFORE,verify.AFTER,verify.ANCHOR)
fixed_d=verify.overlay(d,verify.D_BEFORE,verify.D_AFTER,verify.D_ANCHOR)
verify.need(fixed_a==s['authAfter'].encode(),'does not match vetted source')
for raw,before,after,anchor in [(a,verify.BEFORE,verify.AFTER,verify.ANCHOR),(d,verify.D_BEFORE,verify.D_AFTER,verify.D_ANCHOR)]:
    for bad in (raw+b'\n',raw.replace(anchor,b''),raw.replace(anchor,anchor+anchor),fixed_d,fixed_a):
        try:verify.overlay(bad,before,after,anchor)
        except RuntimeError:continue
        raise RuntimeError('accepted foreign source')
print('source exact Auth and independently vetted Defaults package transforms; 10 wrong input mutations denied')
