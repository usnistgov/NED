"""
Tests for the import_model management command.

Covers the keystone contract (template -> import -> ingest produces correct
records) and the importer's own behaviors (append, dry-run, column warnings, and
stored-key dedupe for the bridge). References have no dedupe key —
their derived id is validated at ingest and by the data-integrity tests, not
here. Validation itself is delegated to ingest and is not retested here.
"""

import json
import os
import shutil
import tempfile
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TransactionTestCase

from ned_app.management import import_utils
from ned_app.models import Reference

TEMPLATE_DIR = 'resources/import_templates'


def _template(name):
    return os.path.join(TEMPLATE_DIR, name)


class ImportModelCommandTests(TransactionTestCase):
    """Tests for import_model: keystone import->ingest plus behaviors."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_dir, ignore_errors=True)

        def mock_path(filename):
            return os.path.join(self.temp_dir, filename)

        for target in (
            'ned_app.management.import_utils.build_json_data_file_path',
            'ned_app.management.commands.ingest.build_json_data_file_path',
        ):
            patcher = patch(target, side_effect=mock_path)
            patcher.start()
            self.addCleanup(patcher.stop)

    # -- helpers --------------------------------------------------------

    def _json_path(self, filename):
        return os.path.join(self.temp_dir, filename)

    def _read_json(self, filename):
        with open(self._json_path(filename), 'r', encoding='utf-8') as f:
            return json.load(f)

    def _write_json(self, filename, data):
        with open(self._json_path(filename), 'w', encoding='utf-8') as f:
            json.dump(data, f)

    def _write_csv(self, name, content):
        path = os.path.join(self.temp_dir, name)
        with open(path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return path

    def _make_reference(self, reference_id='Smith-2020'):
        return Reference.objects.create(
            reference_id=reference_id,
            study_type='Experiment',
            comp_type='Sprinkler systems',
            csl_data={
                'type': 'article-journal',
                'title': 'Seismic performance of CPVC sprinkler systems',
                'author': [{'family': 'Smith', 'given': 'John'}],
                'issued': {'date-parts': [[2020]]},
            },
        )

    # -- Tier 1: keystone template -> import -> ingest ------------------

    def test_reference_template_imports_and_ingests(self):
        out = StringIO()
        call_command(
            'import_model',
            model='Reference',
            input_file=_template('reference_template.csv'),
            stdout=out,
        )
        self.assertNotIn('unrecognized column', out.getvalue())
        self.assertTrue(os.path.exists(self._json_path('reference.json')))

        call_command('ingest', stdout=StringIO(), stderr=StringIO())

        ref = Reference.objects.get(reference_id='Smith-2020')
        # CSL reconstruction verified end to end.
        self.assertEqual(ref.year, 2020)
        self.assertEqual(ref.title, 'Seismic performance of CPVC sprinkler systems')
        # No 'id' is carried into the stored CSL data.
        self.assertNotIn('id', ref.csl_data)

    def test_reference_without_a_label_exports_unchanged(self):
        # The template ships with a blank reference_label.
        call_command(
            'import_model',
            model='Reference',
            input_file=_template('reference_template.csv'),
            stdout=StringIO(),
        )
        imported = self._read_json('reference.json')
        self.assertNotIn('reference_label', imported[0])

        call_command('ingest', stdout=StringIO(), stderr=StringIO())
        export_dir = os.path.join(self.temp_dir, 'export')
        call_command('export_data', output_dir=export_dir, stdout=StringIO())
        with open(os.path.join(export_dir, 'reference.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f), imported)

    def test_reference_label_drives_derived_id(self):
        # An optional reference_label overrides the surname token in the id.
        header = (
            'reference_label,study_type,csl_type,csl_title,csl_year,csl_authors\n'
        )
        row = 'FEMA_P58,Experiment,article-journal,A Title,2020,"Smith, John"\n'
        path = self._write_csv('labeled.csv', header + row)

        out = StringIO()
        call_command('import_model', model='Reference', input_file=path, stdout=out)
        self.assertNotIn('unrecognized column', out.getvalue())

        rec = self._read_json('reference.json')[0]
        self.assertEqual(rec['reference_label'], 'FEMA_P58')

        call_command('ingest', stdout=StringIO(), stderr=StringIO())
        self.assertTrue(
            Reference.objects.filter(reference_id='FEMA_P58-2020').exists()
        )

    def test_a_model_with_its_own_importer_is_rejected_naming_it(self):
        for model, template, command in (
            ('Observation', 'observation_template.csv', 'import_observation'),
            ('Specimen', 'observation_template.csv', 'import_observation'),
            ('FragilityModel', 'fragility_import_template.csv', 'import_fragility'),
        ):
            with (
                self.subTest(model=model),
                self.assertRaisesMessage(CommandError, f'manage.py {command}'),
            ):
                call_command(
                    'import_model',
                    model=model,
                    input_file=_template(template),
                    stdout=StringIO(),
                )
        self.assertEqual(os.listdir(self.temp_dir), [])

    def test_a_model_without_an_importer_is_rejected(self):
        with self.assertRaisesMessage(CommandError, 'does not support CSV import'):
            call_command(
                'import_model',
                model='Component',
                input_file=_template('reference_template.csv'),
                stdout=StringIO(),
            )

    def test_bridge_template_converts_to_expected_record(self):
        # The bridge uses the generic conversion path; verify the appended
        # JSON record without standing up the full FK graph.
        call_command(
            'import_model',
            model='ObservationFragilityModelBridge',
            input_file=_template('observation_fragility_bridge_template.csv'),
            stdout=StringIO(),
        )
        records = self._read_json('observation_fragility_model_bridge.json')
        self.assertEqual(
            records,
            [
                {
                    'observation': 'Smith-2020|W1|1|obs01',
                    'fragility_model': 'Smith-2020|fra001',
                }
            ],
        )

    def test_bridge_dedupe_by_stored_key(self):
        # Models with a stored natural key (the bridge's observation +
        # fragility_model) dedupe against the existing JSON and within the CSV,
        # reported so no drop is silent.
        existing = {'observation': 'Smith-2020|S1|a|01', 'fragility_model': 'M|1'}
        self._write_json('observation_fragility_model_bridge.json', [existing])
        rows = (
            'observation,fragility_model\n'
            'Smith-2020|S1|a|01,M|1\n'  # already present
            'Smith-2020|S1|a|02,M|1\n'  # new
            'Smith-2020|S1|a|02,M|1\n'  # dup within CSV
        )
        path = self._write_csv('dup_bridge.csv', rows)

        out = StringIO()
        call_command(
            'import_model',
            model='ObservationFragilityModelBridge',
            input_file=path,
            stdout=out,
        )
        value = out.getvalue()
        self.assertIn('already present', value)
        self.assertIn('within this CSV', value)
        # Only the one genuinely new pair is appended.
        records = self._read_json('observation_fragility_model_bridge.json')
        self.assertEqual(
            sorted(r['observation'] for r in records),
            ['Smith-2020|S1|a|01', 'Smith-2020|S1|a|02'],
        )

    # -- Tier 1.2: drift guard — accepted columns vs template header ----

    def test_template_headers_are_all_recognized_columns(self):
        from ned_app.management.commands.import_model import (
            _MODEL_CONFIG,
            _expected_columns,
        )

        templates = {
            'Reference': 'reference_template.csv',
            'ObservationFragilityModelBridge': (
                'observation_fragility_bridge_template.csv'
            ),
        }
        for model_name, template_name in templates.items():
            columns, _ = import_utils.read_csv(_template(template_name))
            expected = _expected_columns(
                model_name, _MODEL_CONFIG[model_name]['serializer']
            )
            unknown = import_utils.find_unknown_columns(columns, expected)
            self.assertEqual(
                unknown,
                [],
                f'{template_name} has columns not accepted by {model_name}: '
                f'{unknown}',
            )

    # -- Tier 3: behaviors ---------------------------------------------

    def test_reference_rows_are_appended_without_dedupe(self):
        # References have no dedupe key (reference_id is derived), so the importer
        # is a pure converter: identical rows are appended, not collapsed.
        header = 'study_type,csl_type,csl_title,csl_year,csl_authors\n'
        row = 'Experiment,article-journal,A Title,2020,"Smith, John"\n'
        path = self._write_csv('dups.csv', header + row + row)

        out = StringIO()
        call_command('import_model', model='Reference', input_file=path, stdout=out)
        self.assertEqual(len(self._read_json('reference.json')), 2)
        self.assertNotIn('duplicate', out.getvalue().lower())

    def test_dry_run_writes_nothing(self):
        call_command(
            'import_model',
            model='Reference',
            input_file=_template('reference_template.csv'),
            dry_run=True,
            stdout=StringIO(),
        )
        self.assertFalse(os.path.exists(self._json_path('reference.json')))

    def test_unknown_column_warning(self):
        header = 'study_type,csl_type,csl_title,csl_year,csl_authors,edp_val\n'
        row = 'Experiment,article-journal,A Title,2020,"Smith, John",oops\n'
        path = self._write_csv('typo.csv', header + row)

        out = StringIO()
        call_command('import_model', model='Reference', input_file=path, stdout=out)
        self.assertIn('unrecognized column', out.getvalue())
        self.assertIn('edp_val', out.getvalue())

    def test_reference_id_column_is_no_longer_accepted(self):
        # reference_id is derived at ingest, so supplying it as a column is a
        # mistake: it must be flagged as unrecognized and never stored.
        header = 'reference_id,study_type,csl_type,csl_title,csl_year,csl_authors\n'
        row = 'MINE-9,Experiment,article-journal,A Title,2020,"Smith, John"\n'
        path = self._write_csv('with_refid.csv', header + row)

        out = StringIO()
        call_command('import_model', model='Reference', input_file=path, stdout=out)
        self.assertIn('unrecognized column', out.getvalue())
        self.assertIn('reference_id', out.getvalue())
        rec = self._read_json('reference.json')[0]
        self.assertNotIn('reference_id', rec)
        self.assertNotIn('id', rec['csl_data'])

    def test_non_numeric_csl_year_does_not_crash(self):
        # A non-numeric csl_year must convert (passing the raw value through)
        # rather than crashing; ingest's CSL validation reports it later.
        header = 'study_type,csl_type,csl_title,csl_year,csl_authors\n'
        row = 'Experiment,article-journal,A Title,in press,"Smith, John"\n'
        path = self._write_csv('badyear.csv', header + row)

        call_command(
            'import_model', model='Reference', input_file=path, stdout=StringIO()
        )

        rec = self._read_json('reference.json')[0]
        self.assertEqual(rec['csl_data']['issued'], {'date-parts': [['in press']]})

    def test_semicolon_delimited_csv_is_rejected(self):
        # A semicolon-delimited CSV (common from non-US Excel) must be caught
        # with guidance rather than silently importing garbage.
        header = 'study_type;csl_type;csl_title;csl_year;csl_authors\n'
        row = 'Experiment;article-journal;A Title;2020;Smith\n'
        path = self._write_csv('semicolon.csv', header + row)

        with self.assertRaises(CommandError) as cm:
            call_command(
                'import_model',
                model='Reference',
                input_file=path,
                stdout=StringIO(),
                stderr=StringIO(),
            )
        self.assertIn('semicolon-delimited', str(cm.exception))
        self.assertFalse(os.path.exists(self._json_path('reference.json')))
