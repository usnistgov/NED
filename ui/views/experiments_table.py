import json

import pandas as pd

from utils import FIELD_HELP, build_citation, fmt
from views.record_table import Field, RecordType, render_record_table

_OBSERVATIONS = RecordType(
    'observation',
    'observations',
    (
        # A specimen's id is its reference's id and its own label.
        Field('Specimen ID', 2.2, header='Reference | Specimen ID'),
        Field('Reference', 2.2, filter_by='Reference ID'),
        Field('Location', 1.6),
        Field('Test Type', 1.4),
        Field('Loading Protocol', 1.9, FIELD_HELP['loading_protocol']),
        Field('Peak Test Amplitude', 1.5),
        Field(
            'Inspection Sequence', 1.45, FIELD_HELP['specimen_inspection_sequence']
        ),
        Field('Component Detail', 1.5, FIELD_HELP['comp_detail'], default=True),
        Field('Material', 1.5, FIELD_HELP['material']),
        Field('Size Class', 1.35, FIELD_HELP['size_class']),
        Field('Component Description', 1.9, default=True),
        Field(
            'Governing Design Standard', 1.6, FIELD_HELP['governing_design_standard']
        ),
        Field('Design Objective', 1.9, FIELD_HELP['design_objective']),
        Field('Prior Damage', 1.9, FIELD_HELP['prior_damage']),
        Field('Prior Damage Repaired', 1.4, FIELD_HELP['prior_damage_repaired']),
        Field('EDP Metric', 1.5, default=True),
        Field('EDP Value', 1.1, default=True, number=True),
        Field('EDP Unit', 1),
        Field('Alt EDP Metric', 1.5),
        Field('Alt EDP Value', 1.1, number=True),
        Field('Alt EDP Unit', 1),
        Field('DS Rank', 0.9, FIELD_HELP['ds_rank']),
        Field('DS Class', 1.85, FIELD_HELP['ds_class'], default=True),
        Field('Damage Description', 1.9),
        Field('Notes', 1.9, default=True),
        Field('Contributor', 1.7),
        Field('Study Type', 1.4),
    ),
    first_filter='DS Class',
)


def plain_citation(row: pd.Series) -> str:
    """Plain-text citation from a row carrying 'csl_data', 'author', 'year',
    and 'title' columns, matching the citation shown on the detail pages."""
    try:
        csl = json.loads(row['csl_data']) if row['csl_data'] else {}
    except (ValueError, TypeError):
        csl = {}
    cite = build_citation(csl, markdown=False)
    if not cite and not (pd.isna(row['author']) and pd.isna(row['title'])):
        cite = f'{fmt(row["author"])} ({fmt(row["year"])}). {fmt(row["title"])}.'
    return cite


def with_reference(df: pd.DataFrame) -> pd.DataFrame:
    """Replace the raw reference columns with a 'Reference' citation column
    placed just before 'Study Type'."""
    df.insert(
        df.columns.get_loc('Study Type'),
        'Reference',
        df.apply(plain_citation, axis=1),
    )
    return df.drop(columns=['author', 'year', 'title', 'csl_data'])


def specimen_count(df: pd.DataFrame) -> str:
    """How many specimens the observations in ``df`` are of. They are counted by
    id, since papers reuse names such as "S1"."""
    n = df['Specimen ID'].nunique()
    return f' from {n:,} specimen{"" if n == 1 else "s"}'


def render_experiments_table(
    df: pd.DataFrame,
    pages: dict,
    table_id: str,
    file_name: str,
    component_id: str = '',
    paired: bool = False,
) -> None:
    """Render one row per observation, which opens the observation's page.
    ``component_id``, when known, goes along in the link, so that page needn't
    look it up. See ``render_record_table`` for the rest."""

    def link(observation: pd.Series) -> tuple:
        query_params = {'experiment': observation['Experiment ID']}
        if component_id:
            query_params['component'] = component_id
        return pages['experiment'], query_params

    render_record_table(
        _OBSERVATIONS,
        df,
        table_id,
        link=link,
        summarize=specimen_count,
        export=lambda listed: listed.drop(columns=['Specimen ID', 'Reference ID']),
        file_name=file_name,
        paired=paired,
    )
