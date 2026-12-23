"""Download exact immutable artifact ZIPs via official GitHub API without printing credentials."""
import importlib.util,json,os,pathlib,subprocess,sys
here=pathlib.Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location("binding",here/"verify-native-receipt-binding.py");v=importlib.util.module_from_spec(s);s.loader.exec_module(v)
v.need(len(sys.argv)==3,"usage: manifest archive-directory")
manifest,path=map(pathlib.Path,sys.argv[1:]);rows=v.load_exact_receipt_manifest(manifest)
token=os.environ.get("GH_TOKEN");v.need(bool(token),"authenticated GitHub token required")
path.mkdir(parents=True,exist_ok=False)
for lane,row in rows.items():
    target=path/(lane+".zip")
    # curl does not forward Authorization to a different redirect host unless
    # --location-trusted is explicitly requested. Never use that option.
    result=subprocess.run(["curl","--fail","--silent","--show-error","--location","--proto","=https","--proto-redir","=https","--retry","2",
                    "-H","Authorization: Bearer "+token,"-H","Accept: application/vnd.github+json",
                    "-o",str(target),"https://api.github.com/repos/"+v.REPO+"/actions/artifacts/"+str(row["artifactId"])+"/zip"],check=False)
    v.need(result.returncode==0,"native artifact download failed")
    v.need(v.sha(target)==row["zipSha256"],"downloaded artifact digest differs before replay")
    print(lane+": exact native ZIP digest verified")
