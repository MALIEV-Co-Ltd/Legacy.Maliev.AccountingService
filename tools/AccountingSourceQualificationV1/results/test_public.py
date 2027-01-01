"""Public structural checks, using only superseded event identifiers and immutable definitions."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from xml.etree import ElementTree as ET

import ordinary_consumer as oc
from ordinary_evidence import ADAPTER, COUNTERS, NS, OWNED, canonical, coverage, parse, roster, sha, stamp


class RawCoverageTests(TestCase):
    """Synthetic XML exercises only the coverage reader, without a run or upload."""

    def setUp(self):
        instant = stamp('2026-01-01T00:00:00Z')
        self.session = SimpleNamespace(start=instant, finish=instant, deployment_root='focused', checkout_root='/Build/Accounting',
                                       coverage_link='sample/coverage.cobertura.xml')
        self.raw = ET.Element('coverage', timestamp=str(int(instant.timestamp())))
        ET.SubElement(ET.SubElement(self.raw, 'sources'), 'source').text = '/Build/Accounting/'
        packages = ET.SubElement(self.raw, 'packages')
        for name in [*OWNED, 'External']:
            package = ET.SubElement(packages, 'package', name=name)
            cls = ET.SubElement(ET.SubElement(package, 'classes'), 'class', filename=name+'/Example.cs')
            if name in OWNED:
                cls.set('name', 'Sample.Record')
            if name == 'Legacy.Maliev.AccountingService.Data':
                self.rules = cls
                cls.set('filename', name + '/AccountingDbContexts.cs')
                self.set_compiler_path(self.session.checkout_root)
            method = ET.SubElement(ET.SubElement(cls, 'methods'), 'method')
            for parent in (method, cls):
                ET.SubElement(ET.SubElement(parent, 'lines'), 'line', number='1',
                              hits='0' if name in (OWNED[0], 'External') else '3')
        self.raw.set('lines-valid', str(len(OWNED)+1))
        self.raw.set('lines-covered', str(len(OWNED)-1))

    def set_compiler_path(self, checkout):
        digest = sha((checkout + '/' + self.rules.get('filename')).encode()).upper()
        self.rules.set('name', f'Legacy.Maliev.AccountingService.Data.<AccountingDbContexts>F{digest}__ModelRules')

    def read_focused(self):
        data = ET.tostring(self.raw)
        files = {'focused/In/'+self.session.coverage_link: data,
                 '12345678-1234-1234-1234-123456789abc/coverage.cobertura.xml': data}
        return coverage(files, 'focused_net11.0.trx', self.session, False)

    def test_focused_totals_include_dependencies_without_a_percentage_gate(self):
        self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))
        for field in ('lines-valid', 'lines-covered'):
            previous = self.raw.get(field)
            self.raw.set(field, str(int(previous)-1))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'coverage totals'):
                self.read_focused()
            self.raw.set(field, previous)

    def test_declaring_type_name_is_required_for_owned_classes(self):
        row = self.raw.find('./packages/package/classes/class')
        for label in (None, '', '  ', ' Sample.Record', 'Sample.Record '):
            if label is None:
                del row.attrib['name']
            else:
                row.set('name', label)
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, 'owned coverage class name'):
                self.read_focused()

    def test_duplicate_owned_class_cannot_supply_different_hits(self):
        classes = self.raw.find('./packages/package/classes')
        original = classes.find('class')
        second = deepcopy(original)
        classes.append(second)
        for line in second.findall('.//line'):
            line.set('hits', '1')
        self.raw.set('lines-valid', str(len(OWNED)+2))
        self.raw.set('lines-covered', str(len(OWNED)))

        # Both views and totals agree. These rows describe different types on the same line.
        second.set('name', 'Sample.Other')
        self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))
        second.set('name', original.get('name'))
        with self.assertRaisesRegex(ValueError, 'duplicate owned coverage class'):
            self.read_focused()

    def test_partial_type_can_span_documents_but_not_split_its_package(self):
        packages = self.raw.find('packages')
        first = packages.find('package')
        classes = first.find('classes')
        partial = deepcopy(classes.find('class'))
        partial.set('filename', OWNED[0]+'/OtherPart.cs')
        classes.append(partial)
        self.raw.set('lines-valid', str(len(OWNED)+2))
        self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))

        classes.remove(partial)
        duplicate = ET.SubElement(packages, 'package', name=first.get('name'))
        ET.SubElement(duplicate, 'classes').append(partial)
        with self.assertRaisesRegex(ValueError, 'duplicate owned coverage package'):
            self.read_focused()

    def test_line_numbers_are_unique_within_one_owned_method(self):
        cls = self.raw.find('./packages/package/classes/class')
        methods = cls.find('methods')
        first = methods.find('method')
        first.set('name', 'Save')
        first.set('signature', '()')
        overload = deepcopy(first)
        overload.set('signature', '(System.Int32)')
        methods.append(overload)
        second = overload.find('lines/line')
        second.set('hits', '1')
        cls.find('lines').append(deepcopy(second))
        self.raw.set('lines-valid', str(len(OWNED)+2))
        self.raw.set('lines-covered', str(len(OWNED)))

        # Distinct declarations may contribute to the same source line.
        self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))
        methods.remove(overload)
        first.find('lines').append(second)
        for number in ('1', '01'):
            second.set('number', number)
            with self.subTest(number=number), self.assertRaisesRegex(ValueError, 'duplicate owned method line'):
                self.read_focused()

    def test_owned_method_hits_must_match_the_class_view(self):
        line = self.raw.find('./packages/package/classes/class/methods/method/lines/line')
        line.set('hits', '1')
        with self.assertRaisesRegex(ValueError, 'coverage line views'):
            self.read_focused()

    def test_owned_source_paths_belong_to_the_reporting_project(self):
        classes = self.raw.findall('./packages/package/classes/class')
        classes[-1].set('filename', 'shared/Elsewhere.cs')
        api = classes[0]
        project = OWNED[0]
        source = project + '/Controllers/InvoiceControllers.cs'
        api.set('filename', source)
        self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))

        for path in (OWNED[3]+'/Invoice/Invoice.cs', project.lower()+'/Program.cs',
                     'Program.cs', '/checkout/'+source, project, project+'/Program.cs/',
                     project+'/../'+source, project+'/./Program.cs', project+'//Program.cs',
                     project+r'\Program.cs', project+'/Controllers\\InvoiceControllers.cs',
                     project+'/Program.pdb'):
            api.set('filename', path)
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'owned coverage source path'):
                self.read_focused()

    def test_owned_generated_coverage_matches_the_release_target(self):
        classes = self.raw.findall('./packages/package/classes/class')
        classes[-1].set('filename', 'External/obj/Release/net10.0/Generated.cs')
        generated = classes[0]
        generated.set('filename', OWNED[0]+'/obj/Release/net11.0/Generator/Generated.cs')
        self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))
        for source in (OWNED[0]+'/obj/Release/net10.0/Generator/Generated.cs',
                       OWNED[0]+'/obj/Debug/net11.0/Generator/Generated.cs',
                       OWNED[1]+'/obj/Release/net11.0/Generator/Generated.cs',
                       OWNED[0]+'/obj/Release/net11.0/../net10.0/Generator/Generated.cs',
                       OWNED[0]+'/OBJ/Release/net10.0/Generator/Generated.cs',
                       OWNED[0]+'/Obj/Release/net11.0/Generator/Generated.cs',
                       OWNED[0]+r'\obj\Release\net11.0\Generator\Generated.cs',
                       OWNED[0]+'/obj/Release/net11.0/Generator\\Generated.cs'):
            generated.set('filename', source)
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, 'generated coverage target'):
                self.read_focused()

    def test_coverage_belongs_to_the_test_assembly_checkout(self):
        source = self.raw.find('./sources/source')
        for root in ('/Build/Accounting/', '/Build/Accounting'):
            source.text = root
            self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))
        for other in ('/Other/Accounting/', '/build/Accounting/'):
            source.text = other
            with self.subTest(root=other), self.assertRaisesRegex(ValueError, 'coverage checkout'):
                self.read_focused()
        sources = self.raw.find('sources')
        sources.remove(source)
        with self.subTest(root='missing'), self.assertRaisesRegex(ValueError, 'coverage checkout'):
            self.read_focused()
        ET.SubElement(sources, 'source').text = '/Build/Accounting/'
        ET.SubElement(sources, 'source').text = '/Other/Accounting/'
        with self.subTest(root='mixed'), self.assertRaisesRegex(ValueError, 'coverage checkout'):
            self.read_focused()

    def test_coverage_preserves_the_file_local_type_origin(self):
        self.session.checkout_root = '/Other/Accounting'
        self.raw.find('./sources/source').text = '/Other/Accounting/'
        with self.subTest(origin='previous checkout'), self.assertRaisesRegex(ValueError, 'coverage model origin'):
            self.read_focused()
        self.set_compiler_path(self.session.checkout_root)
        self.assertEqual(self.read_focused(), sha(ET.tostring(self.raw)))
        self.rules.set('name', 'ModelRules')
        with self.subTest(origin='missing'), self.assertRaisesRegex(ValueError, 'coverage model origin'):
            self.read_focused()

    def test_coverage_requires_the_declared_report_directory(self):
        self.session.deployment_root = 'other'
        with self.assertRaisesRegex(ValueError, 'deployment'):
            self.read_focused()


class ReportIdentityTests(TestCase):
    """A single synthetic TRX record, with no workflow, archive or authority."""

    def setUp(self):
        project = 'Legacy.Maliev.AccountingService.Tests'
        path = f'/checkout/{project}/bin/Release/net11.0/{project}.dll'
        test = '11111111-1111-1111-1111-111111111111'
        execution = '22222222-2222-2222-2222-222222222222'
        listing = '8c84fa94-04c1-424b-9868-57a2d4851a1d'
        clock = '2026-01-01T00:00:00Z'
        counters = ' '.join(f'{k}="{int(k in ("total", "executed", "passed"))}"' for k in COUNTERS)
        self.report = ET.fromstring(f"""
        <TestRun xmlns="{NS[1:-1]}" id="33333333-3333-3333-3333-333333333333" name="sample">
          <Times creation="{clock}" queuing="{clock}" start="{clock}" finish="{clock}"/>
          <TestSettings id="{test}" name="sample"><Deployment runDeploymentRoot="focused"/></TestSettings>
          <Results><UnitTestResult executionId="{execution}" testId="{test}" testName="Example.Read"
            computerName="sample" duration="00:00:00" startTime="{clock}" endTime="{clock}"
            testType="13cdc9d9-ddb5-4fa4-a97d-d965ccfc6d4b" outcome="Passed"
            testListId="{listing}" relativeResultsDirectory="{execution}"/></Results>
          <TestDefinitions><UnitTest name="Example.Read" storage="{path.lower()}" id="{test}">
            <Execution id="{execution}"/>
            <TestMethod codeBase="{path}" adapterTypeName="{ADAPTER}" className="Example" name="Read"/>
          </UnitTest></TestDefinitions>
          <TestEntries><TestEntry testId="{test}" executionId="{execution}" testListId="{listing}"/></TestEntries>
          <TestLists><TestList id="{listing}" name="Results Not in a List"/>
            <TestList id="19431567-8539-422a-85d7-44ee4e166bda" name="All Loaded Results"/></TestLists>
          <ResultSummary outcome="Completed"><Counters {counters}/>
            <Output><StdOut>[xUnit.net 00:00:00.00] xUnit.net VSTest Adapter v3.1.4+50e68bbb8b (64-bit .NET 11.0.1)</StdOut></Output>
            <CollectorDataEntries><Collector agentName="sample" collectorDisplayName="Coverage"
              uri="datacollector://microsoft/CoverletCodeCoverage/1.0">
              <UriAttachments><UriAttachment><A href="sample/coverage.cobertura.xml"/></UriAttachment></UriAttachments>
            </Collector></CollectorDataEntries>
          </ResultSummary>
        </TestRun>""")

    def read(self):
        return roster(ET.tostring(self.report), 1)

    def test_session_reports_the_pinned_adapter_and_dotnet_11(self):
        summary = self.report.find(NS+'ResultSummary')
        output = summary.find(NS+'Output')
        stream = output.find(NS+'StdOut')
        banner = stream.text
        result = self.report.find('.//'+NS+'UnitTestResult')
        # A test may write its own output, which cannot stand in for the session.
        ET.SubElement(ET.SubElement(result, NS+'Output'), NS+'StdOut').text = banner
        for patch in ('0', '1', '12'):
            stream.text = banner.replace('11.0.1', '11.0.'+patch) + '\nmore output'
            self.assertEqual(len(self.read().executions), 1)

        for text in ('', banner.replace('11.0.1', '10.0.16'), banner.replace('11.0.1', '11.0.1-preview'),
                     banner.replace('64-bit', '32-bit'), banner.replace('v3.1.4', 'v4.0.2'),
                     banner.replace('50e68bbb8b', '50e68bbb8c'), banner+'\n'+banner):
            stream.text = text
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'session adapter'):
                self.read()
        stream.text = banner
        for parent, tag in ((summary, 'StdOut'), (summary.find(NS+'Counters'), 'Output'),
                            (output, 'StdOut'), (summary, 'Output')):
            extra = ET.SubElement(parent, NS+tag)
            if tag == 'Output':
                ET.SubElement(extra, NS+'StdOut').text = banner
            else:
                extra.text = banner
            with self.subTest(parent=parent.tag, tag=tag), self.assertRaisesRegex(ValueError, 'session adapter'):
                self.read()
            parent.remove(extra)
        for node, field in ((summary, 'text'), (output, 'text'), (stream, 'tail'),
                            (output, 'tail'), (summary.find(NS+'Counters'), 'text')):
            previous = getattr(node, field)
            setattr(node, field, banner.replace('11.0.1', '10.0.16'))
            with self.subTest(node=node.tag, field=field), self.assertRaisesRegex(ValueError, 'session adapter'):
                self.read()
            setattr(node, field, previous)
        summary.remove(output)
        with self.assertRaisesRegex(ValueError, 'session adapter'):
            self.read()

    def test_native_duration_fits_a_nonnegative_timespan_at_tick_precision(self):
        result = self.report.find('.//'+NS+'UnitTestResult')
        # The adapter measures elapsed time separately from its start and end timestamps.
        for value in ('00:00:00', '00:00:00.0000001', '1.23:59:59.5',
                      '10675199.02:48:05.4', '10675199.02:48:05.4775807'):
            with self.subTest(duration=value):
                result.set('duration', value)
                self.assertEqual(len(self.read().executions), 1)
        for value in ('', '0', ' 00:00:00', '-00:00:00.0000001', '24:00:00', '00:60:00', '00:00:60',
                      '00:00:00.', '00:00:00.00000001', '00:00:00,1',
                      '10675199.02:48:05.5', '10675199.02:48:05.4775808'):
            with self.subTest(duration=value), self.assertRaisesRegex(ValueError, 'invalid native duration'):
                result.set('duration', value)
                self.read()

    def test_native_report_requires_one_identifiable_settings_record(self):
        settings = self.report.find(NS+'TestSettings')
        original = settings.attrib['id']
        self.assertEqual(self.read().deployment_root, 'focused')
        for value in ('', 'invalid', '00000000-0000-0000-0000-000000000000'):
            with self.subTest(settings_id=value), self.assertRaisesRegex(ValueError, 'native test settings ID'):
                settings.set('id', value)
                self.read()
        settings.set('id', original)
        ET.SubElement(settings, NS+'TestSettings', name='other', id='44444444-4444-4444-4444-444444444444')
        with self.assertRaisesRegex(ValueError, 'misplaced TestSettings'):
            self.read()

    def test_native_report_needs_one_deployment(self):
        self.assertEqual(self.read().coverage_link, 'sample/coverage.cobertura.xml')
        settings = self.report.find(NS+'TestSettings')
        settings.remove(settings.find(NS+'Deployment'))
        with self.assertRaisesRegex(ValueError, 'Deployment'):
            self.read()

    def test_coverage_link_belongs_to_the_collector_host(self):
        self.report.find('.//'+NS+'A').set('href', 'other/coverage.cobertura.xml')
        with self.assertRaisesRegex(ValueError, 'coverage link'):
            self.read()

    def test_method_name_cannot_absorb_the_declaring_type(self):
        unit = self.report.find('.//'+NS+'UnitTest')
        method = unit.find(NS+'TestMethod')
        display = 'Sample.Example.Read'
        unit.set('name', display)
        self.report.find('.//'+NS+'UnitTestResult').set('testName', display)
        method.set('className', 'Sample.Example')
        self.assertEqual(self.read().cases[display][0], display)

        method.set('className', 'Sample')
        method.set('name', 'Example.Read')
        with self.assertRaisesRegex(ValueError, 'method name'):
            self.read()

    def test_release_assembly_belongs_to_the_test_project(self):
        unit = self.report.find('.//'+NS+'UnitTest')
        method = unit.find(NS+'TestMethod')
        original = method.get('codeBase')
        for folder in ('Other/bin', 'Legacy.Maliev.AccountingService.Tests/other'):
            path = original.replace('Legacy.Maliev.AccountingService.Tests/bin', folder)
            method.set('codeBase', path)
            unit.set('storage', path.lower())
            with self.subTest(folder=folder), self.assertRaisesRegex(ValueError, 'test assembly'):
                self.read()


class DispatchIdentityTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = oc._contract()
        cls.lanes = cls.contract['lanes']
        cls.history = cls.contract['historical']
        raw = Path(__file__).with_name('test_retired_workflows.json').read_bytes()
        if sha(raw) != '496ea82e2bbccda9c066e4f348b17cc8173380a61aa4daabf342d448ca1cec16':
            raise ValueError('wrong historic event fixture')
        cls.retired = parse(raw)
        cls.pr_wrapper = cls.retired.pop('.github/workflows/pr-validation.yml')
        transport = Path(__file__).with_name('test_retired_transport.json').read_bytes()
        if sha(transport) != '2e00afb06cf3e9cbf899ced4f2325899ee0a5c904458596b470f1831080d4191':
            raise ValueError('wrong original transport evidence')
        cls.transport = parse(transport)

    def test_source_scopes_allow_only_the_actual_cross_run_name_collision(self):
        self.assertEqual(len({(v['workflowPath'], v['artifact']) for v in self.lanes.values()}), 22)
        self.assertEqual(len({v['artifact'] for v in self.lanes.values()}), 21)
        self.assertEqual({name for name, l in self.lanes.items()
                          if l['artifact'] == 'accounting-focused-' + oc.SOURCE},
                         {'atomic-focused-validation', 'invoice-notification-focused'})
        self.assertEqual(sum(v['total'] for v in self.lanes.values()), 3144)
        for lane in self.lanes.values():
            self.assertTrue(lane['artifact'].endswith(oc.SOURCE))
            self.assertEqual(lane['uploadLabel'], lane['stepNames'][-6])
            self.assertIn(lane['workflowPath'], self.retired)

    def test_two_native_timezone_jobs_share_one_event_but_no_artifact_or_job_name(self):
        utc, bkk = (self.lanes['payment-date-currency-' + zone] for zone in ('utc', 'bangkok'))
        self.assertEqual(utc['workflowPath'], bkk['workflowPath'])
        self.assertEqual(utc['idSHA256'], bkk['idSHA256'])
        self.assertEqual((utc['timezone'], bkk['timezone']), ('UTC', 'Asia/Bangkok'))
        self.assertNotEqual(utc['artifact'], bkk['artifact'])
        self.assertNotEqual(utc['jobName'], bkk['jobName'])
        self.assertEqual((utc['total'], bkk['total']), (56, 56))

    def test_registration_requires_the_observed_workflow_id_for_each_path(self):
        # Validate registration structure only. Every run in this fixture is retired.
        oc._workflow_map(self.contract, self.retired)
        first, second, *_ = self.retired
        copied = deepcopy(self.retired)
        copied[first]['workflow_id'], copied[second]['workflow_id'] = (
            copied[second]['workflow_id'], copied[first]['workflow_id'])
        with self.assertRaisesRegex(ValueError, 'workflow registration'):
            oc._workflow_map(self.contract, copied)

    def test_ordinary_wrappers_have_different_events_and_neither_is_fresh(self):
        self.assertEqual(self.pr_wrapper, dict(workflow_id=313492632, run_id=51269409409))
        self.assertEqual(self.retired['.github/workflows/ci-main.yml'],
                         dict(workflow_id=313492628, run_id=40865753399))
        for key, prior in [('jobs', 123419995295), ('jobs', 158370333935), ('runs', 51269409409)]:
            with self.assertRaisesRegex(ValueError, 'stale workflow'):
                oc._fresh_id(prior, self.contract['retired'][key])

    def test_partial_or_shared_run_populations_rejected(self):
        first, second, *_ = self.retired
        for mismatch in ('missing', 'shared', 'boolean', 'extra'):
            copied = deepcopy(self.retired)
            if mismatch == 'missing':
                del copied[first]
            elif mismatch == 'shared':
                copied[first]['run_id'] = copied[second]['run_id']
            elif mismatch == 'boolean':
                copied[first]['run_id'] = True
            else:
                copied[first]['scope'] = 'ordinary'
            with self.subTest(mismatch=mismatch), self.assertRaises(ValueError):
                oc._workflow_map(self.contract, copied)

    def test_no_retired_event_or_assignment_in_a_current_group(self):
        self.assertEqual(len(self.retired), 21)
        for identity in self.retired.values():
            with self.assertRaisesRegex(ValueError, 'stale workflow'):
                oc._fresh_id(identity['run_id'], self.contract['retired']['runs'])
        artifact = self.history['artifact']
        with self.assertRaisesRegex(ValueError, 'stale workflow'):
            oc._fresh_id(artifact['id'], self.contract['retired']['artifacts'])

    def test_attachment_must_resolve_an_individual_checkout_and_upload(self):
        # Historical run-level listings have no independent upload-step link.
        with self.assertRaisesRegex(ValueError, 'metadata shape'):
            oc._upload(self.contract, 'ordinary', self.history['job'], self.history['run'],
                       self.history['artifact'], {}, stamp(self.history['run']['updated_at']))
        with self.assertRaisesRegex(ValueError, 'metadata shape'):
            oc._job(self.contract, 'ordinary', self.history['job'], self.history['run'], {})

    def test_child_list_native_window_uses_the_actual_job_action(self):
        lane = self.lanes['accounting-child-list-source']
        job = self.transport['childJob']
        oc._steps(lane, job, hosted=True)
        step = next(s for s in job['steps'] if s['name'] == 'Validate authenticated PostgreSQL child list boundaries')
        self.assertEqual(oc._test_window(lane, job),
                         (stamp(step['started_at']), stamp(step['completed_at'])))
        altered = deepcopy(job)
        selected = next(s for s in altered['steps'] if s['number'] == step['number'])
        selected['name'] = 'Validate .NET solution'
        with self.assertRaises(ValueError):
            oc._test_window(lane, altered)

    def test_timestamp_cannot_roll_invalid_minutes_into_bangkok(self):
        self.assertEqual(stamp('2026-12-27T07:00:00.0000000+07:00'), stamp('2026-12-27T00:00:00Z'))
        for offset in ['+06:60', '-00:60', '+07:99', '+24:00']:
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                stamp('2026-12-27T07:00:00.0000000' + offset)

    def test_real_rest_step_clocks_preserve_gaps_and_reject_overlap(self):
        job = self.transport['job']
        # V7 has two extra controller steps, so only its timing rules are reusable here.
        labels = dict(stepNames=[s['name'] for s in job['steps']])
        parsed = oc._steps(labels, job, hosted=True)
        self.assertEqual([s['number'] for s in parsed['steps']], [*range(1, 9), *range(12, 18)])
        with self.assertRaisesRegex(ValueError, 'original step order'):
            oc._steps(self.lanes['employee-completion'], job, hosted=True)
        changed = deepcopy(job)
        changed['steps'][7]['started_at'] = changed['steps'][5]['started_at']
        with self.assertRaisesRegex(ValueError, 'step timing'):
            oc._steps(labels, changed, hosted=True)

    def test_actual_upload_window_is_bounded_by_the_observed_step_and_expiry(self):
        receipt = self.transport['artifact']
        now = stamp(self.transport['run']['updated_at'])
        steps = self.transport['job']['steps']
        oc._upload_window(steps[7], receipt, now)
        with self.assertRaisesRegex(ValueError, 'expired or unrelated'):
            oc._upload_window(steps[5], receipt, now)
        with self.assertRaisesRegex(ValueError, 'expired or unrelated'):
            oc._upload_window(steps[7], receipt, stamp(receipt['expires_at']))
        with self.assertRaisesRegex(ValueError, 'expired or unrelated'):
            oc._upload_window(steps[7], dict(receipt, expired=True), now)

    def test_actual_legacy_employee_upload_and_job_have_no_current_attachment(self):
        job, run = self.transport['job'], self.transport['run']
        with self.assertRaisesRegex(ValueError, 'artifact scope'):
            oc._upload(self.contract, 'employee-completion', job, run, self.transport['artifact'], {},
                       stamp(run['updated_at']))
        with self.assertRaisesRegex(ValueError, 'stale workflow'):
            oc._job(self.contract, 'employee-completion', job, run, {})

    def test_only_literal_subject_and_source_bound_execution_plan_match(self):
        source = self.contract['source']
        lane = self.lanes['payment-date-currency-bangkok']
        oc._source_match(self.contract, lane, source, oc.SOURCE, 'Asia/Bangkok', lane['stepsSourceSHA256'])
        for actual, event, zone, step in [
            (source, self.history['run']['head_sha'], 'Asia/Bangkok', lane['stepsSourceSHA256']),
            (dict(source, pins={}), oc.SOURCE, 'Asia/Bangkok', lane['stepsSourceSHA256']),
            (source, oc.SOURCE, 'UTC', lane['stepsSourceSHA256']),
            (source, oc.SOURCE, 'Asia/Bangkok', self.lanes['ordinary']['stepsSourceSHA256'])]:
            with self.assertRaisesRegex(ValueError, 'checkout or step source'):
                oc._source_match(self.contract, lane, actual, event, zone, step)

    def test_dotnet_time_range_and_last_tick_of_an_observation(self):
        left = '2026-12-23T06:49:44.4408731Z'
        right = '2026-12-23T06:49:44.4408732Z'
        self.assertLess(oc.instant(left), oc.instant(right))
        self.assertEqual(oc.instant(left), oc.instant('2026-12-23T20:49:44.4408731+14:00'))
        self.assertEqual(oc.instant(left), oc.instant('2026-12-22T16:49:44.4408731-14:00'))
        for suffix in ('+14:01', '-14:59', '+15:00', '-23:59'):
            with self.assertRaises(ValueError):
                stamp(left[:-1] + suffix)
        # A real prior window, shortened in memory to end one tick before upload.
        receipt = self.transport['artifact']
        stamp_text = receipt['created_at'].removesuffix('Z')
        step = self.transport['job']['steps'][7]
        receipt = dict(receipt, created_at=stamp_text+'.0000002Z', updated_at=stamp_text+'.0000002Z')
        now = stamp(self.transport['run']['updated_at'])
        with self.assertRaisesRegex(ValueError, 'unrelated upload'):
            oc._upload_window(dict(step, completed_at=stamp_text+'.0000001Z'), receipt, now)
        oc._upload_window(dict(step, completed_at=stamp_text+'.0000002Z'), receipt, now)

    def test_previous_pr_upload_id_and_archive_are_independently_retired(self):
        # PR 114 job 158370331751. Both identifiers are excluded even if re-paired.
        identifier = 17635723782
        digest = 'ce73da2e74361aaebddfa3b591d82b4e09094811d225560b21e3f01c671ad51b'
        other = self.history['artifact']
        for number, archive in ((identifier,other['digest'][7:]),(other['id'],digest)):
            with self.assertRaisesRegex(ValueError, 'retired PR 114 upload'):
                oc._reject_previous_upload(number, archive)

    def test_earlier_ordinary_and_both_payment_jobs_are_retired(self):
        # PR 107 used one event for both payment jobs.
        for key, prior in [('runs', 51236168978), ('runs', 51236168694), ('jobs', 158261192948),
                           ('jobs', 158261178658), ('jobs', 158261178088)]:
            with self.subTest(prior=prior), self.assertRaisesRegex(ValueError, 'stale workflow'):
                oc._fresh_id(prior, self.contract['retired'][key])

    def test_earlier_upload_id_and_digest_are_excluded_separately(self):
        other = self.history['artifact']
        digest = 'cab57c2604205b99039926081dbe41aec40cd57081d3355b3209014c8b02f0c2'
        for identifier, archive in [(17623590577, other['digest'][7:]), (other['id'], digest)]:
            with self.subTest(identifier=identifier), self.assertRaisesRegex(ValueError, 'retired PR 107 upload'):
                oc._reject_previous_upload(identifier, archive)

    def test_earlier_ordinary_trx_and_coverage_are_excluded_separately(self):
        # Isolate the two raw digest comparisons without constructing a job or session.
        trx = 'd0eb3757fb271a58522a7bc624e4d0db615c5ba23ee01063527f0e767329dc30'
        raw = '242596c4f39ad2852a6a960951ebe056c2a525fe5501043e80011cf2b42f75fc'
        for result, report in [(trx, sha(b'other coverage')), (sha(b'other TRX'), raw)]:
            item = SimpleNamespace(session='digest-only', executions=(), trx_sha256=result)
            with self.subTest(result=result), self.assertRaisesRegex(ValueError, 'reused raw result'):
                oc._reject_replay(item, report, set(), set(), set())

    def test_malformed_json_and_unknown_controller_rejected(self):
        with self.assertRaisesRegex(ValueError, 'duplicate identity'):
            parse(b'{"runs":[],"runs":[]}')
        for invalid in [None, '0' * 64, '', oc.SOURCE, True]:
            with self.assertRaises(ValueError):
                oc._hash(invalid)
        with self.assertRaisesRegex(ValueError, 'metadata digest'):
            oc.compare_batch(canonical(self.history), {}, pin=None, observed_at=stamp(self.history['run']['updated_at']))


if __name__ == '__main__':
    main(verbosity=2)
