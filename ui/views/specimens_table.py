import pandas as pd

from utils import FIELD_HELP
from views.record_table import Field, RecordType, render_record_table

_SPECIMENS = RecordType(
    'specimen',
    'specimens',
    (
        Field('Specimen ID', 2.2, header='Reference | Specimen ID'),
        Field('Reference', 2.2, filter_by='Reference ID'),
        Field('Location', 1.6),
        Field('Component Detail', 1.6, FIELD_HELP['comp_detail'], default=True),
        Field('Material', 1.5, FIELD_HELP['material'], default=True),
        Field('Size Class', 1.35, FIELD_HELP['size_class'], default=True),
        Field('Component Description', 2.2, default=True),
        Field(
            'Governing Design Standard', 1.6, FIELD_HELP['governing_design_standard']
        ),
        Field('Design Objective', 1.9, FIELD_HELP['design_objective']),
        Field('Notes', 1.9),
        Field('Contributor', 1.7),
        Field('Study Type', 1.4),
        Field(
            '# Observations',
            1.6,
            FIELD_HELP['specimen_observations'],
            default=True,
            number=True,
        ),
    ),
    first_filter='Component Detail',
)


def render_specimens_table(df: pd.DataFrame, table_id: str, file_name: str) -> None:
    """Render one row per specimen. Rows are not links: a specimen has no page
    of its own."""
    render_record_table(
        _SPECIMENS,
        df,
        table_id,
        export=lambda listed: listed.drop(columns='Reference ID'),
        file_name=file_name,
    )
