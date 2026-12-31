"""
Tests for ui/sql/observation_flat.sql against the migrated schema.

The UI tests run the view on tables written by hand, so a column that Django
names or stores differently would go unnoticed there. These tests run it on the
tables the migrations build and compare every column with the ORM.
"""

import os

from django.conf import settings
from django.db import connection
from django.test import TestCase

from ned_app.models import (
    Component,
    Facility,
    Observation,
    Program,
    Reference,
    Specimen,
    Test,
)

FLAT_VIEW_SQL = os.path.join(settings.BASE_DIR, 'ui', 'sql', 'observation_flat.sql')


def _number(value):
    """A decimal as SQLite returns it."""
    return None if value is None else float(value)


def _expected_row(observation):
    """The flat row an observation should have, built from the ORM."""
    test = observation.test
    specimen = test.specimen
    return {
        'observation_id': observation.observation_id,
        'reference_id': specimen.effective_reference_id,
        'specimen': specimen.name or specimen.label,
        'specimen_inspection_sequence': (
            '' if test.test_order is None else str(test.test_order)
        ),
        'contributor': specimen.contributor,
        'component_id': specimen.component_id,
        'comp_detail': specimen.comp_detail,
        'material': specimen.material,
        'size_class': specimen.size_class,
        'governing_design_standard': specimen.governing_design_standard,
        'design_objective': specimen.design_objective,
        'comp_description': specimen.comp_description,
        'test_type': test.test_type,
        'loading_protocol': test.loading_protocol,
        'peak_test_amplitude': test.peak_test_amplitude,
        'location': specimen.facility.location,
        'prior_damage_repaired': observation.legacy_prior_damage_repaired,
        'prior_damage': observation.legacy_prior_damage,
        'ds_rank': observation.legacy_ds_rank,
        'ds_description': observation.ds_description,
        'ds_class': observation.ds_class,
        'edp_metric': observation.edp_metric,
        'edp_unit': observation.edp_unit,
        'edp_value': _number(observation.edp_value),
        'alt_edp_metric': observation.alt_edp_metric,
        'alt_edp_unit': observation.alt_edp_unit,
        'alt_edp_value': _number(observation.alt_edp_value),
        'notes': observation.notes,
    }


class ObservationFlatViewTests(TestCase):
    # Show a long row difference in full.
    maxDiff = None

    @classmethod
    def setUpTestData(cls):
        references = [
            Reference.objects.create(
                reference_id=f'{family}-2020',
                csl_data={
                    'type': 'article-journal',
                    'title': f'A study by {family}',
                    'author': [{'family': family}],
                    'issued': {'date-parts': [[2020]]},
                },
            )
            for family in ('Smith', 'Jones')
        ]
        cls.program = Program.objects.create(reference=references[0])
        cls.facility = Facility.objects.create(
            label='Lab', name='Lab name', location='Lab location', notes='Lab notes'
        )
        component = Component.objects.create(
            component_id='C.10.1.1', name='Partitions'
        )

        # Every value differs, so a column that reads the wrong field shows.
        cls.named = Specimen.objects.create(
            program=cls.program,
            facility=cls.facility,
            reference=references[1],
            component=component,
            label='S1',
            name='Specimen one',
            contributor='A contributor',
            comp_detail='A detail',
            material='A material',
            size_class='A size',
            governing_design_standard='A standard',
            design_objective='Code compliant',
            comp_description='A description',
            notes='Specimen notes',
        )
        cls.unnamed = Specimen.objects.create(
            program=cls.program,
            facility=cls.facility,
            component=component,
            label='S2',
            comp_description='Another description',
        )
        cls.ordered = Test.objects.create(
            specimen=cls.named,
            label='T7',
            test_order=7,
            test_type='Dynamic, uniaxial',
            loading_protocol='A protocol',
            peak_test_amplitude='An amplitude',
            prior_damage='Test prior damage',
            prior_damage_repaired='Test repair',
            notes='Test notes',
        )
        cls.unordered = Test.objects.create(
            specimen=cls.unnamed,
            label='a',
            test_type='Quasi-static Cyclic, uniaxial',
        )
        Observation.objects.create(
            test=cls.ordered,
            label='01',
            damage_location='A location',
            ds_description='A damage state',
            ds_class='Consequential',
            edp_metric='Story Drift Ratio',
            edp_unit='Ratio',
            edp_value=0.01,
            alt_edp_metric='Peak Floor Acceleration, horizontal',
            alt_edp_unit='Unit g',
            alt_edp_value=1.5,
            notes='Observation notes',
            legacy_prior_damage='Legacy prior damage',
            legacy_prior_damage_repaired='Legacy repair',
            legacy_ds_rank=3,
        )
        for label in ('01', '02'):
            Observation.objects.create(
                test=cls.unordered,
                label=label,
                ds_description=f'Damage state {label}',
                ds_class='Inconsequential',
                edp_metric='Story Drift Ratio',
                edp_unit='Ratio',
            )

    def _rows(self):
        """Create the view and return its rows by observation_id."""
        with open(FLAT_VIEW_SQL, encoding='utf-8') as f:
            create_view = f.read()
        with connection.cursor() as cursor:
            cursor.execute(create_view)
            cursor.execute('SELECT * FROM ned_app_observation_flat')
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        by_id = {row['observation_id']: row for row in rows}
        self.assertEqual(len(by_id), len(rows), 'an observation has several rows')
        return by_id

    def test_the_view_matches_the_orm(self):
        expected = {
            o.observation_id: _expected_row(o) for o in Observation.objects.all()
        }
        self.assertEqual(len(expected), 3)
        self.assertEqual(self._rows(), expected)

    def test_the_rules_the_view_applies(self):
        # Literal values, so a mistake the ORM shares would show too.
        rows = self._rows()
        named, unnamed = rows['Smith-2020|S1|T7|01'], rows['Smith-2020|S2|a|01']
        for column, named_value, unnamed_value in (
            ('reference_id', 'Jones-2020', 'Smith-2020'),
            ('specimen', 'Specimen one', 'S2'),
            ('specimen_inspection_sequence', '7', ''),
            ('location', 'Lab location', 'Lab location'),
            ('prior_damage', 'Legacy prior damage', ''),
            ('prior_damage_repaired', 'Legacy repair', ''),
        ):
            with self.subTest(column=column):
                self.assertEqual(named[column], named_value)
                self.assertEqual(unnamed[column], unnamed_value)
