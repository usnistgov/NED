"""
Unit tests for the ingest management command.
"""

import json
import os
import tempfile
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TransactionTestCase
from rest_framework.exceptions import ValidationError as DRFValidationError

from ned_app.management.commands.ingest import _format_errors
from ned_app.models import (
    Component,
    ComponentFragilityModelBridge,
    FragilityCurve,
    FragilityModel,
    Observation,
    ObservationFragilityModelBridge,
    Reference,
    Specimen,
)


def _hierarchy_files(reference, specimens):
    """
    Build facility, program, specimen and test files for one reference.

    Args:
        reference (str): The program's reference id (also its program_id).
        specimens (dict[str, str]): Specimen label -> component id. Each
            specimen gets one test, labelled 'a'.

    Returns:
        dict[str, list]: JSON file name -> records.
    """
    return {
        'facility.json': [{'label': 'Lab', 'name': '', 'location': '', 'notes': ''}],
        'program.json': [
            {'label': '', 'name': '', 'notes': '', 'reference': reference}
        ],
        'specimen.json': [
            {
                'program': reference,
                'facility': 'Lab',
                'label': label,
                'component': component,
                'comp_description': 'Specimen',
            }
            for label, component in specimens.items()
        ],
        'test.json': [
            {
                'specimen': f'{reference}|{label}',
                'label': 'a',
                'test_type': 'Quasi-static Cyclic, uniaxial',
            }
            for label in specimens
        ],
    }


class IngestCommandTests(TransactionTestCase):
    """Test cases for the ingest management command."""

    def test_full_ingestion_success(self):
        """Test successful end-to-end ingestion of all six models."""
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'comp_type': 'Structural Component',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'Experimental Study of Building Components',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                },
                {
                    'study_type': 'Analytical Study',
                    'comp_type': 'Mechanical Component',
                    'csl_data': {
                        'type': 'paper-conference',
                        'title': 'Analysis of Component Fragility',
                        'author': [
                            {'family': 'Doe', 'given': 'Jane'},
                            {'family': 'Johnson', 'given': 'Bob'},
                        ],
                        'issued': {'date-parts': [[2021]]},
                    },
                },
            ]

            component_data = [
                {
                    'component_id': 'B.20.1.1.A',
                    'name': 'CFS Exterior Walls',
                },
                {
                    'component_id': 'D.30.3.2.B',
                    'name': 'Water Heater',
                },
            ]

            fragility_model_data = [
                {
                    'reference': 'Smith-2020',
                    'model_id': 'fm-001',
                    'p58_fragility': 'B2011.001',
                    'comp_detail': 'Standard attachment',
                    'material': 'Steel',
                    'comp_description': 'Cold-formed steel exterior wall system',
                    'contributor': 'Test Contributor',
                    'source': 'Laboratory Testing',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                },
                {
                    'reference': 'Doe-2021',
                    'model_id': 'fm-002',
                    'p58_fragility': '',
                    'comp_detail': 'Anchored',
                    'material': 'Steel tank',
                    'comp_description': 'Residential water heater',
                    'contributor': 'Test Contributor',
                    'source': 'Field Observation',
                    'edp_metric': 'Peak Floor Acceleration, horizontal',
                    'edp_unit': 'g',
                },
            ]

            component_fragility_bridge_data = [
                {
                    'component': 'B.20.1.1.A',
                    'fragility_model': 'Smith-2020|fm-001',
                },
                {
                    'component': 'D.30.3.2.B',
                    'fragility_model': 'Doe-2021|fm-002',
                },
            ]

            experiment_data = [
                {
                    'ds_description': 'Buckling of studs',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                    'edp_value': '0.025',
                    'ds_class': 'Consequential',
                    'test': 'Smith-2020|Specimen-A|a',
                    'label': '01',
                },
                {
                    'ds_description': 'Tank rupture',
                    'edp_metric': 'Peak Floor Acceleration, horizontal',
                    'edp_unit': 'g',
                    'edp_value': '1.5',
                    'ds_class': 'Consequential',
                    'test': 'Smith-2020|Specimen-B|a',
                    'label': '01',
                },
            ]

            bridge_data = [
                {
                    'observation': 'Smith-2020|Specimen-A|a|01',
                    'fragility_model': 'Smith-2020|fm-001',
                },
                {
                    'observation': 'Smith-2020|Specimen-B|a|01',
                    'fragility_model': 'Doe-2021|fm-002',
                },
            ]

            fragility_curve_data = [
                {
                    'fragility_model': 'Smith-2020|fm-001',
                    'basis': 'Experiment',
                    'num_observations': 10,
                    'ds_rank': 1,
                    'ds_description': 'Minor cracking',
                    'median': '0.005',
                    'beta': '0.4',
                    'probability': '0.5',
                },
                {
                    'fragility_model': 'Smith-2020|fm-001',
                    'basis': 'Analytical Study',
                    'num_observations': 5,
                    'ds_rank': 2,
                    'ds_description': 'Severe damage',
                    'median': '0.02',
                    'beta': '0.5',
                    'probability': '0.5',
                },
                {
                    'fragility_model': 'Doe-2021|fm-002',
                    'basis': 'Historical Event',
                    'num_observations': 15,
                    'ds_rank': 1,
                    'ds_description': 'Leakage',
                    'median': '0.8',
                    'beta': '0.3',
                    'probability': '1.0',
                },
            ]

            files_data = {
                'reference.json': reference_data,
                'component.json': component_data,
                **_hierarchy_files(
                    'Smith-2020',
                    {'Specimen-A': 'B.20.1.1.A', 'Specimen-B': 'D.30.3.2.B'},
                ),
                'fragility_model.json': fragility_model_data,
                'component_fragility_model_bridge.json': component_fragility_bridge_data,
                'observation.json': experiment_data,
                'observation_fragility_model_bridge.json': bridge_data,
                'fragility_curve.json': fragility_curve_data,
            }

            for filename, data in files_data.items():
                filepath = os.path.join(temp_dir, filename)
                with open(filepath, 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            with patch(
                'ned_app.management.commands.ingest.build_json_data_file_path',
                side_effect=mock_build_path,
            ):
                call_command('ingest')

            self.assertEqual(Reference.objects.count(), 2)
            self.assertEqual(Component.objects.count(), 2)
            self.assertEqual(FragilityModel.objects.count(), 2)
            self.assertEqual(ComponentFragilityModelBridge.objects.count(), 2)
            self.assertEqual(Observation.objects.count(), 2)
            self.assertEqual(ObservationFragilityModelBridge.objects.count(), 2)
            self.assertEqual(FragilityCurve.objects.count(), 3)

            exp_001 = Observation.objects.get(
                observation_id='Smith-2020|Specimen-A|a|01'
            )
            self.assertEqual(exp_001.test.test_id, 'Smith-2020|Specimen-A|a')
            self.assertEqual(exp_001.test.specimen.component_id, 'B.20.1.1.A')

            exp_002 = Observation.objects.get(
                observation_id='Smith-2020|Specimen-B|a|01'
            )
            self.assertEqual(exp_002.test.test_id, 'Smith-2020|Specimen-B|a')
            self.assertEqual(exp_002.test.specimen.component_id, 'D.30.3.2.B')

            cfm_bridge_1 = ComponentFragilityModelBridge.objects.get(
                component__component_id='B.20.1.1.A',
                fragility_model__fragility_model_id='Smith-2020|fm-001',
            )
            self.assertEqual(cfm_bridge_1.component.component_id, 'B.20.1.1.A')
            self.assertEqual(
                cfm_bridge_1.fragility_model.fragility_model_id, 'Smith-2020|fm-001'
            )

            cfm_bridge_2 = ComponentFragilityModelBridge.objects.get(
                component__component_id='D.30.3.2.B',
                fragility_model__fragility_model_id='Doe-2021|fm-002',
            )
            self.assertEqual(cfm_bridge_2.component.component_id, 'D.30.3.2.B')
            self.assertEqual(
                cfm_bridge_2.fragility_model.fragility_model_id, 'Doe-2021|fm-002'
            )

            bridge_1 = ObservationFragilityModelBridge.objects.get(
                observation__observation_id='Smith-2020|Specimen-A|a|01',
                fragility_model__fragility_model_id='Smith-2020|fm-001',
            )
            self.assertEqual(bridge_1.observation, exp_001)
            self.assertEqual(
                bridge_1.fragility_model.fragility_model_id, 'Smith-2020|fm-001'
            )

            bridge_2 = ObservationFragilityModelBridge.objects.get(
                observation__observation_id='Smith-2020|Specimen-B|a|01',
                fragility_model__fragility_model_id='Doe-2021|fm-002',
            )
            self.assertEqual(bridge_2.observation, exp_002)
            self.assertEqual(
                bridge_2.fragility_model.fragility_model_id, 'Doe-2021|fm-002'
            )

            fc_1 = FragilityCurve.objects.get(
                fragility_model__fragility_model_id='Smith-2020|fm-001', ds_rank=1
            )
            self.assertEqual(
                fc_1.fragility_model.fragility_model_id, 'Smith-2020|fm-001'
            )

            fc_2 = FragilityCurve.objects.get(
                fragility_model__fragility_model_id='Smith-2020|fm-001', ds_rank=2
            )
            self.assertEqual(
                fc_2.fragility_model.fragility_model_id, 'Smith-2020|fm-001'
            )

            fc_3 = FragilityCurve.objects.get(
                fragility_model__fragility_model_id='Doe-2021|fm-002', ds_rank=1
            )
            self.assertEqual(
                fc_3.fragility_model.fragility_model_id, 'Doe-2021|fm-002'
            )

    def test_ingest_component_id_generation(self):
        """Test that Component id field is auto-generated from component_id."""
        with tempfile.TemporaryDirectory() as temp_dir:
            component_data = [
                {
                    'component_id': 'B.20.1.1.A',
                    'name': 'CFS Exterior Walls',
                },
            ]

            component_file = os.path.join(temp_dir, 'component.json')
            with open(component_file, 'w') as f:
                json.dump(component_data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            with patch(
                'ned_app.management.commands.ingest.build_json_data_file_path',
                side_effect=mock_build_path,
            ):
                call_command('ingest')

            component = Component.objects.get(component_id='B.20.1.1.A')

            self.assertEqual(component.id, 'B2011.A')

    def test_ingest_reference_denormalized_fields(self):
        """Test that Reference denormalized fields are populated from csl_data."""
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'comp_type': 'Structural Component',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'Experimental Study of Building Components',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                },
            ]

            reference_file = os.path.join(temp_dir, 'reference.json')
            with open(reference_file, 'w') as f:
                json.dump(reference_data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            with patch(
                'ned_app.management.commands.ingest.build_json_data_file_path',
                side_effect=mock_build_path,
            ):
                call_command('ingest')

            reference = Reference.objects.get(reference_id='Smith-2020')

            self.assertEqual(
                reference.title, 'Experimental Study of Building Components'
            )
            self.assertEqual(reference.author, 'Smith')
            self.assertEqual(reference.year, 2020)

    def test_ingest_handles_missing_file(self):
        """Test that the command handles missing files gracefully."""
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'comp_type': 'Structural Component',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'Test Study',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                },
            ]

            component_data = [
                {
                    'component_id': 'B.20.1.1.A',
                    'name': 'CFS Exterior Walls',
                },
            ]

            reference_file = os.path.join(temp_dir, 'reference.json')
            with open(reference_file, 'w') as f:
                json.dump(reference_data, f)

            component_file = os.path.join(temp_dir, 'component.json')
            with open(component_file, 'w') as f:
                json.dump(component_data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with patch(
                'ned_app.management.commands.ingest.build_json_data_file_path',
                side_effect=mock_build_path,
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stdout_value = stdout.getvalue()
            stderr_value = stderr.getvalue()
            self.assertEqual(stderr_value, '')

            self.assertIn('File not found', stdout_value)
            self.assertIn('fragility_model.json', stdout_value)

            self.assertEqual(Reference.objects.count(), 1)
            self.assertEqual(Component.objects.count(), 1)
            self.assertEqual(FragilityModel.objects.count(), 0)

    def test_ingest_handles_corrupt_json(self):
        """Test that the command handles corrupt JSON files gracefully."""
        with tempfile.TemporaryDirectory() as temp_dir:
            component_file = os.path.join(temp_dir, 'component.json')
            with open(component_file, 'w') as f:
                f.write(
                    '[{"component_id": "B.20.1.1.A", "name": "Test",}]'
                )  # Trailing comma

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stderr_value = stderr.getvalue()

            self.assertIn('Invalid JSON', stderr_value)
            self.assertIn('component.json', stderr_value)

            self.assertEqual(Component.objects.count(), 0)

    def test_ingest_handles_validation_error(self):
        """Test that the command handles validation errors gracefully."""
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'comp_type': 'Structural Component',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'Valid Study',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                },
                {
                    'study_type': 'Analytical Study',
                    'comp_type': 'Mechanical Component',
                    'csl_data': {
                        'type': 'article-journal',
                        'author': [{'family': 'Doe', 'given': 'Jane'}],
                        'issued': {'date-parts': [[2021]]},
                    },
                },
            ]

            reference_file = os.path.join(temp_dir, 'reference.json')
            with open(reference_file, 'w') as f:
                json.dump(reference_data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stderr_value = stderr.getvalue()

            self.assertIn('Error processing Reference', stderr_value)
            self.assertIn('Doe-2021', stderr_value)

            self.assertEqual(Reference.objects.count(), 1)
            self.assertTrue(
                Reference.objects.filter(reference_id='Smith-2020').exists()
            )
            self.assertFalse(
                Reference.objects.filter(reference_id='Doe-2021').exists()
            )

    def test_ingest_handles_invalid_foreign_key(self):
        """Test that the command handles invalid foreign key references gracefully."""
        with tempfile.TemporaryDirectory() as temp_dir:
            component_data = [
                {
                    'component_id': 'B.20.1.1.A',
                    'name': 'CFS Exterior Walls',
                },
            ]

            experiment_data = [
                {
                    'ds_description': 'Damage',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                    'edp_value': '0.025',
                    'ds_class': 'Consequential',
                    'test': 'Smith-2020|Specimen-A|a',  # Non-existent test
                    'label': '01',
                },
            ]

            component_file = os.path.join(temp_dir, 'component.json')
            with open(component_file, 'w') as f:
                json.dump(component_data, f)

            experiment_file = os.path.join(temp_dir, 'observation.json')
            with open(experiment_file, 'w') as f:
                json.dump(experiment_data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stderr_value = stderr.getvalue()

            self.assertEqual(Component.objects.count(), 1)
            self.assertTrue(
                Component.objects.filter(component_id='B.20.1.1.A').exists()
            )

            self.assertEqual(Observation.objects.count(), 0)

            self.assertIn('Error processing Observation', stderr_value)
            self.assertIn('observation_id=Smith-2020|Specimen-A|a|01', stderr_value)

    def test_ingest_reports_unresolved_foreign_key_on_new_model(self):
        """A Specimen whose program doesn't exist fails that record only."""
        with tempfile.TemporaryDirectory() as temp_dir:
            files_data = {
                'component.json': [{'component_id': 'B.20.1.1.A', 'name': 'Wall'}],
                'facility.json': [
                    {'label': 'Lab', 'name': '', 'location': '', 'notes': ''}
                ],
                # No program.json: the specimen's program is the only error.
                'specimen.json': [
                    {
                        'program': 'Missing-2020',
                        'facility': 'Lab',
                        'label': 'S1',
                        'component': 'B.20.1.1.A',
                        'comp_description': 'Wall panel',
                    }
                ],
            }
            for filename, data in files_data.items():
                with open(os.path.join(temp_dir, filename), 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()
            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError) as ctx,
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stderr_value = stderr.getvalue()
            self.assertIn(
                'Error processing Specimen [specimen_id=Missing-2020|S1]:',
                stderr_value,
            )
            self.assertIn('program:', stderr_value)
            self.assertIn('does not exist', stderr_value)
            self.assertNotIn('facility:', stderr_value)
            self.assertNotIn('component:', stderr_value)
            self.assertIn(
                'Specimen processing complete: 0 created, 0 updated, 1 failed.',
                stdout.getvalue(),
            )
            self.assertIn('1 failure(s)', str(ctx.exception))
            self.assertEqual(Specimen.objects.count(), 0)

    def test_ingest_reports_case_only_label_clash_per_record(self):
        """
        A specimen label differing from another only in case is reported for
        that record, not as a crash, and the records after it still load.
        """
        with tempfile.TemporaryDirectory() as temp_dir:

            def specimen(label):
                return {
                    'program': 'Smith-2020',
                    'facility': 'Lab',
                    'label': label,
                    'component': 'B.20.1.1.A',
                    'comp_description': 'Wall panel',
                }

            files_data = {
                'reference.json': [
                    {
                        'study_type': 'Experiment',
                        'csl_data': {
                            'type': 'article-journal',
                            'title': 'T',
                            'author': [{'family': 'Smith', 'given': 'John'}],
                            'issued': {'date-parts': [[2020]]},
                        },
                    }
                ],
                'component.json': [{'component_id': 'B.20.1.1.A', 'name': 'Wall'}],
                'facility.json': [
                    {'label': 'Lab', 'name': '', 'location': '', 'notes': ''}
                ],
                'program.json': [
                    {'label': '', 'name': '', 'notes': '', 'reference': 'Smith-2020'}
                ],
                'specimen.json': [specimen('S6'), specimen('s6'), specimen('S7')],
            }
            for filename, data in files_data.items():
                with open(os.path.join(temp_dir, filename), 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()
            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            self.assertIn(
                'Error processing Specimen [specimen_id=Smith-2020|s6]:',
                stderr.getvalue(),
            )
            self.assertIn(
                'Specimen processing complete: 2 created, 0 updated, 1 failed.',
                stdout.getvalue(),
            )
            self.assertEqual(
                sorted(Specimen.objects.values_list('label', flat=True)),
                ['S6', 'S7'],
            )

    def test_ingest_is_idempotent(self):
        """Test that running ingest multiple times doesn't create duplicates and updates changed records."""
        with tempfile.TemporaryDirectory() as temp_dir:
            # --- 1. Initial Data Setup ---
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'Original Title',
                        'author': [{'family': 'Test', 'given': 'John'}],
                        'issued': {'date-parts': [[2025]]},
                    },
                }
            ]

            component_data = [{'component_id': 'A.10.1.1', 'name': 'Original Name'}]

            fragility_model_data = [
                {
                    'reference': 'Test-2025',
                    'model_id': 'fm-idem',
                    'comp_description': 'Original FM Description',
                    'contributor': 'Test Contributor',
                    'source': 'Laboratory Testing',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                }
            ]

            component_fragility_bridge_data = [
                {
                    'component': 'A.10.1.1',
                    'fragility_model': 'Test-2025|fm-idem',
                }
            ]

            experiment_data = [
                {
                    'ds_description': 'Original EXP Description',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                    'edp_value': '0.015',
                    'ds_class': 'Consequential',
                    'test': 'Test-2025|S1|a',
                    'label': '01',
                }
            ]

            bridge_data = [
                {
                    'observation': 'Test-2025|S1|a|01',
                    'fragility_model': 'Test-2025|fm-idem',
                }
            ]

            fragility_curve_data = [
                {
                    'fragility_model': 'Test-2025|fm-idem',
                    'ds_rank': 1,
                    'ds_description': 'Original FC Description',
                    'median': '0.01',
                    'beta': '0.4',
                }
            ]

            files_data = {
                'reference.json': reference_data,
                'component.json': component_data,
                **_hierarchy_files('Test-2025', {'S1': 'A.10.1.1'}),
                'fragility_model.json': fragility_model_data,
                'component_fragility_model_bridge.json': component_fragility_bridge_data,
                'observation.json': experiment_data,
                'observation_fragility_model_bridge.json': bridge_data,
                'fragility_curve.json': fragility_curve_data,
            }

            for filename, data in files_data.items():
                filepath = os.path.join(temp_dir, filename)
                with open(filepath, 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            with patch(
                'ned_app.management.commands.ingest.build_json_data_file_path',
                side_effect=mock_build_path,
            ):
                # --- 2. First Ingestion: Create Objects ---
                call_command('ingest', stdout=StringIO(), stderr=StringIO())

                self.assertEqual(Reference.objects.count(), 1)
                self.assertEqual(Component.objects.count(), 1)
                self.assertEqual(FragilityModel.objects.count(), 1)
                self.assertEqual(ComponentFragilityModelBridge.objects.count(), 1)
                self.assertEqual(Observation.objects.count(), 1)
                self.assertEqual(ObservationFragilityModelBridge.objects.count(), 1)
                self.assertEqual(FragilityCurve.objects.count(), 1)

                ref = Reference.objects.get(reference_id='Test-2025')
                self.assertEqual(ref.title, 'Original Title')

                comp = Component.objects.get(component_id='A.10.1.1')
                self.assertEqual(comp.name, 'Original Name')

                fm = FragilityModel.objects.get(
                    fragility_model_id='Test-2025|fm-idem'
                )
                self.assertEqual(fm.comp_description, 'Original FM Description')

                exp = Observation.objects.get(observation_id='Test-2025|S1|a|01')
                self.assertEqual(exp.ds_description, 'Original EXP Description')

                bridge = ObservationFragilityModelBridge.objects.get(
                    observation=exp, fragility_model=fm
                )
                self.assertEqual(bridge.observation_id, 'Test-2025|S1|a|01')

                fc = FragilityCurve.objects.get(fragility_model=fm, ds_rank=1)
                self.assertEqual(fc.ds_description, 'Original FC Description')

                # --- 3. Second Ingestion: Same Data, Check for Duplicates ---
                call_command('ingest', stdout=StringIO(), stderr=StringIO())

                self.assertEqual(Reference.objects.count(), 1)
                self.assertEqual(Component.objects.count(), 1)
                self.assertEqual(FragilityModel.objects.count(), 1)
                self.assertEqual(ComponentFragilityModelBridge.objects.count(), 1)
                self.assertEqual(Observation.objects.count(), 1)
                self.assertEqual(ObservationFragilityModelBridge.objects.count(), 1)
                self.assertEqual(FragilityCurve.objects.count(), 1)

                # --- 4. Update Data and Files ---
                reference_data[0]['csl_data']['title'] = 'Updated Title'
                component_data[0]['name'] = 'Updated Name'
                fragility_model_data[0]['comp_description'] = (
                    'Updated FM Description'
                )
                experiment_data[0]['ds_description'] = 'Updated EXP Description'
                fragility_curve_data[0]['ds_description'] = 'Updated FC Description'

                for filename, data in files_data.items():
                    filepath = os.path.join(temp_dir, filename)
                    with open(filepath, 'w') as f:
                        json.dump(data, f)

                # --- 5. Third Ingestion: Update Objects ---
                call_command('ingest', stdout=StringIO(), stderr=StringIO())

                self.assertEqual(Reference.objects.count(), 1)
                self.assertEqual(Component.objects.count(), 1)
                self.assertEqual(FragilityModel.objects.count(), 1)
                self.assertEqual(ComponentFragilityModelBridge.objects.count(), 1)
                self.assertEqual(Observation.objects.count(), 1)
                self.assertEqual(ObservationFragilityModelBridge.objects.count(), 1)
                self.assertEqual(FragilityCurve.objects.count(), 1)

                # --- 6. Verify Updates in Database ---
                ref = Reference.objects.get(reference_id='Test-2025')
                ref.refresh_from_db()
                self.assertEqual(ref.title, 'Updated Title')

                comp = Component.objects.get(component_id='A.10.1.1')
                comp.refresh_from_db()
                self.assertEqual(comp.name, 'Updated Name')

                fm = FragilityModel.objects.get(
                    fragility_model_id='Test-2025|fm-idem'
                )
                fm.refresh_from_db()
                self.assertEqual(fm.comp_description, 'Updated FM Description')

                exp = Observation.objects.get(observation_id='Test-2025|S1|a|01')
                exp.refresh_from_db()
                self.assertEqual(exp.ds_description, 'Updated EXP Description')

                fc = FragilityCurve.objects.get(
                    fragility_model__fragility_model_id='Test-2025|fm-idem',
                    ds_rank=1,
                )
                fc.refresh_from_db()
                self.assertEqual(fc.ds_description, 'Updated FC Description')

            self.assertEqual(Reference.objects.count(), 1)
            self.assertEqual(Component.objects.count(), 1)

            ref.refresh_from_db()
            self.assertEqual(ref.csl_data['title'], 'Updated Title')
            self.assertEqual(ref.title, 'Updated Title')

            comp.refresh_from_db()
            self.assertEqual(comp.name, 'Updated Name')

    def test_ingest_handles_empty_data_file(self):
        """Test that the command handles empty data files (empty JSON list) gracefully."""
        with tempfile.TemporaryDirectory() as temp_dir:
            empty_data = []

            reference_file = os.path.join(temp_dir, 'reference.json')
            with open(reference_file, 'w') as f:
                json.dump(empty_data, f)

            component_file = os.path.join(temp_dir, 'component.json')
            with open(component_file, 'w') as f:
                json.dump(empty_data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with patch(
                'ned_app.management.commands.ingest.build_json_data_file_path',
                side_effect=mock_build_path,
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stdout_value = stdout.getvalue()
            self.assertIn(
                'All data ingestion tasks completed successfully', stdout_value
            )

            stderr_value = stderr.getvalue()
            self.assertEqual(stderr_value, '')

            self.assertEqual(Reference.objects.count(), 0)
            self.assertEqual(Component.objects.count(), 0)

    def test_ingest_rejects_invalid_choice_in_fragility_model(self):
        """
        Verify that ingestion rejects a FragilityModel with an invalid
        edp_metric while still persisting a sibling valid FragilityModel
        in the same file.

        This is the negative-path counterpart to the systematic
        ChoicesValidationTest in test_serializers.py — it confirms that
        the choice-validation enforced by the serializer also takes
        effect when records are being processed by the ingest command.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'Choices Test Reference',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                },
            ]

            fragility_model_data = [
                {
                    'reference': 'Smith-2020',
                    'model_id': 'fm-good',
                    'comp_description': 'Valid fragility model',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                },
                {
                    'reference': 'Smith-2020',
                    'model_id': 'fm-bad',
                    'comp_description': 'Invalid fragility model',
                    'edp_metric': '__INVALID_METRIC__',
                    'edp_unit': 'Ratio',
                },
            ]

            files_data = {
                'reference.json': reference_data,
                'fragility_model.json': fragility_model_data,
            }

            for filename, data in files_data.items():
                filepath = os.path.join(temp_dir, filename)
                with open(filepath, 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stderr_value = stderr.getvalue()

            # The bad record was reported as failed.
            self.assertIn('Error processing FragilityModel', stderr_value)
            self.assertIn('fm-bad', stderr_value)

            # Only the valid FragilityModel was persisted.
            self.assertEqual(FragilityModel.objects.count(), 1)
            self.assertTrue(
                FragilityModel.objects.filter(
                    fragility_model_id='Smith-2020|fm-good'
                ).exists()
            )
            self.assertFalse(
                FragilityModel.objects.filter(
                    fragility_model_id='Smith-2020|fm-bad'
                ).exists()
            )

    def test_ingest_rejects_invalid_choice_in_experiment(self):
        """
        Verify that ingestion rejects an Observation with an invalid
        ds_class while still persisting a sibling valid Observation in
        the same file.

        Complements test_ingest_rejects_invalid_choice_in_fragility_model
        by exercising a different choice field (ds_class, backed by
        DSClassChoices) on a different model.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'Choices Test Reference',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                },
            ]

            component_data = [
                {
                    'component_id': 'B.20.1.1.A',
                    'name': 'CFS Exterior Walls',
                },
            ]

            experiment_data = [
                {
                    'ds_description': 'Cracking',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                    'edp_value': '0.025',
                    'ds_class': 'Consequential',
                    'test': 'Smith-2020|S1|a',
                    'label': 'good',
                },
                {
                    'ds_description': 'Cracking',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                    'edp_value': '0.025',
                    'ds_class': '__INVALID_DS_CLASS__',
                    'test': 'Smith-2020|S1|a',
                    'label': 'bad',
                },
            ]

            files_data = {
                'reference.json': reference_data,
                'component.json': component_data,
                **_hierarchy_files('Smith-2020', {'S1': 'B.20.1.1.A'}),
                'observation.json': experiment_data,
            }

            for filename, data in files_data.items():
                filepath = os.path.join(temp_dir, filename)
                with open(filepath, 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stderr_value = stderr.getvalue()

            # The bad record was reported as failed.
            self.assertIn('Error processing Observation', stderr_value)
            self.assertIn('Smith-2020|S1|a|bad', stderr_value)

            # Only the valid Observation was persisted.
            self.assertEqual(Observation.objects.count(), 1)
            self.assertTrue(
                Observation.objects.filter(
                    observation_id='Smith-2020|S1|a|good'
                ).exists()
            )
            self.assertFalse(
                Observation.objects.filter(
                    observation_id='Smith-2020|S1|a|bad'
                ).exists()
            )

    def test_ingest_rejects_unknown_observation_keys(self):
        """
        An observation.json record with a key outside the serializer's fields
        (an old name, or a field that moved to the hierarchy) fails, naming the
        record and the key, rather than silently dropping the value.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'T',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                }
            ]
            component_data = [{'component_id': 'B.20.1.1.A', 'name': 'Wall'}]
            base = {
                'ds_description': 'Cracking',
                'edp_metric': 'Story Drift Ratio',
                'edp_unit': 'Ratio',
                'ds_class': 'Consequential',
                'test': 'Smith-2020|S1|a',
            }
            experiment_data = [
                {**base, 'label': 'new', 'legacy_ds_rank': 2},
                {**base, 'label': 'commented', '_comment': 'allowed'},
                {**base, 'label': 'old', 'ds_rank': 2, 'material': 'Steel'},
            ]

            files_data = {
                'reference.json': reference_data,
                'component.json': component_data,
                **_hierarchy_files('Smith-2020', {'S1': 'B.20.1.1.A'}),
                'observation.json': experiment_data,
            }
            for filename, data in files_data.items():
                with open(os.path.join(temp_dir, filename), 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stderr = StringIO()
            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=StringIO(), stderr=stderr)

            stderr_value = stderr.getvalue()
            self.assertIn(
                'Error processing Observation [observation_id=Smith-2020|S1|a|old]:',
                stderr_value,
            )
            self.assertIn("unknown key(s) 'ds_rank', 'material'", stderr_value)
            self.assertNotIn('commented', stderr_value)
            self.assertEqual(
                sorted(Observation.objects.values_list('label', flat=True)),
                ['commented', 'new'],
            )
            self.assertEqual(Observation.objects.get(label='new').legacy_ds_rank, 2)

    def _ingest(self, files):
        """Ingest these files; return (stdout, stderr, the CommandError or None)."""
        out, err = StringIO(), StringIO()
        with tempfile.TemporaryDirectory() as data_dir:
            for name, records in files.items():
                with open(os.path.join(data_dir, name), 'w') as f:
                    json.dump(records, f)
            try:
                call_command('ingest', data_dir=data_dir, stdout=out, stderr=err)
            except CommandError as exc:
                return out.getvalue(), err.getvalue(), exc
        return out.getvalue(), err.getvalue(), None

    def _one_of_each(self):
        """A valid record in every file ingest reads."""
        return {
            'reference.json': [
                {
                    'study_type': 'Experiment',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'T',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                }
            ],
            'component.json': [{'component_id': 'B.20.1.1.A', 'name': 'Wall'}],
            **_hierarchy_files('Smith-2020', {'S1': 'B.20.1.1.A'}),
            'observation.json': [
                {
                    'test': 'Smith-2020|S1|a',
                    'label': '01',
                    'ds_description': 'Cracking',
                    'ds_class': 'Consequential',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                }
            ],
            'fragility_model.json': [
                {
                    'reference': 'Smith-2020',
                    'model_id': 'm1',
                    'comp_description': 'Wall',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                }
            ],
            'fragility_curve.json': [
                {
                    'fragility_model': 'Smith-2020|m1',
                    'ds_rank': 1,
                    'ds_description': 'Cracking',
                    'median': 0.01,
                    'beta': 0.4,
                    'basis': 'Experiment',
                }
            ],
            'component_fragility_model_bridge.json': [
                {'component': 'B.20.1.1.A', 'fragility_model': 'Smith-2020|m1'}
            ],
            'observation_fragility_model_bridge.json': [
                {
                    'observation': 'Smith-2020|S1|a|01',
                    'fragility_model': 'Smith-2020|m1',
                }
            ],
        }

    def test_ingest_rejects_an_unknown_key_in_every_file(self):
        _, err, exc = self._ingest(self._one_of_each())
        self.assertIsNone(exc, err)
        for name in self._one_of_each():
            files = self._one_of_each()
            files[name][0]['typo'] = 'value'
            with self.subTest(name=name):
                _, err, exc = self._ingest(files)
                self.assertIsNotNone(exc)
                self.assertIn("unknown key(s) 'typo'", err)

    def test_the_example_data_ingests(self):
        # Contributors copy these files as templates.
        out, err = StringIO(), StringIO()
        example_dir = os.path.join('resources', 'example_data')
        call_command('ingest', data_dir=example_dir, stdout=out, stderr=err)
        self.assertEqual(err.getvalue(), '')
        self.assertNotIn('File not found', out.getvalue())
        self.assertTrue(ComponentFragilityModelBridge.objects.exists())
        self.assertTrue(ObservationFragilityModelBridge.objects.exists())

    def test_ingest_reports_a_missing_test_order(self):
        files = self._one_of_each()
        first = files['test.json'][0]
        files['test.json'] = [
            {**first, 'test_order': 1},
            {**first, 'label': 'b', 'test_order': None},
        ]
        out, err, exc = self._ingest(files)
        self.assertIn('finished with 1 failure(s)', str(exc))
        self.assertIn(
            'Error in test.json: Smith-2020|S1: has 2 tests, so each needs a '
            "test_order; missing on 'b'",
            err,
        )
        self.assertNotIn('completed successfully', out)

    def test_ingest_skips_a_record_that_is_only_a_comment(self):
        files = {
            name: [{'_comment': 'A note'}, *records]
            for name, records in self._one_of_each().items()
        }
        _, err, exc = self._ingest(files)
        self.assertIsNone(exc, err)
        self.assertEqual(Observation.objects.count(), 1)

    def test_ingest_reports_a_file_it_does_not_read(self):
        out, err, exc = self._ingest({
            **self._one_of_each(),
            'experiment.json': [{'id': 'exp0001a'}],
        })
        self.assertIsNotNone(exc)
        self.assertIn('experiment.json is not one of the data files', err)
        self.assertEqual(err.count('is not one of the data files'), 1)
        self.assertNotIn('completed successfully', out)
        # The files it does read are still ingested.
        self.assertEqual(Observation.objects.count(), 1)

    def test_ingest_handles_empty_data_directory(self):
        """Test that the command handles empty data directory (no files found) gracefully."""
        with tempfile.TemporaryDirectory() as temp_dir:

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()

            with patch(
                'ned_app.management.commands.ingest.build_json_data_file_path',
                side_effect=mock_build_path,
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stdout_value = stdout.getvalue()
            self.assertIn(
                'All data ingestion tasks completed successfully', stdout_value
            )

            self.assertIn('File not found, skipping', stdout_value)

            stderr_value = stderr.getvalue()
            self.assertEqual(stderr_value, '')

            self.assertEqual(Reference.objects.count(), 0)
            self.assertEqual(Component.objects.count(), 0)
            self.assertEqual(FragilityModel.objects.count(), 0)
            self.assertEqual(Observation.objects.count(), 0)
            self.assertEqual(ObservationFragilityModelBridge.objects.count(), 0)
            self.assertEqual(FragilityCurve.objects.count(), 0)

    def test_ingest_fails_loudly_and_labels_records_by_lookup_field(self):
        """
        A failing record must make ingest raise CommandError (non-zero exit)
        rather than reporting success, and the error line must identify the
        record by its lookup fields — including bridge records.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            component_data = [{'component_id': 'B.20.1.1.A', 'name': 'Wall'}]
            # The bridge points at a component that does not exist, so it fails.
            bridge_data = [{'component': 'Z.99.9.9.Z', 'fragility_model': 'ref|fm'}]

            files_data = {
                'component.json': component_data,
                'component_fragility_model_bridge.json': bridge_data,
            }
            for filename, data in files_data.items():
                with open(os.path.join(temp_dir, filename), 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stdout = StringIO()
            stderr = StringIO()
            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=stdout, stderr=stderr)

            stderr_value = stderr.getvalue()
            self.assertIn(
                'Error processing ComponentFragilityModelBridge', stderr_value
            )
            self.assertIn('component=Z.99.9.9.Z', stderr_value)
            # The valid sibling still persisted; only the bad bridge failed.
            self.assertEqual(Component.objects.count(), 1)
            self.assertEqual(ComponentFragilityModelBridge.objects.count(), 0)
            # Success banner must not appear when there were failures.
            self.assertNotIn(
                'All data ingestion tasks completed successfully', stdout.getvalue()
            )

    def test_ingest_error_messages_are_human_readable(self):
        """
        Validation failures are reported as 'field: message' lines rather than
        a raw DRF ErrorDetail repr.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            reference_data = [
                {
                    'study_type': 'Experiment',
                    'csl_data': {
                        'type': 'article-journal',
                        'title': 'T',
                        'author': [{'family': 'Smith', 'given': 'John'}],
                        'issued': {'date-parts': [[2020]]},
                    },
                }
            ]
            component_data = [{'component_id': 'B.20.1.1.A', 'name': 'Wall'}]
            experiment_data = [
                {
                    'ds_description': 'y',
                    'edp_metric': 'Story Drift Ratio',
                    'edp_unit': 'Ratio',
                    'edp_value': '0.1',
                    'ds_class': '__INVALID_DS_CLASS__',
                    'test': 'Smith-2020|S1|a',
                    'label': 'bad',
                }
            ]

            files_data = {
                'reference.json': reference_data,
                'component.json': component_data,
                **_hierarchy_files('Smith-2020', {'S1': 'B.20.1.1.A'}),
                'observation.json': experiment_data,
            }
            for filename, data in files_data.items():
                with open(os.path.join(temp_dir, filename), 'w') as f:
                    json.dump(data, f)

            def mock_build_path(filename):
                return os.path.join(temp_dir, filename)

            stderr = StringIO()
            with (
                patch(
                    'ned_app.management.commands.ingest.build_json_data_file_path',
                    side_effect=mock_build_path,
                ),
                self.assertRaises(CommandError),
            ):
                call_command('ingest', stdout=StringIO(), stderr=stderr)

            stderr_value = stderr.getvalue()
            self.assertIn(
                'Error processing Observation [observation_id=Smith-2020|S1|a|bad]:',
                stderr_value,
            )
            self.assertIn('ds_class:', stderr_value)
            self.assertIn('is not a valid choice', stderr_value)
            # The raw ErrorDetail wrapper must not leak through.
            self.assertNotIn('ErrorDetail', stderr_value)


class FormatErrorsTests(SimpleTestCase):
    """Unit tests for ingest._format_errors and _flatten_detail."""

    def test_drf_field_errors_are_prefixed(self):
        exc = DRFValidationError({
            'test_type': ['"X" is not a valid choice.'],
            'component': ['Object with component_id=Z does not exist.'],
        })
        lines = _format_errors(exc)
        self.assertIn('test_type: "X" is not a valid choice.', lines)
        self.assertIn('component: Object with component_id=Z does not exist.', lines)
        self.assertFalse(any('ErrorDetail' in line for line in lines))

    def test_drf_non_field_error_has_no_prefix(self):
        exc = DRFValidationError(['Something is wrong.'])
        self.assertEqual(_format_errors(exc), ['Something is wrong.'])

    def test_django_validation_error_uses_messages(self):
        exc = DjangoValidationError('csl_data is required.')
        self.assertEqual(_format_errors(exc), ['csl_data is required.'])

    def test_generic_exception_uses_str(self):
        self.assertEqual(_format_errors(ValueError('boom')), ['boom'])
