import copy
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("gate",Path(__file__).with_name("verify-accounting-container-security.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
class GateTests(unittest.TestCase):
    def setUp(self):
        self.assets={"libraries":{"Pkg/1.2.3":{"type":"package","sha512":"digest"},"Proj/1.0.0":{"type":"project"}}}
        self.audited=copy.deepcopy(self.assets)
        self.inventory={"version":1,"projects":[{"path":"/src/"+v.API,"frameworks":[{"framework":"net11.0","topLevelPackages":[],"transitivePackages":[{"id":"Pkg","resolvedVersion":"1.2.3"}]}]}]}
        self.vulns={"version":1,"projects":[{"path":"/src/"+v.API}]}
        self.runtime={"runtimeTarget":{"name":".NETCoreApp,Version=v11.0"},"libraries":{"Pkg/1.2.3":{"type":"package","sha512":"sha512-digest"}}}
    def check(self):return v.verify(self.assets,self.audited,self.inventory,self.vulns,self.runtime)
    def test_pass(self):self.assertEqual(self.check()["runtimePackageCount"],1)
    def test_bad_version(self):
        self.audited["libraries"]["Pkg/1.2.4"]=self.audited["libraries"].pop("Pkg/1.2.3")
        with self.assertRaises(ValueError):self.check()
    def test_bad_digest(self):
        self.runtime["libraries"]["Pkg/1.2.3"]["sha512"]="wrong"
        with self.assertRaises(ValueError):self.check()
    def test_missing_inventory(self):
        self.inventory["projects"][0]["frameworks"][0]["transitivePackages"]=[]
        with self.assertRaises(ValueError):self.check()
    def test_vulnerable(self):
        self.vulns["projects"][0]["frameworks"]=[{"transitivePackages":[{"id":"Pkg","vulnerabilities":[{"advisoryUrl":"https://example.invalid"}]}]}]
        with self.assertRaises(ValueError):self.check()
    def test_malformed_report(self):
        self.vulns["problems"]=["failure"]
        with self.assertRaises(ValueError):self.check()
    def test_wrong_project(self):
        self.vulns["projects"][0]["path"]="wrong"
        with self.assertRaises(ValueError):self.check()
    def test_wrong_runtime(self):
        self.runtime["runtimeTarget"]["name"]=".NETCoreApp,Version=v10.0"
        with self.assertRaises(ValueError):self.check()
    def test_unexpected_package(self):
        self.runtime["libraries"]["Other/1.0.0"]={"type":"package","sha512":"digest"}
        with self.assertRaises(ValueError):self.check()
if __name__=="__main__":unittest.main(verbosity=2)
