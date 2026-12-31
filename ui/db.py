import os
import sqlite3

import pandas as pd
import streamlit as st

_DEFAULT_DB = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'backend', 'db.sqlite3'
)
_DB_PATH = os.environ.get('DB_PATH', _DEFAULT_DB)

# Creates the ned_app_observation_flat TEMP view the observation queries read.
_FLAT_VIEW_SQL = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'sql', 'observation_flat.sql'
)


def _connect() -> sqlite3.Connection:
    """Open the database with the flat observation view created on it.

    Reads _DB_PATH at call time, since tests patch it.
    The view is TEMP, so it lives only on this connection and the database
    file never stores it. Not cached: st.cache_data caches the DataFrames.
    """
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    try:
        with open(_FLAT_VIEW_SQL, encoding='utf-8') as f:
            conn.execute(f.read())
        # SQLite checks a view's columns only when it is read, so probe it
        # here: a database with the old columns fails at connect.
        conn.execute('SELECT * FROM ned_app_observation_flat LIMIT 0')
    except Exception:
        conn.close()
        raise
    return conn


_COMPONENTS_QUERY = """
SELECT
    c.id                                    AS "ID",
    c.major_group                           AS major_group,
    c."group"                               AS "Group",
    c.element                               AS "Element",
    c.subelement                            AS "Subelement",
    c.name                                  AS "Name",
    COUNT(DISTINCT e.specimen_id)           AS "# Specimens",
    COUNT(DISTINCT e.observation_id)        AS "# Observations",
    COUNT(DISTINCT b.fragility_model_id)    AS "# Fragility Models"
FROM ned_app_component c
LEFT JOIN ned_app_observation_flat e
       ON e.component_id = c.component_id
LEFT JOIN ned_app_componentfragilitymodelbridge b
       ON b.component_id = c.component_id
GROUP BY c.id, c.major_group, c."group", c.element, c.subelement, c.name
ORDER BY c.id
"""


def _shape_components_df(df: pd.DataFrame) -> pd.DataFrame:
    """Post-process the raw components query result.

    Strips the "<code> - " prefix off Element/Subelement (the code is
    redundant once grouped under the Group column), and rebuilds Group to
    lead with the major-group letter (e.g. "20 - Exterior Enclosure" ->
    "B20 - Exterior Enclosure") so groups from different major groups with
    the same numeric code don't collide.
    """
    df = df.copy()
    df['Element'] = df['Element'].str.split(' - ', n=1).str[-1].fillna('—')
    df['Subelement'] = df['Subelement'].str.split(' - ', n=1).str[-1].fillna('—')
    df['major_group'] = df['major_group'].fillna('—')

    major_letter = df['major_group'].str.split(' - ', n=1).str[0]
    group_split = df['Group'].str.split(' - ', n=1)
    df['Group'] = (
        major_letter + group_split.str[0] + ' - ' + group_split.str[1]
    ).fillna('—')

    return df


@st.cache_data
def get_components() -> pd.DataFrame:
    conn = _connect()
    try:
        df = pd.read_sql(_COMPONENTS_QUERY, conn)
    finally:
        conn.close()

    return _shape_components_df(df)


@st.cache_data
def get_database_totals() -> dict[str, int]:
    """How many specimens, observations and fragility models the database has.

    Counted from the tables, not by adding up ``get_components()``: a fragility
    model linked to several components would be counted once for each."""
    conn = _connect()
    try:
        row = conn.execute("""
            SELECT
                (SELECT COUNT(*) FROM ned_app_specimen),
                (SELECT COUNT(*) FROM ned_app_observation),
                (SELECT COUNT(*) FROM ned_app_fragilitymodel)
        """).fetchone()
    finally:
        conn.close()
    return dict(zip(('specimens', 'observations', 'fragility_models'), row))


def get_major_groups() -> list[str]:
    df = get_components()
    return sorted(df['major_group'].dropna().unique().tolist())


def get_groups(major_group_filter: str | None = None) -> list[str]:
    df = get_components()
    if major_group_filter and major_group_filter != 'All groups':
        df = df[df['major_group'] == major_group_filter]
    groups = df['Group'].replace('—', pd.NA).dropna().unique().tolist()
    return sorted(groups)


_MAJOR_GROUP_OPTION_PREFIX = '__major__'
_GROUP_OPTION_INDENT = ' ' * 4


def group_filter_options() -> tuple[list[str], dict[str, str]]:
    """Build a single combined Group filter's option list and display labels.

    Each major group appears once as an un-indented header entry, immediately
    followed by its groups indented beneath it — a lightweight stand-in for a
    disabled separator, since a Streamlit selectbox can't mark an individual
    option unselectable. Feed the chosen option to `resolve_group_filter()`.
    """
    options = ['All groups']
    labels = {'All groups': 'All groups'}
    for major in get_major_groups():
        header = f'{_MAJOR_GROUP_OPTION_PREFIX}{major}'
        options.append(header)
        labels[header] = major
        for group in get_groups(major):
            options.append(group)
            labels[group] = f'{_GROUP_OPTION_INDENT}{group}'
    return options, labels


def resolve_group_filter(option: str) -> tuple[str | None, str | None]:
    """Split a `group_filter_options()` selection into `(major_group, group)`
    filter values, either of which is None when not applicable."""
    if option == 'All groups':
        return None, None
    if option.startswith(_MAJOR_GROUP_OPTION_PREFIX):
        return option[len(_MAJOR_GROUP_OPTION_PREFIX) :], None
    return None, option


@st.cache_data
def get_component_fragility_models(component_id: str) -> pd.DataFrame:
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                fm.fragility_model_id   AS "Fragility Model ID",
                fm.comp_detail          AS "Component Detail",
                fm.material             AS "Material",
                fm.size_class           AS "Size Class",
                fm.comp_description     AS "Component Description",
                (
                    SELECT COUNT(DISTINCT fc.ds_rank)
                    FROM ned_app_fragilitycurve fc
                    WHERE fc.fragility_model_id = fm.fragility_model_id
                )                       AS "# Damage States",
                COUNT(DISTINCT e.specimen_id) AS "# Specimens"
            FROM ned_app_componentfragilitymodelbridge b
            JOIN ned_app_fragilitymodel fm ON fm.fragility_model_id = b.fragility_model_id
            JOIN ned_app_component c ON c.component_id = b.component_id
            LEFT JOIN ned_app_observationfragilitymodelbridge efmb
                   ON efmb.fragility_model_id = fm.fragility_model_id
            LEFT JOIN ned_app_observation_flat e
                   ON e.observation_id = efmb.observation_id
            WHERE c.id = ?
            GROUP BY fm.fragility_model_id, fm.comp_detail, fm.material,
                     fm.size_class, fm.comp_description
            ORDER BY fm.fragility_model_id
            """,
            conn,
            params=(component_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_component_fragility_models_export(component_id: str) -> pd.DataFrame:
    """All fragility models for a component with the full set of fields shown
    on the Fragility Model view page — one row per fragility curve (damage
    state), with model attributes repeated. Includes the reference columns
    needed to build the citation ('author', 'year', 'title', 'csl_data')."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                fm.fragility_model_id   AS "Fragility Model ID",
                fm.p58_fragility        AS "P-58 Fragility",
                fm.comp_detail          AS "Component Detail",
                fm.material             AS "Material",
                fm.size_class           AS "Size Class",
                fm.comp_description     AS "Component Description",
                fm.edp_metric           AS "EDP Metric",
                fm.edp_unit             AS "EDP Unit",
                fm.contributor          AS "Contributor",
                fm.source               AS "Source",
                r.author                AS "author",
                r.year                  AS "year",
                r.title                 AS "title",
                r.csl_data              AS "csl_data",
                r.study_type            AS "Study Type",
                fc.ds_rank              AS "DS Rank",
                fc.ds_description       AS "DS Description",
                fc.basis                AS "Basis",
                fc.num_observations     AS "# Observations",
                fc.median               AS "Median",
                fc.beta                 AS "Beta",
                fc.probability          AS "Probability"
            FROM ned_app_componentfragilitymodelbridge b
            JOIN ned_app_fragilitymodel fm ON fm.fragility_model_id = b.fragility_model_id
            JOIN ned_app_component c ON c.component_id = b.component_id
            LEFT JOIN ned_app_reference r ON r.reference_id = fm.reference_id
            LEFT JOIN ned_app_fragilitycurve fc ON fc.fragility_model_id = fm.fragility_model_id
            WHERE c.id = ?
            ORDER BY fm.fragility_model_id, fc.ds_rank
            """,
            conn,
            params=(component_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_component_for_fragility_model(fragility_model_id: str) -> str | None:
    """The id of a component associated with a fragility model, via the
    many-to-many component-fragility-model bridge. A model can be linked to
    more than one component; this returns the first (by component id), which
    is sufficient for backfilling a missing 'component' deep-link param."""
    conn = _connect()
    try:
        df = pd.read_sql(
            """
            SELECT c.id
            FROM ned_app_componentfragilitymodelbridge b
            JOIN ned_app_component c ON c.component_id = b.component_id
            WHERE b.fragility_model_id = ?
            ORDER BY c.id
            LIMIT 1
            """,
            conn,
            params=(fragility_model_id,),
        )
    finally:
        conn.close()
    return df.iloc[0]['id'] if not df.empty else None


@st.cache_data
def get_component_for_experiment(experiment_id: str) -> str | None:
    """The id of the component an experiment belongs to, for backfilling a
    missing 'component' deep-link param."""
    conn = _connect()
    try:
        df = pd.read_sql(
            """
            SELECT c.id
            FROM ned_app_observation_flat e
            JOIN ned_app_component c ON c.component_id = e.component_id
            WHERE e.observation_id = ?
            """,
            conn,
            params=(experiment_id,),
        )
    finally:
        conn.close()
    return df.iloc[0]['id'] if not df.empty else None


@st.cache_data
def get_fragility_models() -> pd.DataFrame:
    """All fragility models paired with the (human-readable) component id they
    belong to, so the list can be filtered by component/taxonomy/search."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                fm.fragility_model_id   AS fragility_model_id,
                fm.comp_detail          AS comp_detail,
                fm.material             AS material,
                c.id                    AS comp_id
            FROM ned_app_componentfragilitymodelbridge b
            JOIN ned_app_fragilitymodel fm ON fm.fragility_model_id = b.fragility_model_id
            JOIN ned_app_component c ON c.component_id = b.component_id
            ORDER BY fm.fragility_model_id
            """,
            conn,
        )
    finally:
        conn.close()


@st.cache_data
def get_reference(reference_id: str) -> pd.DataFrame:
    conn = _connect()
    try:
        return pd.read_sql(
            'SELECT reference_id, title, author, year, study_type, comp_type, csl_data '
            'FROM ned_app_reference WHERE reference_id = ?',
            conn,
            params=(reference_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_fragility_model_detail(fragility_model_id: str) -> pd.DataFrame:
    conn = _connect()
    try:
        return pd.read_sql(
            'SELECT fragility_model_id, reference_id, p58_fragility, '
            'comp_detail, material, size_class, comp_description, '
            'edp_metric, edp_unit, contributor, source '
            'FROM ned_app_fragilitymodel WHERE fragility_model_id = ?',
            conn,
            params=(fragility_model_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_fragility_curves(fragility_model_id: str) -> pd.DataFrame:
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                ds_rank             AS "DS Rank",
                ds_description      AS "DS Description",
                basis               AS "Basis",
                num_observations    AS "# Observations",
                median              AS "Median",
                beta                AS "Beta",
                probability         AS "Probability"
            FROM ned_app_fragilitycurve
            WHERE fragility_model_id = ?
            ORDER BY ds_rank
            """,
            conn,
            params=(fragility_model_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_fragility_model_experiments(fragility_model_id: str) -> pd.DataFrame:
    """Experiments underlying a fragility model, via the experiment–fragility
    model bridge, with the same summary fields as the component experiments
    table."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.observation_id        AS "experiment_id",
                e.specimen_id           AS "specimen_id",
                e.specimen              AS "Specimen",
                r.author || ', ' || r.year AS "Source",
                COALESCE(
                    json_extract(r.csl_data, '$.DOI'),
                    json_extract(r.csl_data, '$.URL')
                )                       AS "doi",
                e.test_type             AS "Test Type",
                e.location              AS "Location",
                c.name                  AS "Component Type",
                e.comp_detail           AS "Component Detail",
                e.design_objective      AS "Design Objective",
                e.comp_description      AS "Component Description",
                e.ds_description        AS "Damage Description",
                e.edp_metric            AS "EDP Metric",
                e.edp_unit              AS "EDP Unit",
                e.edp_value             AS "EDP Value",
                e.ds_rank               AS "DS Rank",
                e.ds_class              AS "DS Class",
                e.notes                 AS "Notes",
                e.reference_id          AS "Reference ID",
                c.subelement            AS "NISTIR Subelement"
            FROM ned_app_observationfragilitymodelbridge b
            JOIN ned_app_observation_flat e ON e.observation_id = b.observation_id
            JOIN ned_app_component c ON c.component_id = e.component_id
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE b.fragility_model_id = ?
            ORDER BY e.reference_id, e.specimen, e.ds_rank, e.observation_id
            """,
            conn,
            params=(fragility_model_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_fragility_model_experiments_export(fragility_model_id: str) -> pd.DataFrame:
    """All experiments underlying a fragility model with the full set of
    fields shown on the Experiment view page, plus the reference columns
    needed to build the citation ('author', 'year', 'title', 'csl_data')."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.observation_id            AS "Experiment ID",
                e.specimen                  AS "Specimen",
                e.specimen_inspection_sequence AS "Inspection Sequence",
                e.contributor               AS "Contributor",
                e.test_type                 AS "Test Type",
                e.loading_protocol          AS "Loading Protocol",
                e.peak_test_amplitude       AS "Peak Test Amplitude",
                e.location                  AS "Location",
                e.governing_design_standard AS "Governing Design Standard",
                e.design_objective          AS "Design Objective",
                e.comp_detail               AS "Component Detail",
                e.material                  AS "Material",
                e.size_class                AS "Size Class",
                e.comp_description          AS "Component Description",
                e.ds_description            AS "Damage Description",
                e.ds_rank                   AS "DS Rank",
                e.ds_class                  AS "DS Class",
                e.edp_metric                AS "EDP Metric",
                e.edp_unit                  AS "EDP Unit",
                e.edp_value                 AS "EDP Value",
                e.alt_edp_metric            AS "Alt EDP Metric",
                e.alt_edp_unit              AS "Alt EDP Unit",
                e.alt_edp_value             AS "Alt EDP Value",
                e.prior_damage              AS "Prior Damage",
                e.prior_damage_repaired     AS "Prior Damage Repaired",
                e.notes                     AS "Notes",
                r.author                    AS "author",
                r.year                      AS "year",
                r.title                     AS "title",
                r.csl_data                  AS "csl_data",
                r.study_type                AS "Study Type"
            FROM ned_app_observationfragilitymodelbridge b
            JOIN ned_app_observation_flat e ON e.observation_id = b.observation_id
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE b.fragility_model_id = ?
            ORDER BY e.reference_id, e.specimen, e.ds_rank, e.observation_id
            """,
            conn,
            params=(fragility_model_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_fragility_model_available_experiments(
    fragility_model_id: str,
) -> pd.DataFrame:
    """Experiments on the same component(s) as a fragility model that are
    *not* linked to it through the experiment–fragility model bridge — the
    available-but-unused counterpart to ``get_fragility_model_experiments()``,
    for comparing a fragility's basis against experimentation that could have
    informed it but didn't. Same summary fields as that function."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.observation_id        AS "experiment_id",
                e.specimen_id           AS "specimen_id",
                e.specimen              AS "Specimen",
                r.author || ', ' || r.year AS "Source",
                COALESCE(
                    json_extract(r.csl_data, '$.DOI'),
                    json_extract(r.csl_data, '$.URL')
                )                       AS "doi",
                e.test_type             AS "Test Type",
                e.location              AS "Location",
                c.name                  AS "Component Type",
                e.comp_detail           AS "Component Detail",
                e.design_objective      AS "Design Objective",
                e.comp_description      AS "Component Description",
                e.ds_description        AS "Damage Description",
                e.edp_metric            AS "EDP Metric",
                e.edp_unit              AS "EDP Unit",
                e.edp_value             AS "EDP Value",
                e.ds_rank               AS "DS Rank",
                e.ds_class              AS "DS Class",
                e.notes                 AS "Notes",
                e.reference_id          AS "Reference ID",
                c.subelement            AS "NISTIR Subelement"
            FROM ned_app_observation_flat e
            JOIN ned_app_component c ON c.component_id = e.component_id
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE e.component_id IN (
                SELECT b.component_id
                FROM ned_app_componentfragilitymodelbridge b
                WHERE b.fragility_model_id = ?
            )
            AND e.observation_id NOT IN (
                SELECT efmb.observation_id
                FROM ned_app_observationfragilitymodelbridge efmb
                WHERE efmb.fragility_model_id = ?
            )
            ORDER BY e.reference_id, e.specimen, e.ds_rank, e.observation_id
            """,
            conn,
            params=(fragility_model_id, fragility_model_id),
        )
    finally:
        conn.close()


@st.cache_data
def get_fragility_model_available_experiments_export(
    fragility_model_id: str,
) -> pd.DataFrame:
    """All experiments on the same component(s) as a fragility model but not
    linked to it (see ``get_fragility_model_available_experiments()``), with
    the full set of fields shown on the Experiment view page, plus the
    reference columns needed to build the citation ('author', 'year',
    'title', 'csl_data')."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.observation_id            AS "Experiment ID",
                e.specimen                  AS "Specimen",
                e.specimen_inspection_sequence AS "Inspection Sequence",
                e.contributor               AS "Contributor",
                e.test_type                 AS "Test Type",
                e.loading_protocol          AS "Loading Protocol",
                e.peak_test_amplitude       AS "Peak Test Amplitude",
                e.location                  AS "Location",
                e.governing_design_standard AS "Governing Design Standard",
                e.design_objective          AS "Design Objective",
                e.comp_detail               AS "Component Detail",
                e.material                  AS "Material",
                e.size_class                AS "Size Class",
                e.comp_description          AS "Component Description",
                e.ds_description            AS "Damage Description",
                e.ds_rank                   AS "DS Rank",
                e.ds_class                  AS "DS Class",
                e.edp_metric                AS "EDP Metric",
                e.edp_unit                  AS "EDP Unit",
                e.edp_value                 AS "EDP Value",
                e.alt_edp_metric            AS "Alt EDP Metric",
                e.alt_edp_unit              AS "Alt EDP Unit",
                e.alt_edp_value             AS "Alt EDP Value",
                e.prior_damage              AS "Prior Damage",
                e.prior_damage_repaired     AS "Prior Damage Repaired",
                e.notes                     AS "Notes",
                r.author                    AS "author",
                r.year                      AS "year",
                r.title                     AS "title",
                r.csl_data                  AS "csl_data",
                r.study_type                AS "Study Type"
            FROM ned_app_observation_flat e
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE e.component_id IN (
                SELECT b.component_id
                FROM ned_app_componentfragilitymodelbridge b
                WHERE b.fragility_model_id = ?
            )
            AND e.observation_id NOT IN (
                SELECT efmb.observation_id
                FROM ned_app_observationfragilitymodelbridge efmb
                WHERE efmb.fragility_model_id = ?
            )
            ORDER BY e.reference_id, e.specimen, e.ds_rank, e.observation_id
            """,
            conn,
            params=(fragility_model_id, fragility_model_id),
        )
    finally:
        conn.close()


@st.cache_data
def get_experiment_fragility_models(experiment_id: str) -> pd.DataFrame:
    """Fragility models informed by an experiment, via the experiment–fragility
    model bridge — the reverse of ``get_fragility_model_experiments()``. Returns
    the same summary fields (and "# Specimens" semantics — every distinct
    specimen linked to the model, not just this one) as the component
    fragility-models table so the row rendering can be reused."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                fm.fragility_model_id   AS "Fragility Model ID",
                fm.comp_detail          AS "Component Detail",
                fm.material             AS "Material",
                fm.size_class           AS "Size Class",
                fm.comp_description     AS "Component Description",
                (
                    SELECT COUNT(DISTINCT fc.ds_rank)
                    FROM ned_app_fragilitycurve fc
                    WHERE fc.fragility_model_id = fm.fragility_model_id
                )                       AS "# Damage States",
                (
                    SELECT COUNT(DISTINCT e.specimen_id)
                    FROM ned_app_observationfragilitymodelbridge efmb
                    JOIN ned_app_observation_flat e
                      ON e.observation_id = efmb.observation_id
                    WHERE efmb.fragility_model_id = fm.fragility_model_id
                )                       AS "# Specimens"
            FROM ned_app_observationfragilitymodelbridge b
            JOIN ned_app_fragilitymodel fm ON fm.fragility_model_id = b.fragility_model_id
            WHERE b.observation_id = ?
            ORDER BY fm.fragility_model_id
            """,
            conn,
            params=(experiment_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_component_specimens(component_id: str) -> pd.DataFrame:
    """A component's specimens, one row each, for the specimens table."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                r.author || ', ' || r.year AS "Reference",
                e.specimen              AS "Specimen",
                e.location              AS "Location",
                e.comp_detail           AS "Component Detail",
                e.material              AS "Material",
                e.size_class            AS "Size Class",
                e.comp_description      AS "Component Description",
                COUNT(*)                AS "# Observations"
            FROM ned_app_observation_flat e
            JOIN ned_app_component c ON c.component_id = e.component_id
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE c.id = ?
            GROUP BY e.specimen_id
            ORDER BY e.reference_id, e.specimen, e.specimen_id
            """,
            conn,
            params=(component_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_component_specimens_export(component_id: str) -> pd.DataFrame:
    """A component's specimens with every field recorded for them, plus the
    reference columns needed to build the citation ('author', 'year',
    'title', 'csl_data')."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.specimen_id               AS "Specimen ID",
                e.specimen                  AS "Specimen",
                e.contributor               AS "Contributor",
                e.location                  AS "Location",
                e.governing_design_standard AS "Governing Design Standard",
                e.design_objective          AS "Design Objective",
                e.comp_detail               AS "Component Detail",
                e.material                  AS "Material",
                e.size_class                AS "Size Class",
                e.comp_description          AS "Component Description",
                sp.notes                    AS "Notes",
                COUNT(*)                    AS "# Observations",
                r.author                    AS "author",
                r.year                      AS "year",
                r.title                     AS "title",
                r.csl_data                  AS "csl_data",
                r.study_type                AS "Study Type"
            FROM ned_app_observation_flat e
            JOIN ned_app_specimen sp ON sp.specimen_id = e.specimen_id
            JOIN ned_app_component c ON c.component_id = e.component_id
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE c.id = ?
            GROUP BY e.specimen_id
            ORDER BY e.reference_id, e.specimen, e.specimen_id
            """,
            conn,
            params=(component_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_component_experiments(component_id: str) -> pd.DataFrame:
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.observation_id        AS "experiment_id",
                e.specimen_id           AS "specimen_id",
                e.specimen              AS "Specimen",
                r.author || ', ' || r.year AS "Source",
                COALESCE(
                    json_extract(r.csl_data, '$.DOI'),
                    json_extract(r.csl_data, '$.URL')
                )                       AS "doi",
                e.test_type             AS "Test Type",
                e.location              AS "Location",
                c.name                  AS "Component Type",
                e.comp_detail           AS "Component Detail",
                e.design_objective      AS "Design Objective",
                e.comp_description      AS "Component Description",
                e.ds_description        AS "Damage Description",
                e.edp_metric            AS "EDP Metric",
                e.edp_unit              AS "EDP Unit",
                e.edp_value             AS "EDP Value",
                e.ds_rank               AS "DS Rank",
                e.ds_class              AS "DS Class",
                e.notes                 AS "Notes",
                e.reference_id          AS "Reference ID",
                c.subelement            AS "NISTIR Subelement"
            FROM ned_app_observation_flat e
            JOIN ned_app_component c ON c.component_id = e.component_id
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE c.id = ?
            ORDER BY e.reference_id, e.specimen, e.ds_rank, e.observation_id
            """,
            conn,
            params=(component_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_component_experiments_export(component_id: str) -> pd.DataFrame:
    """All experiments for a component with the full set of fields shown on
    the Experiment view page, plus the reference columns needed to build the
    citation ('author', 'year', 'title', 'csl_data')."""
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.observation_id            AS "Experiment ID",
                e.specimen                  AS "Specimen",
                e.specimen_inspection_sequence AS "Inspection Sequence",
                e.contributor               AS "Contributor",
                e.test_type                 AS "Test Type",
                e.loading_protocol          AS "Loading Protocol",
                e.peak_test_amplitude       AS "Peak Test Amplitude",
                e.location                  AS "Location",
                e.governing_design_standard AS "Governing Design Standard",
                e.design_objective          AS "Design Objective",
                e.comp_detail               AS "Component Detail",
                e.material                  AS "Material",
                e.size_class                AS "Size Class",
                e.comp_description          AS "Component Description",
                e.ds_description            AS "Damage Description",
                e.ds_rank                   AS "DS Rank",
                e.ds_class                  AS "DS Class",
                e.edp_metric                AS "EDP Metric",
                e.edp_unit                  AS "EDP Unit",
                e.edp_value                 AS "EDP Value",
                e.alt_edp_metric            AS "Alt EDP Metric",
                e.alt_edp_unit              AS "Alt EDP Unit",
                e.alt_edp_value             AS "Alt EDP Value",
                e.prior_damage              AS "Prior Damage",
                e.prior_damage_repaired     AS "Prior Damage Repaired",
                e.notes                     AS "Notes",
                r.author                    AS "author",
                r.year                      AS "year",
                r.title                     AS "title",
                r.csl_data                  AS "csl_data",
                r.study_type                AS "Study Type"
            FROM ned_app_observation_flat e
            JOIN ned_app_component c ON c.component_id = e.component_id
            JOIN ned_app_reference r ON r.reference_id = e.reference_id
            WHERE c.id = ?
            ORDER BY e.reference_id, e.specimen, e.ds_rank, e.observation_id
            """,
            conn,
            params=(component_id,),
        )
    finally:
        conn.close()


@st.cache_data
def get_experiment_detail(experiment_id: str) -> pd.DataFrame:
    conn = _connect()
    try:
        return pd.read_sql(
            """
            SELECT
                e.observation_id            AS "Experiment ID",
                e.specimen                  AS "Specimen",
                e.specimen_inspection_sequence AS "Inspection Sequence",
                e.contributor               AS "Contributor",
                e.test_type                 AS "Test Type",
                e.loading_protocol          AS "Loading Protocol",
                e.peak_test_amplitude       AS "Peak Test Amplitude",
                e.location                  AS "Location",
                e.governing_design_standard AS "Governing Design Standard",
                e.design_objective          AS "Design Objective",
                e.comp_detail               AS "Component Detail",
                e.material                  AS "Material",
                e.size_class                AS "Size Class",
                e.comp_description          AS "Component Description",
                e.ds_description            AS "Damage Description",
                e.ds_rank                   AS "DS Rank",
                e.ds_class                  AS "DS Class",
                e.edp_metric                AS "EDP Metric",
                e.edp_unit                  AS "EDP Unit",
                e.edp_value                 AS "EDP Value",
                e.alt_edp_metric            AS "Alt EDP Metric",
                e.alt_edp_unit              AS "Alt EDP Unit",
                e.alt_edp_value             AS "Alt EDP Value",
                e.prior_damage              AS "Prior Damage",
                e.prior_damage_repaired     AS "Prior Damage Repaired",
                e.notes                     AS "Notes",
                e.reference_id              AS "reference_id"
            FROM ned_app_observation_flat e
            WHERE e.observation_id = ?
            """,
            conn,
            params=(experiment_id,),
        )
    finally:
        conn.close()
