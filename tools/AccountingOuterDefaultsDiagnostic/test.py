import verify,json,pathlib
rows=json.loads((pathlib.Path(__file__).parent/'sources.json').read_text())
old=rows[2]['data']['content'].encode()
nested=rows[0]['data']['content'].encode()
secure=rows[4]['data']['content'].encode()
outer=verify.overlay(old)
verify.need(old.replace(b'    <GenerateDocumentationFile>true</GenerateDocumentationFile>\n',b'')==nested,'unrelated prod delta')
verify.need(outer.replace(verify.LINE,b'').replace(b'    <GenerateDocumentationFile>true</GenerateDocumentationFile>\n',b'')==secure.replace(verify.LINE,b'') and outer.count(verify.LINE)==secure.count(verify.LINE)==1,'package-only transform differs from nested')
for value in [old+b'\n',nested,secure,outer,old.replace(b'10.0.12',b'10.0.11')]:
    try: verify.overlay(value)
    except RuntimeError: continue
    raise RuntimeError('accepted invalid source')
print('source proof: exact old+new bytes, same nested package closure plus documentation flag; 5 invalid source fixtures denied')
