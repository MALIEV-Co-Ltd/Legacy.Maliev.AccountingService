"""Offline comparison only. No runner, provider, activation, publication or admission interface."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re

from ordinary_evidence import canonical, coverage, instant, only, parse, require, roster, sha, stamp, unique, unzip

HERE = Path(__file__).resolve().parent
CONTRACT = 'e0c530d0c517cdea76de20e8194277bb428833539bbe49b3fcfc5dab7d434124'
INVENTORY = '4e789b70bcfb3d3c068764c77937ec5dd98a02c0aa180468d6faf78f2f2df0f4'
REGISTERED = '77d426cafeee3090991b2620a1ea0a0cc1f919834eeaa7f5474ce1ae919d2ab5'
SOURCE = '2c7d2fe512a34b11151f1337313ab2529e7c8ca0'
TREE = 'b81253cfa7e3f1d6ea9ce21da48e6790c15eb1ea'


@dataclass(frozen=True)
class ReviewPin:
    """All values come from separate review. A hash is not proof of who supplied it."""
    metadata_sha256: str
    steps_sha256: str
    controller_head: str
    controller_tree: str
    controller_sha256: str
    branch: str
    not_before: str
    workflows: dict[str, dict[str, int]]


def _file(name, limit):
    path = HERE / name
    require(path.resolve() == path and path.is_file() and path.stat().st_size <= limit, 'local contract file')
    return path.read_bytes()


def _contract():
    raw = _file('ordinary_contract.json', 65536)
    require(sha(raw) == CONTRACT, 'ordinary contract digest')
    data = parse(raw)
    require(data['inventorySHA256'] == INVENTORY and data['source']['head'] == SOURCE and
            data['source']['tree'] == TREE and len(data['lanes']) == 22, 'source contract')
    # PR 107 ran the same ordinary and focused selections on an earlier source.
    # Extend only the in-memory exclusions after checking the immutable contract.
    data['retired']['runs'].extend([
        51236168627, 51236168665, 51236168674, 51236168694, 51236168695, 51236168706,
        51236168715, 51236168720, 51236168757, 51236168763, 51236168780, 51236168807,
        51236168808, 51236168809, 51236168880, 51236168902, 51236168974, 51236168978,
        51236168987, 51236169148, 51236169202,
    ])
    data['retired']['jobs'].extend([
        158261177508, 158261178046, 158261178088, 158261178281, 158261178396, 158261178419,
        158261178423, 158261178440, 158261178658, 158261178706, 158261178748, 158261178801,
        158261178879, 158261178922, 158261179009, 158261179109, 158261179126, 158261179317,
        158261180708, 158261180768, 158261182106, 158261192948,
    ])
    return data


def _keys(obj, expected):
    require(type(obj) is dict and obj.keys() == set(expected.split()), 'unexpected metadata shape')


def _number(value):
    require(type(value) is int and 0 < value < 10**20, 'invalid numeric identifier')
    return value


def _fresh_id(value, retired):
    require(_number(value) not in retired, 'stale workflow evidence')
    return value


def _hash(value, width=64):
    require(type(value) is str and len(value) == width and re.fullmatch('[0-9a-f]+', value)
            and set(value) != {'0'}, 'missing or invalid digest')
    return value


def _completed(row):
    require(row['status'] == 'completed' and row['conclusion'] == 'success', 'incomplete or unsuccessful result')


def _steps(lane, job, *, hosted=False):
    _completed(job)
    steps = job['steps']
    require(type(steps) is list and [s['name'] for s in steps] == lane['stepNames'], 'original step order')
    numbers = []
    previous = instant(job['started_at'])
    for step in steps:
        _keys(step, 'number name status conclusion' + (' started_at completed_at' if hosted else ''))
        if hosted:
            require(previous <= instant(step['started_at']) <= instant(step['completed_at']) <= instant(job['completed_at']),
                    'step timing')
            previous = instant(step['completed_at'])
        _completed(step)
        numbers.append(_number(step['number']))
    require(numbers[0] == 1 and numbers == sorted(set(numbers)), 'step number identity')
    return dict(name=job['name'], steps=[dict(number=s['number'], name=s['name']) for s in steps])


def _check_report(raw, rule, values):
    doc = parse(raw)
    require(type(doc) is dict, 'native report shape')
    keys = rule['variable']
    require(set(keys) <= doc.keys(), 'missing execution field')
    dynamic = {key: doc.pop(key) for key in keys}
    require(sha(canonical(doc)) == rule['staticSHA256'], 'method inventory, source or disclaimer drift')
    require(canonical(dynamic) == canonical({key: values[key] for key in keys}), 'result binding')


def _case_match(lane, native):
    require(sha(canonical(native.cases)) == lane['caseSHA256'] and
            sha(canonical(native.test_ids)) == lane['idSHA256'], 'case, method, assembly or xUnit ID drift')
    if lane['timezone']:
        expected = {'UTC': 0, 'Asia/Bangkok': 25200}[lane['timezone']]
        require(native.offsets == {expected}, 'native timezone drift')


def _contents(data, key, files, run, start, end):
    lane = data['lanes'][key]
    trx = only([p for p in files if p.endswith('.trx')], 'native TRX')
    require(re.fullmatch(r'[\w.-]+_net11[.]0[.]trx', trx), 'native framework report')
    reports = lane['reports']
    coverage_names = {p for p in files if p.endswith('/coverage.cobertura.xml')}
    names = {trx, *reports, *coverage_names}
    if lane['wire']:
        names.add('paid-invoice-wire-receipt.json')
        names.update('paid-invoice-wire/' + f for f in data['wireFiles'])
    require(names == files.keys(), 'missing or extra native file')
    native = roster(files[trx], lane['total'])
    require(instant(start) <= (native.start, native.start_tick)
            <= (native.finish, native.finish_tick) <= instant(end), 'native session outside job and upload')
    _case_match(lane, native)
    raw = coverage(files, trx, native, key == 'ordinary')
    values = dict(actualPassed=lane['total'], trxSha256=native.trx_sha256, trx_sha256=native.trx_sha256,
                  rawSha256=raw, raw_sha256=raw, rawCopies=2, raw_copies=2, testedCommit=SOURCE,
                  runId=str(run['id']), runAttempt=str(run['run_attempt']), testTimezone=lane['timezone'])
    if lane['timezone']:
        require(run['head_sha'] == SOURCE, 'actual checkout differs from event')
    if key == 'ordinary':
        # coverage() already reconstructed all four per-assembly totals from owned executable lines.
        values.update(identical_raw_copies=2, raw_report='runner-results/' + min(coverage_names),
                      assemblies=parse(files['coverage-gate.json'])['assemblies'])
    for name, rule in reports.items():
        _check_report(files[name], rule, values)
    if lane['wire']:
        values['nativeProofSha256'] = sha(files['paid-invoice-wire-proof.json'])
        rule = dict(staticSHA256=data['wireSHA256'],
                    variable=['actualPassed', 'nativeProofSha256', 'rawSha256', 'trxSha256'])
        _check_report(files['paid-invoice-wire-receipt.json'], rule, values)
        for name, digest in data['wireFiles'].items():
            require(sha(files['paid-invoice-wire/' + name]) == digest, 'wire variant bytes')
    return native, raw


def _report(kind, **fields):
    return dict(kind=kind, qualification=None, providerAuthenticated=False, admissionGranted=False,
                executionAuthorized=False, deploymentAuthorized=False, trusted=False, **fields)


def historical(archive_bytes):
    """Replay only the retained #110 ordinary ZIP. Expiration does not create a fresh identity."""
    data = _contract()
    ref = data['historical']
    run, job, artifact = ref['run'], ref['job'], ref['artifact']
    _steps(data['lanes']['ordinary'], job)
    _completed(run)
    require(len(archive_bytes) == artifact['size_in_bytes'], 'original archive length')
    files = unzip(archive_bytes, artifact['digest'].removeprefix('sha256:'))
    native, raw = _contents(data, 'ordinary', files, run, job['started_at'], artifact['created_at'])
    require(native.session == ref['session'] and native.trx_sha256 == ref['hashes']['trxSha256'] and
            raw == ref['hashes']['coverageSha256'], 'historical references')
    return _report('historical-only', freshResult=None, run=run['id'], artifact=artifact['id'],
                   expiresAt=artifact['expires_at'], original=ref['hashes'])


def _retired_114():
    """Additional public ZIP, artifact ID, TRX, coverage and native ID SHA-256 denials."""
    raw = _file('retired-114.sha256', 211510)
    require(sha(raw) == '0a772c6cf4ab21b52cbd40f3fec05d2466753d49885ccda6780fef2a9997d04b',
            'retired PR 114 evidence changed')
    return set(raw.decode('ascii').splitlines())


def _retired_107():
    raw = _file('retired-107.sha256', 211510)
    require(sha(raw) == '927e7b111db08998d4897ef8fbf5d47f38cbbae201d8a11a0508f6d1e1005cdb',
            'retired PR 107 evidence changed')
    return set(raw.decode('ascii').splitlines())


def _reject_replay(native, raw, retired, identities, digests):
    prior = _retired_114() | _retired_107()
    retired = retired | prior
    incoming = {native.session, *native.executions}
    require(len(incoming) == 1 + len(native.executions) and
            all(sha(k.encode()) not in retired for k in incoming) and identities.isdisjoint(incoming),
            'reused session or execution')
    require({raw, native.trx_sha256}.isdisjoint(digests | prior), 'reused raw result')
    identities.update(incoming)
    digests.update([raw, native.trx_sha256])


def _index(rows, field, size):
    require(type(rows) is list and len(rows) == size, 'incomplete collection')
    indexed = unique((row[field], row) for row in rows)
    if field == 'id':
        for identifier in indexed:
            _number(identifier)
    return indexed


def _workflow_map(data, mapping):
    paths = {v['workflowPath'] for v in data['lanes'].values()}
    require(type(mapping) is dict and mapping.keys() == paths and len(paths) == 21, 'independent workflow set')
    for value in mapping.values():
        _keys(value, 'workflow_id run_id')
    registered = {path: row['workflow_id'] for path, row in mapping.items()}
    require(sha(canonical(registered)) == REGISTERED, 'workflow registration changed')
    for key in ('workflow_id', 'run_id'):
        require(len({_number(item[key]) for item in mapping.values()}) == len(paths), 'shared event identity')


def _runs(data, record, pin, now):
    _keys(record, 'schema purpose inventorySHA256 controller runs jobs artifacts attachments')
    require(type(record['schema']) is int and record['schema'] == 1 and
            record['purpose'] == 'ACCOUNTING_NET11_ORDINARY_AND_FOCUSED_ONLY' and
            record['inventorySHA256'] == INVENTORY, 'wrong receipt family')
    controller = dict(head=_hash(pin.controller_head, 40), tree=_hash(pin.controller_tree, 40),
                      sha256=_hash(pin.controller_sha256))
    require(record['controller'] == controller and controller['head'] != SOURCE and
            controller['tree'] != TREE, 'control and service identities must be distinct')
    _workflow_map(data, pin.workflows)
    runs = _index(record['runs'], 'path', 21)
    require(runs.keys() == pin.workflows.keys(), 'workflow paths')
    for path, run in runs.items():
        _keys(run, 'id workflow_id event path head_sha head_branch head_repository repository status conclusion '
                   'run_attempt created_at run_started_at updated_at actor triggering_actor')
        _completed(run)
        for name in ('actor','triggering_actor','repository','head_repository'):
            _keys(run[name], 'id')
            _number(run[name]['id'])
        ids = pin.workflows[path]
        require(_fresh_id(run['id'], data['retired']['runs']) == ids['run_id'] and
                _number(run['workflow_id']) == ids['workflow_id'], 'unrelated workflow run')
        require(run['event'] == 'workflow_dispatch' and _number(run['run_attempt']) == 1
                and run['actor'] == run['triggering_actor'] and run['head_sha'] == SOURCE
                and run['head_branch'] == pin.branch == data['sourceBranch']
                and run['repository']['id'] == run['head_repository']['id'] == data['repositoryId'],
                'exact same-repository first attempt required')
        require(instant(pin.not_before) <= instant(run['created_at']) <= instant(run['run_started_at'])
                <= instant(run['updated_at']) <= instant(now), 'workflow window')
    return runs


def _source_match(data, lane, source, github_sha, timezone, steps_source):
    require(source == data['source'] and github_sha == SOURCE and timezone == lane['timezone']
            and steps_source == lane['stepsSourceSHA256'], 'checkout or step source')


def _job(data, key, job, run, checkout):
    _keys(job, 'id name run_id run_attempt head_sha status conclusion started_at completed_at steps')
    lane = data['lanes'][key]
    _fresh_id(job['id'], data['retired']['jobs'])
    require(_number(job['run_id']) == run['id']
            and _number(job['run_attempt']) == 1 and job['head_sha'] == run['head_sha']
            and job['name'] == lane['jobName'], 'job identity')
    require(instant(run['run_started_at']) <= instant(job['started_at']) <= instant(job['completed_at'])
            <= instant(run['updated_at']), 'job outside run')
    _keys(checkout, 'source github_sha timezone stepsSourceSHA256 observationSHA256')
    _hash(checkout['observationSHA256'])
    _source_match(data, lane, checkout['source'], checkout['github_sha'],
                  checkout['timezone'], checkout['stepsSourceSHA256'])
    return _steps(lane, job, hosted=True)


def _upload_window(step, artifact, now):
    require(artifact['expired'] is False and instant(step['started_at']) <= instant(artifact['created_at'])
            <= instant(step['completed_at']) and instant(artifact['created_at']) <= instant(artifact['updated_at'])
            <= instant(now) < instant(artifact['expires_at']), 'expired or unrelated upload')


def _upload(data, key, job, run, artifact, upload, now):
    lane = data['lanes'][key]
    _keys(artifact, 'id name digest size_in_bytes expired created_at updated_at expires_at workflow_run')
    _keys(artifact['workflow_run'], 'id repository_id head_repository_id head_branch head_sha')
    scope = artifact['workflow_run']
    require(_number(scope['id']) == run['id'] and scope['head_sha'] == SOURCE and
            scope['head_branch'] == run['head_branch'] and
            _number(scope['repository_id']) == _number(scope['head_repository_id']) == data['repositoryId'],
            'artifact scope')
    _keys(upload, 'step_number id name digest size_in_bytes observationSHA256')
    step = only([s for s in job['steps'] if s['name'] == lane['uploadLabel']], 'upload step')
    require(_number(upload['step_number']) == step['number'] and _hash(upload['observationSHA256']) and
            _number(upload['id']) == _fresh_id(artifact['id'], data['retired']['artifacts'])
            and upload['name'] == artifact['name'] == lane['artifact'], 'uploading job or step mismatch')
    _upload_window(step, artifact, now)
    require(_number(upload['size_in_bytes']) == _number(artifact['size_in_bytes']) <= 32 * 1024**2
            and upload['digest'] == artifact['digest'] and re.fullmatch('sha256:[a-f0-9]{64}', artifact['digest'])
            and artifact['digest'][7:] not in data['retired']['archives'], 'archive digest or replay')
    _reject_previous_upload(artifact['id'], artifact['digest'][7:])


def _reject_previous_upload(identifier, digest):
    upload_id = sha(str(_number(identifier)).encode('ascii'))
    archive = _hash(digest)
    for number, read in ((114, _retired_114), (107, _retired_107)):
        prior = read()
        require(upload_id not in prior and archive not in prior, f'retired PR {number} upload')


def _join(data, record, pin, now):
    runs = _runs(data, record, pin, now)
    jobs = _index(record['jobs'], 'id', 22)
    artifacts = _index(record['artifacts'], 'id', 22)
    links = _index(record['attachments'], 'lane', 22)
    require(links.keys() == data['lanes'].keys(), 'missing lane')
    joined, steps = {}, {}
    for key, link in links.items():
        _keys(link, 'lane run_id job_id controllerSHA256 checkout upload')
        lane = data['lanes'][key]
        run = runs[lane['workflowPath']]
        require(_number(link['run_id']) == run['id'] and link['controllerSHA256'] == pin.controller_sha256,
                'wrong event or controller')
        job = jobs.pop(_number(link['job_id']), None)
        artifact = artifacts.pop(_number(link['upload']['id']), None)
        require(job and artifact, 'missing or repeated upload linkage')
        steps[key] = _job(data, key, job, run, link['checkout'])
        _upload(data, key, job, run, artifact, link['upload'], now)
        joined[key] = run, job, artifact
    require(not jobs and not artifacts and sha(canonical(steps)) == _hash(pin.steps_sha256),
            'independent step inventory or population')
    witnesses = [link[part]['observationSHA256'] for link in links.values() for part in ('checkout','upload')]
    require(len(set(witnesses)) == 44, 'individual observation evidence required')
    require(len({v[2]['digest'] for v in joined.values()}) == 22, 'shared archive')
    return joined


def _test_window(lane, job, *, exact=False):
    validate = only([s for s in job['steps'] if s['name'] == lane['validationLabel']], 'test step')
    if exact:
        return validate['started_at'], validate['completed_at']
    return stamp(validate['started_at']), stamp(validate['completed_at'])


def compare_batch(metadata_bytes, archives_by_artifact_id, *, pin, observed_at):
    """Compare a completed 21-event group. A digest alone does not authenticate any actor or event."""
    require(type(observed_at) is datetime and observed_at.utcoffset() is not None, 'unknown observation time')
    return _compare_batch(metadata_bytes, archives_by_artifact_id, pin=pin, observed_at=observed_at)


def _compare_batch(metadata_bytes, archives_by_artifact_id, *, pin, observed_at):
    # The CLI passes its exact ISO string. Only the datetime API has microsecond resolution.
    require(type(pin) is ReviewPin and type(metadata_bytes) is bytes and 0 < len(metadata_bytes) <= 1_000_000
            and sha(metadata_bytes) == pin.metadata_sha256, 'independent metadata digest')
    data = _contract()
    joined = _join(data, parse(metadata_bytes), pin, observed_at)
    require(type(archives_by_artifact_id) is dict and all(type(i) is int for i in archives_by_artifact_id)
            and archives_by_artifact_id.keys() == {a['id'] for _, _, a in joined.values()}, 'ZIP population')
    prior = _file('retired.sha256', 320000)
    require(sha(prior) == data['retired']['idsSHA256'], 'replay controls')
    retired = set(prior.decode('ascii').splitlines())
    identities, digests, results = set(), set(data['retired']['raw']), {}
    for key, (run, job, artifact) in joined.items():
        blob = archives_by_artifact_id[artifact['id']]
        require(type(blob) is bytes and len(blob) == artifact['size_in_bytes'], 'download length')
        files = unzip(blob, artifact['digest'][7:])
        start, end = _test_window(data['lanes'][key], job, exact=True)
        native, raw = _contents(data, key, files, run, start, end)
        _reject_replay(native, raw, retired, identities, digests)
        results[key] = dict(run=run['id'], job=job['id'], artifact=artifact['id'], total=len(native.cases),
                            trxSHA256=native.trx_sha256, coverageSHA256=raw)
    return _report('untrusted-structure-only', attempt=1, inventorySHA256=INVENTORY, lanes=results,
                   metadataSHA256=pin.metadata_sha256, stepsSHA256=pin.steps_sha256,
                   controllerSHA256=pin.controller_sha256, subject=SOURCE, workflowMapSHA256=REGISTERED)


def _local(path, maximum):
    # Accept only caller-supplied, ordinary local files. Never resolve paths from a receipt.
    require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= maximum, 'input file')
    with path.open('rb') as reader:
        raw = reader.read(maximum + 1)
    require(0 < len(raw) <= maximum, 'input size')
    return raw


def main():
    """Offline entry point. Nothing here creates metadata, pins, receipts or events."""
    import argparse
    import sys
    from zipfile import BadZipFile

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    commands.add_parser('historical').add_argument('archive', type=Path)
    active = commands.add_parser('compare')
    for key in ('pin', 'metadata', 'archives'):
        active.add_argument('--' + key, type=Path, required=True)
    active.add_argument('--observed-at', required=True)
    args = parser.parse_args()
    try:
        if args.mode == 'historical':
            result = historical(_local(args.archive, 32 * 1024**2))
        else:
            pin = ReviewPin(**parse(_local(args.pin, 65536)))
            metadata = _local(args.metadata, 1_000_000)
            now = args.observed_at
            require(sha(metadata) == pin.metadata_sha256, 'metadata digest')
            joined = _join(_contract(), parse(metadata), pin, now)
            require(args.archives.is_dir() and not args.archives.is_symlink(), 'archive folder')
            files = {a['id']: args.archives / (str(a['id']) + '.zip') for _, _, a in joined.values()}
            require(set(args.archives.iterdir()) == set(files.values()), 'archive set')
            archives = {key: _local(path, 32 * 1024**2) for key, path in files.items()}
            result = _compare_batch(metadata, archives, pin=pin, observed_at=now)
    except (ValueError, LookupError, TypeError, OSError, ArithmeticError, RuntimeError, BadZipFile):
        print('No evidence comparison available. Missing, unbound or invalid input.', file=sys.stderr)
        return 1
    print(canonical(result).decode('ascii'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
