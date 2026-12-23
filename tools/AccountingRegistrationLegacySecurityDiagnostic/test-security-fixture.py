import importlib.util,pathlib,unittest
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("v",HERE/"security-fixture.py");v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
class Test(unittest.TestCase):
    def test_two_exact_package_only_transforms(self):
        for i,(role,p,b,a,old,new) in enumerate(v.SPECS):
            raw=(HERE/f"before{i}.csproj").read_bytes()
            self.assertEqual(v.replace_exact(raw,old,b,a,new),(HERE/f"after{i}.csproj").read_bytes())
            with self.assertRaises(ValueError):v.replace_exact(raw+b" ",old,b,a,new)
if __name__=="__main__":unittest.main(verbosity=2)
