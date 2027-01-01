"""Structural review of immutable Accounting evidence. No subprocess, service or authority interface."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import json
import re
import stat

NS = '{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}'
ADAPTER = 'executor://xunit/VsTestRunner3/netcore/'
ASSEMBLY = 'Legacy.Maliev.AccountingService.Tests.dll'
BUILD_TARGET = ('Release', 'net11.0')
ASSEMBLY_PATH = (ASSEMBLY.removesuffix('.dll'), 'bin', *BUILD_TARGET, ASSEMBLY)
COUNTERS = ('total executed passed failed error timeout aborted inconclusive passedButRunAborted '
            'notRunnable notExecuted disconnected warning completed inProgress pending').split()
# A zero GUID cannot identify a native run, test, execution or coverage copy.
ID = re.compile('(?!00000000-0000-0000-0000-000000000000)[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}')
OWNED = ['Legacy.Maliev.AccountingService.' + k for k in ('Api','Application','Data','Domain')]


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return sha256(raw).hexdigest()


def canonical(item):
    return json.dumps(item,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def unique(pairs):
    d = {}
    for k,v in pairs:
        require(k not in d,'duplicate identity')
        d[k] = v
    return d


def parse(raw):
    def invalid(_):
        raise ValueError('invalid number')
    return json.loads(raw, object_pairs_hook=unique,parse_constant=invalid)


def unzip(raw, expected):
    """No extraction. Trust the reviewed archive digest before opening it."""
    require(type(raw) is bytes and sha(raw)==expected and len(raw)<=32*1024*1024,'archive identity')
    files, seen = {}, set()
    with ZipFile(BytesIO(raw)) as z:
        rows = z.infolist()
        require(0 < len(rows) <= 32 and sum(e.file_size for e in rows) <= 64*1024*1024, 'archive bounds')
        for e in rows:
            p = PurePosixPath(e.filename)
            require(str(p)==e.orig_filename==e.filename and e.filename and not p.is_absolute() and
                    '..' not in p.parts and not any(c in e.filename for c in ('\\',':','\0')) and
                    stat.S_IFMT(e.external_attr>>16) in (0,stat.S_IFREG) and not e.flag_bits&1 and
                    not e.is_dir() and e.filename.casefold() not in seen,'archive member')
            files[e.filename] = z.read(e)
            seen.add(e.filename.casefold())
    return files


def xml(raw):
    require(type(raw) is bytes and 0 < len(raw) <= 32*1024*1024,'XML size')
    body = raw.decode('utf-8-sig')
    require('\x00' not in body and '<!DOCTYPE' not in body.upper() and '<!ENTITY' not in body.upper(),'unsafe XML')
    try:
        return ET.fromstring(body)
    except ET.ParseError:
        raise ValueError('malformed XML') from None


def only(rows, label):
    require(len(rows)==1,label)
    return rows[0]


def _clock(s):
    require(type(s) is str, 'invalid boundary timestamp')
    match = re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.]([0-9]{1,7}))?'
                         r'(?:Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))', s)
    require(match, 'invalid boundary timestamp')
    return datetime.fromisoformat(s), int((match[1] or '').ljust(7, '0')[-1])


def _validate_duration(value):
    """A native duration is a nonnegative TimeSpan, independent of the wall clock."""
    match = re.fullmatch(r'(?:([0-9]{1,8})[.])?([01][0-9]|2[0-3]):([0-5][0-9]):([0-5][0-9])'
                         r'(?:[.]([0-9]{1,7}))?', value)
    require(match, 'invalid native duration')
    seconds = (int(match[1] or 0) * 86400 + int(match[2]) * 3600
               + int(match[3]) * 60 + int(match[4]))
    ticks = seconds * 10_000_000 + int((match[5] or '').ljust(7, '0'))
    require(ticks <= 2**63 - 1, 'invalid native duration')


def stamp(s):
    """Offset-aware datetime for callers that need the original timezone."""
    return _clock(s)[0]


def instant(value, offsets=None):
    """UTC microsecond and residual .NET tick for exact ordering and containment."""
    when, tick = (value, 0) if type(value) is datetime else _clock(value)
    offset = when.utcoffset()
    require(offset is not None and abs(offset) <= timedelta(hours=14)
            and offset % timedelta(minutes=1) == timedelta(0), 'invalid boundary offset')
    if offsets is not None:
        offsets.add(offset.total_seconds())
    try:
        return when.astimezone(timezone.utc), tick
    except OverflowError:
        raise ValueError('invalid UTC time') from None


@dataclass(frozen=True)
class Roster:
    session: str
    start: datetime
    finish: datetime
    coverage_link: str
    executions: frozenset
    trx_sha256: str
    cases: dict
    test_ids: dict
    offsets: frozenset
    deployment_root: str
    checkout_root: str
    start_tick: int = 0
    finish_tick: int = 0

    @property
    def redacted(self):
        return unique((sha(name.encode()), pair[0]) for name,pair in self.cases.items())


def _session_adapter(root, summary):
    """Compare the pinned test project's own report, independently of per-test output."""
    output = only(summary.findall(NS+'Output'), 'session adapter output')
    stream = only(output.findall(NS+'StdOut'), 'session adapter stream')
    cases = root.findall('/'.join(NS+t for t in ('Results','UnitTestResult','Output')))
    outputs = {output, *cases}
    require(set(root.iter(NS+'Output')) == outputs, 'session adapter output placement')
    streams = {s for node in outputs for s in node.findall(NS+'StdOut')}
    require(set(root.iter(NS+'StdOut')) == streams and all(not len(s) for s in streams),
            'session adapter stream placement')
    require(len(output) == 1 and stream.text, 'session adapter stream')
    # In a passing TRX, only the summary stream contains text. Never interpret
    # mixed content as a second session report or inspect individual test logs.
    require(all((node is stream or not (node.text or '').strip()) and not (node.tail or '').strip()
                for node in summary.iter()), 'session adapter mixed content')
    require(stream.text.count('VSTest Adapter') == 1 and re.fullmatch(
        r'\[xUnit\.net [0-9]{2}:[0-5][0-9]:[0-5][0-9]\.[0-9]{2}\] xUnit\.net VSTest Adapter '
        r'v3\.1\.4\+50e68bbb8b \(64-bit \.NET 11\.0\.(?:0|[1-9][0-9]*)\)',
        stream.text.splitlines()[0]), 'session adapter report')


def roster(raw, count):
    root=xml(raw)
    require(root.tag==NS+'TestRun' and ID.fullmatch(root.get('id','')), 'TRX root')
    tags=('TestRun Times TestSettings Deployment Results UnitTestResult Output StdOut TestDefinitions '
          'UnitTest Execution TestMethod TestEntries TestEntry TestLists TestList ResultSummary Counters '
          'CollectorDataEntries Collector UriAttachments UriAttachment A').split()
    legal={NS+t for t in tags}
    require(all(e.tag in legal for e in root.iter()),'foreign TRX field')
    fields={'TestRun':'id name','Times':'creation queuing start finish','TestSettings':'id name',
            'Deployment':'runDeploymentRoot','TestList':'id name','UnitTest':'name storage id',
            'Execution':'id','TestMethod':'codeBase adapterTypeName className name',
            'UnitTestResult':'executionId testId testName computerName duration startTime endTime '
                             'testType outcome testListId relativeResultsDirectory',
            'TestEntry':'testId executionId testListId','ResultSummary':'outcome',
            'Counters':' '.join(COUNTERS),'Collector':'agentName uri collectorDisplayName','A':'href'}
    schema={NS+n:set(fields.get(n,'').split()) for n in tags}
    require(all(e.attrib.keys()==schema[e.tag] for e in root.iter()),'unexpected native fields')
    require([e.tag[len(NS):] for e in root]==['Times','TestSettings','Results','TestDefinitions',
            'TestEntries','TestLists','ResultSummary'],'TRX containers')
    def singleton(path):
        tag = path.split('/')[-1]
        element=only(root.findall('/'.join(NS+x for x in path.split('/'))),tag)
        require(list(root.iter(NS+tag))==[element],'misplaced '+tag)
        return element
    settings = singleton('TestSettings')
    require(ID.fullmatch(settings.attrib['id']), 'native test settings ID')
    deployment = singleton('TestSettings/Deployment').attrib['runDeploymentRoot']
    require(deployment and PurePosixPath(deployment).name == deployment
            and deployment not in ('.', '..'), 'native deployment directory')
    duration=singleton('Times')
    offsets = set()
    start,creation,queued,finish = (instant(duration.attrib[k], offsets)
                                    for k in ('start','creation','queuing','finish'))
    require(start<=creation<=queued<=finish,'session order')
    summary=singleton('ResultSummary')
    _session_adapter(root, summary)
    counters=singleton('ResultSummary/Counters')
    expected={k:str(count if k in ('total','passed','executed') else 0)for k in COUNTERS}
    require(summary.get('outcome')=='Completed' and counters.attrib==expected,'native counters')
    def table(parent, kind, key):
        rows=list(singleton(parent))
        require(rows==list(root.iter(NS+kind)) and len(rows)==count,'exact '+kind+' population')
        out=unique((r.get(key,''),r) for r in rows)
        require(all(ID.fullmatch(k) for k in out),'test ID')
        return out
    results=table('Results','UnitTestResult','testId')
    definitions=table('TestDefinitions','UnitTest','id')
    entries=table('TestEntries','TestEntry','testId')
    require(results.keys()==definitions.keys()==entries.keys(),'result, definition and entry disagree')
    require(len(list(root.iter(NS+'TestMethod')))==len(list(root.iter(NS+'Execution')))==count,
            'misplaced method or execution')
    lists=unique((e.get('id',''),e) for e in singleton('TestLists'))
    require(all(ID.fullmatch(k) and e.tag==NS+'TestList' and not len(e)
                for k,e in lists.items()),'test list')
    require({k:e.get('name') for k,e in lists.items()}=={
        '8c84fa94-04c1-424b-9868-57a2d4851a1d':'Results Not in a List',
        '19431567-8539-422a-85d7-44ee4e166bda':'All Loaded Results'}, 'TRX test lists')
    collector=singleton('ResultSummary/CollectorDataEntries/Collector')
    require(collector.get('uri')=='datacollector://microsoft/CoverletCodeCoverage/1.0','native collector')
    seen,cases,sources,test_ids=set(),{},set(),{}
    for test_id,r in results.items():
        d,e=definitions[test_id], entries[test_id]
        exec_id=r.get('executionId','')
        definition_exec=only(d.findall(NS+'Execution'),'definition execution')
        method=only(d.findall(NS+'TestMethod'),'definition method')
        require(ID.fullmatch(exec_id) and exec_id not in seen and exec_id==e.get('executionId')
                and exec_id==definition_exec.get('id')==r.get('relativeResultsDirectory')
                and r.get('testListId')==e.get('testListId')=='8c84fa94-04c1-424b-9868-57a2d4851a1d',
                'execution cross-link')
        seen.add(exec_id)
        _validate_duration(r.attrib['duration'])
        start_case,stop_case=(instant(r.attrib[k], offsets) for k in ('startTime','endTime'))
        require(start<=start_case<=stop_case<=finish,'execution time')
        require(r.get('computerName') and r.get('computerName')==collector.get('agentName')
                and r.get('testType')=='13cdc9d9-ddb5-4fa4-a97d-d965ccfc6d4b'
                and [e.tag for e in d]==[NS+'Execution',NS+'TestMethod'] and
                not len(e) and not len(method) and not len(definition_exec),'native test structure')
        # The pinned xUnit declarations use a single identifier after the declaring type.
        require(re.fullmatch(r'\w+', method.attrib['name']), 'native method name')
        method_id=method.attrib['className']+'.'+method.attrib['name']
        display=r.get('testName','')
        require(display==d.get('name') and display not in cases and r.get('outcome')=='Passed'
                and (display==method_id or display.startswith(method_id+'(')), 'name or outcome')
        assembly=PurePosixPath(method.get('codeBase',''))
        require(assembly.is_absolute() and '..' not in assembly.parts and str(assembly)==method.get('codeBase')
                and assembly.parts[-len(ASSEMBLY_PATH):] == ASSEMBLY_PATH
                and str(assembly).casefold()==d.get('storage','').casefold()
                and method.get('adapterTypeName')==ADAPTER,'test assembly or adapter')
        sources.add(assembly)
        cases[display]=(method_id,assembly.name)
        test_ids[sha(display.encode())]=test_id
    assembly = only(tuple(sources), 'mixed assemblies')
    checkout = str(assembly.parents[len(ASSEMBLY_PATH) - 1])
    require(len(offsets)==1,'mixed native time offsets')
    link=only(list(root.iter(NS+'A')),'coverage link')
    require(link in collector.findall('/'.join(NS+k for k in ('UriAttachments','UriAttachment','A'))),
            'misplaced attachment')
    href=link.get('href','')
    require(re.fullmatch('[A-Za-z0-9_.-]+/coverage[.]cobertura[.]xml',href) and
            not href.startswith(('.', '/')) and
            href == collector.attrib['agentName'] + '/coverage.cobertura.xml','unexpected coverage link')
    return Roster(root.attrib['id'],start[0],finish[0],href,frozenset(seen),sha(raw),cases,test_ids,
                  frozenset(offsets),deployment,checkout,start[1],finish[1])


def _line(row):
    number, hits = row.get('number', ''), row.get('hits', '')
    require(number.isdecimal() and int(number) > 0 and hits.isdecimal(), 'invalid coverage record')
    return int(number), int(hits)


def coverage(parts, test_file, session, ordinary):
    files={k:v for k,v in parts.items() if k.endswith('/coverage.cobertura.xml')}
    require(len(files)==2 and len({sha(v) for v in files.values()})==1, 'raw coverage copies')
    require(test_file.endswith('_net11.0.trx'),'framework-specific native evidence')
    require(test_file == session.deployment_root + '_net11.0.trx', 'report deployment mismatch')
    attachment=session.deployment_root+'/In/'+session.coverage_link
    require(attachment in files,'native coverage attachment')
    other=only([name for name in files if name!=attachment],'second raw coverage file')
    require(ID.fullmatch(other.removesuffix('/coverage.cobertura.xml')),'coverage copy identity')
    report=xml(files[other])
    when=report.get('timestamp','')
    require(report.tag=='coverage' and when.isdecimal() and
            int(session.start.timestamp())<=int(when)<=int(session.finish.timestamp()),'coverage time')
    # The pinned Ubuntu jobs build both dependencies inside the Accounting checkout.
    # Compare this job's actual paths without assuming a common workspace across jobs.
    sources = only(report.findall('sources'), 'coverage checkout mismatch')
    source = only(sources.findall('source'), 'coverage checkout mismatch')
    require(source.text in (session.checkout_root, session.checkout_root + '/'),
            'coverage checkout mismatch')
    # In the pinned source, ModelRules is a file-local C# type. Roslyn includes
    # the path digest in its emitted name, independently of both report paths.
    data_project = 'Legacy.Maliev.AccountingService.Data'
    model_file = data_project + '/AccountingDbContexts.cs'
    path_digest = sha(f'{session.checkout_root}/{model_file}'.encode()).upper()
    expected = f'{data_project}.<AccountingDbContexts>F{path_digest}__ModelRules'
    classes = report.findall(f"./packages/package[@name='{data_project}']/classes/class")
    rules = only([cls for cls in classes if cls.get('filename') == model_file and
                  cls.get('name', '').endswith('__ModelRules')], 'coverage model origin')
    require(rules.get('name') == expected and rules.find('lines/line') is not None, 'coverage model origin')
    # Coverlet reports totals over every class, including dependencies. The
    # ordinary gate separately counts unique owned file/line pairs below.
    lines={k:{} for k in OWNED}
    owned_packages = set()
    owned_classes = set()
    raw_valid = raw_covered = 0
    for package in report.findall('./packages/package'):
        name=package.get('name')
        if name in lines:
            require(name not in owned_packages, 'duplicate owned coverage package')
            owned_packages.add(name)
        for cls in package.findall('./classes/class'):
            rows = [_line(row) for row in cls.findall('./lines/line')]
            raw_valid += len(rows)
            raw_covered += sum(hits > 0 for _, hits in rows)
            if name not in lines:
                continue
            filename=cls.get('filename','')
            require(filename,'unnamed coverage source')
            # Partial types span documents and one document can declare multiple types.
            declaring = cls.get('name', '')
            require(declaring and declaring == declaring.strip(), 'owned coverage class name')
            identity = (name, filename, declaring)
            require(identity not in owned_classes, 'duplicate owned coverage class')
            owned_classes.add(identity)
            # The pinned Ubuntu jobs use case-sensitive project paths and forward slashes.
            # Recognize noncanonical obj spellings before checking the original filename.
            components = filename.replace('\\', '/').split('/')
            if any(p.casefold() == 'obj' for p in components):
                require('\\' not in filename and components[:4] == [name, 'obj', *BUILD_TARGET] and
                        len(components) > 4 and
                        all(p.casefold() not in ('', '.', '..', 'obj') for p in components[4:]),
                        'owned generated coverage target')
            else:
                # These projects compile their own C# sources. Keep one unambiguous
                # project-relative spelling when counting distinct file and line pairs.
                path = PurePosixPath(filename)
                require('\\' not in filename and str(path) == filename and '..' not in path.parts and
                        len(path.parts) > 1 and path.parts[0] == name and path.suffix == '.cs',
                        'owned coverage source path')
            method_rows = []
            for method in cls.findall('./methods/method'):
                # Coverlet stores a single hit count per line within each method.
                local = [_line(row) for row in method.findall('./lines/line')]
                require(len({number for number, _ in local}) == len(local), 'duplicate owned method line')
                method_rows.extend(local)
            require(sorted(rows) == sorted(method_rows), 'owned coverage line views')
            for number, hits in rows:
                key=(filename,number)
                lines[name][key]=lines[name].get(key,False) or hits>0
    require(all(lines.values()),'owned coverage inventory')
    require(report.get('lines-valid') == str(raw_valid) and
            report.get('lines-covered') == str(raw_covered), 'raw coverage totals')
    if ordinary:
        gate=parse(parts['coverage-gate.json'])
        require(gate['raw_sha256']==sha(files[other]) and gate['exclusions']==[] and
                gate['identical_raw_copies']==2 and gate['raw_report']=='runner-results/'+min(files),
                'coverage gate binding')
        expected=[]
        for name,group in sorted(lines.items()):
            valid,covered=len(group),sum(group.values())
            require(covered*100>=valid*80,'owned coverage threshold')
            expected.append(dict(assembly=name,valid=valid,covered=covered,threshold=80,
                                 percent=covered*100/valid,passed=True))
        require(canonical(expected)==canonical(gate['assemblies']),'assembly coverage results')
    return sha(files[other])
