import hashlib,importlib.util,json,pathlib,tempfile,unittest,zipfile
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("v",HERE/"verify-artifact-probe.py");v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
class Test(unittest.TestCase):
    def test_zip_authentication_mutations(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);fixture=root/"fixture";archive=root/"test.zip"
            for p in v.EXPECTED:
                (fixture/p).parent.mkdir(parents=True,exist_ok=True);(fixture/p).write_bytes(p.encode())
            def make(extra=False):
                with zipfile.ZipFile(archive,"w") as z:
                    for p in v.EXPECTED:z.write(fixture/p,p)
                    if extra:z.writestr("runner-results/.hidden","excluded")
                h=hashlib.sha256(archive.read_bytes()).hexdigest();return h,{"id":123,"digest":"sha256:"+h,"expired":False,"workflow_run":{"id":456,"head_sha":"a"*40},"size_in_bytes":archive.stat().st_size,"expires_at":"2026-12-30T00:00:00Z"}
            h,m=make();self.assertEqual(set(v.validate(m,archive,123,h,456,"a"*40,fixture)["files"]),v.EXPECTED)
            for key,val in (("id",1),("digest","sha256:"+"0"*64),("expired",True),("size_in_bytes",0),("workflow_run",{"id":999,"head_sha":"a"*40})):
                bad={**m,key:val}
                with self.subTest(key=key),self.assertRaises(ValueError):v.validate(bad,archive,123,h,456,"a"*40,fixture)
            h,m=make(True)
            with self.assertRaises(ValueError):v.validate(m,archive,123,h,456,"a"*40,fixture)
if __name__=="__main__":unittest.main(verbosity=2)
