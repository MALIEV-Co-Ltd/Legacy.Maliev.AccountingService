"""Owner-adopted draft integration, never an admission or a review waiver."""
import hashlib,json,pathlib,re
POLICY="accounting-migration-sole-owner-v1"
PENDING=("finalPr","finalHead","finalTree","finalOwnerAuthorization","finalIndependentTechnicalAttestation","freshEffectiveRulesReceipt","scannerIncidentResolution","independentTrustAnchor","freshNativeFinalHeadProof")
def need(ok,message):
    if not ok:raise ValueError(message)
def unique(pairs):
    result={}
    for k,v in pairs:
        need(k not in result,"duplicate policy key");result[k]=v
    return result
def read_policy(file,expected_sha):
    need(hashlib.sha256(file.read_bytes()).hexdigest()==expected_sha,"policy immutable digest mismatch")
    m=json.loads(file.read_text(),object_pairs_hook=unique)
    need(m["schema"]==1 and m["policyVersion"]==POLICY and m["status"]=="OWNER_ADOPTED_FOR_DRAFT_INTEGRATION_ONLY","unknown policy or status")
    need(m["repository"]=="MALIEV-Co-Ltd/Legacy.Maliev.AccountingService","wrong policy repository")
    need(m["sourceCandidate"]=={"commit":"2c7d2fe512a34b11151f1337313ab2529e7c8ca0","tree":"b81253cfa7e3f1d6ea9ce21da48e6790c15eb1ea"},"wrong policy candidate")
    need(all(m.get(k) is False for k in ("departureFromHistoricalHumanReviewEnabled","admissionGranted","deploymentAuthorized")),"draft authority enabled")
    need(all(k in m and m[k] is None for k in PENDING),"future records are not accepted by draft policy adapter")
    return m
def verify_proposal_event(pr,head,tree,m):
    need(pr["head"]["sha"]==head and re.fullmatch("[0-9a-f]{40}",head),"wrong proposed PR head")
    need(re.fullmatch("[0-9a-f]{40}",tree),"wrong proposed tree")
    need(pr["base"]["ref"]=="main" and pr["head"]["repo"]["full_name"]==m["repository"] and pr["base"]["repo"]["full_name"]==m["repository"],"wrong proposal target")
    need(pr["state"]=="open" and pr.get("draft") is True,"not an open draft proposal")
    # Owner adoption controlled the draft integration only. Historical gate and
    # independently reviewed exact-source receipts remain mandatory. Unknown
    # authenticated future decision authority is a denial, not fallback.
    raise ValueError("SOLE_OWNER_DRAFT_NOT_ADMITTED: exact final owner authorization, independent final-head attestation, verified fresh effective rules, resolved scanner and fresh final native proof required")
