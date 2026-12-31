import re
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from db import _shape_components_df


class TestShapeComponentsDf:
    """Pure DataFrame-transform tests for the post-processing step split out
    of get_components() -- no DB/fixture involved."""

    def test_strips_code_prefix_from_element_and_subelement(self):
        df = pd.DataFrame({
            'Element': ['1 - Exterior Walls'],
            'Subelement': ['1 - Curtain Walls'],
            'major_group': ['B - SHELL'],
            'Group': ['20 - Exterior Enclosure'],
        })
        out = _shape_components_df(df)
        assert out['Element'].tolist() == ['Exterior Walls']
        assert out['Subelement'].tolist() == ['Curtain Walls']

    def test_missing_subelement_becomes_em_dash(self):
        df = pd.DataFrame({
            'Element': ['1 - Roof Coverings'],
            'Subelement': [None],
            'major_group': ['B - SHELL'],
            'Group': ['30 - Roofing'],
        })
        out = _shape_components_df(df)
        assert out['Subelement'].tolist() == ['—']

    def test_missing_major_group_becomes_em_dash(self):
        df = pd.DataFrame({
            'Element': ['1 - Foo'],
            'Subelement': ['1 - Bar'],
            'major_group': [None],
            'Group': [None],
        })
        out = _shape_components_df(df)
        assert out['major_group'].tolist() == ['—']

    def test_group_gets_major_group_letter_prefixed(self):
        df = pd.DataFrame({
            'Element': ['1 - Foo'],
            'Subelement': ['1 - Bar'],
            'major_group': ['B - SHELL'],
            'Group': ['20 - Exterior Enclosure'],
        })
        out = _shape_components_df(df)
        assert out['Group'].tolist() == ['B20 - Exterior Enclosure']

    def test_does_not_mutate_input_dataframe(self):
        df = pd.DataFrame({
            'Element': ['1 - Foo'],
            'Subelement': ['1 - Bar'],
            'major_group': ['B - SHELL'],
            'Group': ['20 - Exterior Enclosure'],
        })
        _shape_components_df(df)
        assert df['Element'].tolist() == ['1 - Foo']
        assert df['Group'].tolist() == ['20 - Exterior Enclosure']


class TestGetComponents:
    def test_returns_one_row_per_component(self, db_module):
        df = db_module.get_components()
        assert sorted(df['ID'].tolist()) == ['B2011', 'B2012', 'B3011', 'D4011']

    def test_specimen_observation_and_fragility_model_counts(self, db_module):
        df = db_module.get_components().set_index('ID')
        # B2011 has two specimens with one observation each, and one fragility
        # model.
        assert df.loc['B2011', '# Specimens'] == 2
        assert df.loc['B2011', '# Observations'] == 2
        assert df.loc['B2011', '# Fragility Models'] == 1
        # B3011 has none.
        assert df.loc['B3011', '# Specimens'] == 0
        assert df.loc['B3011', '# Observations'] == 0
        assert df.loc['B3011', '# Fragility Models'] == 0

    def test_a_specimen_tested_twice_counts_once(self, db_module):
        # B2012's one specimen has 2 tests and 3 observations, so counting the
        # wrong record gives a different number.
        df = db_module.get_components().set_index('ID')
        assert df.loc['B2012', '# Specimens'] == 1
        assert df.loc['B2012', '# Observations'] == 3

    def test_specimens_that_share_a_name_are_counted_apart(
        self, db_module, fixture_db_path
    ):
        # Papers reuse names such as "S1", so the count must go by id.
        conn = sqlite3.connect(fixture_db_path)
        try:
            conn.execute(
                "UPDATE ned_app_specimen SET name = 'S1' "
                "WHERE specimen_id = 'Smith-2020|S3'"
            )
            conn.commit()
        finally:
            conn.close()
        df = db_module.get_components().set_index('ID')
        assert df.loc['B2011', '# Specimens'] == 2

    def test_counts_deduplicate_the_join_cross_product(self, db_module):
        """D4011 has 2 specimens, 3 observations and 2 fragility models, which
        the two LEFT JOINs in _COMPONENTS_QUERY expand into 6 rows before the
        aggregate runs. Dropping any of the COUNT(DISTINCT ...) yields 6 here.
        """
        df = db_module.get_components().set_index('ID')
        assert df.loc['D4011', '# Specimens'] == 2
        assert df.loc['D4011', '# Observations'] == 3
        assert df.loc['D4011', '# Fragility Models'] == 2

    def test_group_letter_prefix_applied_through_full_query(self, db_module):
        df = db_module.get_components().set_index('ID')
        assert df.loc['B2011', 'Group'] == 'B20 - Exterior Enclosure'
        assert df.loc['B3011', 'Group'] == 'B30 - Roofing'

    def test_result_is_cached_across_calls(self, db_module, monkeypatch):
        """The second call must be served from cache without re-querying.

        Asserting only that the two results are equal -- or that they are
        distinct objects -- does not separate the cached case from the
        uncached one: pd.read_sql builds a fresh, equal DataFrame on every
        call, so both assertions hold with @st.cache_data removed. Counting
        connections is what actually pins the decorator down.
        """
        connect_count = 0
        real_connect = sqlite3.connect

        def counting_connect(*args, **kwargs):
            nonlocal connect_count
            connect_count += 1
            return real_connect(*args, **kwargs)

        monkeypatch.setattr(sqlite3, 'connect', counting_connect)

        first = db_module.get_components()
        assert connect_count == 1
        second = db_module.get_components()
        assert connect_count == 1

        pd.testing.assert_frame_equal(first, second)


class TestGetDatabaseTotals:
    def test_counts_each_record_once(self, db_module, fixture_db_path):
        # A second component for Smith-2020|M1. Adding up the components' counts
        # would now report 4 fragility models.
        conn = sqlite3.connect(fixture_db_path)
        try:
            conn.execute(
                'INSERT INTO ned_app_componentfragilitymodelbridge '
                "(component_id, fragility_model_id) VALUES ('B.20.1.2', "
                "'Smith-2020|M1')"
            )
            conn.commit()
        finally:
            conn.close()
        assert db_module.get_components()['# Fragility Models'].sum() == 4
        assert db_module.get_database_totals() == {
            'specimens': 5,
            'observations': 8,
            'fragility_models': 3,
        }


class TestGetMajorGroups:
    def test_returns_sorted_unique_major_groups(self, db_module):
        assert db_module.get_major_groups() == ['B - Shell', 'D - Services']


class TestGetGroups:
    def test_no_filter_returns_all_groups(self, db_module):
        groups = db_module.get_groups()
        assert groups == [
            'B20 - Exterior Enclosure',
            'B30 - Roofing',
            'D40 - Fire Protection',
        ]

    def test_filtered_by_major_group(self, db_module):
        groups = db_module.get_groups('B - Shell')
        assert groups == ['B20 - Exterior Enclosure', 'B30 - Roofing']

    def test_all_groups_sentinel_returns_everything(self, db_module):
        assert db_module.get_groups('All groups') == db_module.get_groups()


class TestGetComponentFragilityModels:
    def test_returns_linked_models(self, db_module):
        df = db_module.get_component_fragility_models('B2011')
        assert df['Fragility Model ID'].tolist() == ['Smith-2020|M1']

    def test_number_of_damage_states_counts_the_curves(self, db_module):
        # The models' linked observations must not multiply the count.
        df = db_module.get_component_fragility_models('D4011')
        counts = df.set_index('Fragility Model ID')['# Damage States']
        assert counts.to_dict() == {'Lee-2022|M1': 2, 'Lee-2022|M2': 0}

    def test_number_of_specimens_counts_linked_specimens_once(self, db_module):
        # Lee-2022|M1 is linked to two observations of one specimen, and
        # Lee-2022|M2 to none.
        df = db_module.get_component_fragility_models('D4011')
        counts = df.set_index('Fragility Model ID')['# Specimens']
        assert counts.to_dict() == {'Lee-2022|M1': 1, 'Lee-2022|M2': 0}

    def test_component_without_models_returns_empty(self, db_module):
        df = db_module.get_component_fragility_models('B3011')
        assert df.empty


class TestGetFragilityModels:
    def test_returns_all_models_with_component_id(self, db_module):
        df = db_module.get_fragility_models().set_index('fragility_model_id')
        assert sorted(df.index) == [
            'Lee-2022|M1',
            'Lee-2022|M2',
            'Smith-2020|M1',
        ]
        assert df.loc['Smith-2020|M1', 'comp_id'] == 'B2011'
        assert df.loc['Lee-2022|M1', 'comp_id'] == 'D4011'


class TestGetReference:
    def test_returns_reference_row(self, db_module):
        df = db_module.get_reference('Smith-2020')
        assert df.iloc[0]['title'] == 'A Study of Curtain Walls'
        assert df.iloc[0]['year'] == 2020

    def test_csl_data_falls_back_to_url_when_no_doi(self, db_module):
        df = db_module.get_reference('Jones-2021')
        assert '"URL"' in df.iloc[0]['csl_data']


class TestGetFragilityModelDetail:
    def test_returns_model_row(self, db_module):
        df = db_module.get_fragility_model_detail('Smith-2020|M1')
        assert df.iloc[0]['fragility_model_id'] == 'Smith-2020|M1'
        assert df.iloc[0]['reference_id'] == 'Smith-2020'


class TestGetFragilityCurves:
    def test_returns_curves_ordered_by_ds_rank(self, db_module):
        df = db_module.get_fragility_curves('Smith-2020|M1')
        assert df['DS Rank'].tolist() == [1]
        assert float(df.iloc[0]['Median']) == pytest.approx(0.02)


class TestGetFragilityModelExperiments:
    def test_returns_experiments_linked_via_bridge(self, db_module):
        df = db_module.get_fragility_model_experiments('Smith-2020|M1')
        assert df['experiment_id'].tolist() == ['Smith-2020|S1|1|01']
        assert df.iloc[0]['Source'] == 'Smith, 2020'


class TestGetFragilityModelAvailableExperiments:
    def test_returns_same_component_experiments_not_linked(self, db_module):
        df = db_module.get_fragility_model_available_experiments('Smith-2020|M1')
        assert df['experiment_id'].tolist() == ['Smith-2020|S3|1|01']
        assert df.iloc[0]['Source'] == 'Smith, 2020'

    def test_excludes_experiments_on_other_components(self, db_module):
        df = db_module.get_fragility_model_available_experiments('Smith-2020|M1')
        assert 'Jones-2021|S2|1|01' not in df['experiment_id'].tolist()

    def test_excludes_experiment_already_linked_to_the_model(self, db_module):
        df = db_module.get_fragility_model_available_experiments('Smith-2020|M1')
        assert 'Smith-2020|S1|1|01' not in df['experiment_id'].tolist()


class TestGetFragilityModelAvailableExperimentsExport:
    def test_includes_citation_fields(self, db_module):
        df = db_module.get_fragility_model_available_experiments_export(
            'Smith-2020|M1'
        )
        assert df['Experiment ID'].tolist() == ['Smith-2020|S3|1|01']
        row = df.iloc[0]
        assert row['author'] == 'Smith'
        assert row['year'] == 2020
        assert row['Specimen'] == 'S3'


class TestGetExperimentFragilityModels:
    def test_reverse_lookup_from_experiment(self, db_module):
        df = db_module.get_experiment_fragility_models('Smith-2020|S1|1|01')
        assert df['Fragility Model ID'].tolist() == ['Smith-2020|M1']

    def test_counts_specimens_and_damage_states_once(self, db_module):
        df = db_module.get_experiment_fragility_models('Lee-2022|S1|1|01')
        assert df['Fragility Model ID'].tolist() == ['Lee-2022|M1']
        assert df.iloc[0]['# Specimens'] == 1
        assert df.iloc[0]['# Damage States'] == 2

    def test_experiment_without_models_returns_empty(self, db_module):
        df = db_module.get_experiment_fragility_models('Jones-2021|S2|1|01')
        assert df.empty


class TestGetComponentSpecimens:
    def test_one_row_per_specimen_with_its_observations_counted(self, db_module):
        # B2012's one specimen was tested twice and has three observations.
        df = db_module.get_component_specimens('B2012')
        assert df[['Specimen', '# Observations']].values.tolist() == [['S2', 3]]

    @pytest.mark.parametrize(
        'query', ['get_component_specimens', 'get_component_specimens_export']
    )
    def test_agrees_with_the_counts_in_the_component_list(self, db_module, query):
        for _, row in db_module.get_components().iterrows():
            df = getattr(db_module, query)(row['ID'])
            assert len(df) == row['# Specimens']
            assert df['# Observations'].sum() == row['# Observations']

    def test_export_includes_citation_fields(self, db_module):
        df = db_module.get_component_specimens_export('B2011')
        assert {'author', 'year', 'title', 'csl_data'} <= set(df.columns)
        assert df['Specimen ID'].is_unique


class TestGetComponentExperiments:
    def test_returns_experiments_for_component(self, db_module):
        df = db_module.get_component_experiments('B2011')
        assert df['experiment_id'].tolist() == [
            'Smith-2020|S1|1|01',
            'Smith-2020|S3|1|01',
        ]
        assert df.iloc[0]['NISTIR Subelement'] == '1 - Exterior Wall Construction'
        assert df.iloc[0]['Notes'] == 'Damage taken from Table 2'


class TestGetComponentExperimentsExport:
    def test_includes_citation_fields(self, db_module):
        df = db_module.get_component_experiments_export('B2011')
        row = df.iloc[0]
        assert row['author'] == 'Smith'
        assert row['year'] == 2020
        assert row['title'] == 'A Study of Curtain Walls'
        assert row['Test Type'] == 'Dynamic, uniaxial'


class TestGetExperimentDetail:
    def test_returns_full_experiment_row(self, db_module):
        df = db_module.get_experiment_detail('Smith-2020|S1|1|01')
        row = df.iloc[0]
        assert row['Specimen'] == 'S1'
        assert row['reference_id'] == 'Smith-2020'
        assert row['DS Class'] == 'Consequential'


class TestObservationFlatView:
    """The ned_app_observation_flat view (ui/sql/observation_flat.sql) that
    _connect() creates, and that ui/db.py's observation queries read."""

    def test_one_row_per_observation(self, db_module):
        conn = db_module._connect()
        try:
            observations = conn.execute(
                'SELECT observation_id FROM ned_app_observation'
            ).fetchall()
            rows = conn.execute(
                'SELECT observation_id FROM ned_app_observation_flat'
            ).fetchall()
        finally:
            conn.close()
        assert observations
        assert sorted(rows) == sorted(observations)

    def test_columns_cover_every_column_db_py_selects(self, db_module):
        # Every observation query aliases the view as `e`, so scanning for
        # `e.<column>` finds everything ui/db.py reads from it. The lookahead
        # skips the "e.g." in its docstrings.
        source = Path(db_module.__file__).read_text(encoding='utf-8')
        selected = set(re.findall(r'\be\.(\w+)\b(?!\.)', source))
        conn = db_module._connect()
        try:
            cursor = conn.execute('SELECT * FROM ned_app_observation_flat LIMIT 0')
            columns = {d[0] for d in cursor.description}
        finally:
            conn.close()
        assert selected
        assert selected <= columns, sorted(selected - columns)

    def test_connect_fails_on_a_database_with_the_old_columns(
        self, db_module, fixture_db_path
    ):
        # legacy_ds_rank used to be ds_rank. SQLite accepts the view
        # anyway, so only _connect()'s probe turns this into an error.
        conn = sqlite3.connect(fixture_db_path)
        try:
            conn.execute(
                'ALTER TABLE ned_app_observation '
                'RENAME COLUMN legacy_ds_rank TO ds_rank'
            )
            conn.commit()
        finally:
            conn.close()
        with pytest.raises(sqlite3.OperationalError, match='legacy_ds_rank'):
            db_module._connect()

    def test_blank_specimen_name_shows_the_label(self, db_module, fixture_db_path):
        conn = sqlite3.connect(fixture_db_path)
        try:
            conn.execute(
                "UPDATE ned_app_specimen SET name = '', label = 'S1_label' "
                "WHERE specimen_id = 'Smith-2020|S1'"
            )
            conn.execute(
                "UPDATE ned_app_specimen SET name = 'Specimen 2' "
                "WHERE specimen_id = 'Jones-2021|S2'"
            )
            conn.commit()
        finally:
            conn.close()
        conn = db_module._connect()
        try:
            rows = conn.execute(
                'SELECT observation_id, specimen FROM ned_app_observation_flat'
            ).fetchall()
        finally:
            conn.close()
        names = {oid.rsplit('|', 2)[0]: specimen for oid, specimen in rows}
        assert names['Smith-2020|S1'] == 'S1_label'
        assert names['Jones-2021|S2'] == 'Specimen 2'
