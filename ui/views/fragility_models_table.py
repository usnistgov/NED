from collections.abc import Callable

import pandas as pd

from utils import FIELD_HELP
from views.record_table import Field, RecordType, render_record_table

_FRAGILITY_MODELS = RecordType(
    'fragility model',
    'fragility models',
    (
        Field('Fragility Model ID', 2.3),
        Field('Reference', 2.2, filter_by='Reference ID'),
        Field('P-58 Fragility', 1.5),
        Field('Component Detail', 1.7, FIELD_HELP['comp_detail'], default=True),
        Field('Material', 1.4, FIELD_HELP['material'], default=True),
        Field('Size Class', 1.35, FIELD_HELP['size_class'], default=True),
        Field('Component Description', 2.8, default=True),
        Field('EDP Metric', 1.5),
        Field('EDP Unit', 1),
        Field('Source', 1.4),
        Field('Contributor', 1.7),
        Field('Study Type', 1.4),
        Field(
            '# Damage States',
            1.2,
            FIELD_HELP['model_damage_states'],
            default=True,
        ),
        Field(
            '# Specimens',
            1.4,
            FIELD_HELP['model_specimens'],
            default=True,
            number=True,
        ),
    ),
    first_filter='Component Detail',
)


def render_fragility_models_table(
    df: pd.DataFrame,
    pages: dict,
    table_id: str,
    component_id: str = '',
    export: Callable[[pd.DataFrame], pd.DataFrame] | None = None,
    file_name: str = '',
) -> None:
    """Render one row per fragility model, which opens the model's page.
    ``component_id``, when known, goes along in the link, so that page needn't
    look it up. See ``render_record_table`` for the rest."""

    def link(model: pd.Series) -> tuple:
        query_params = {'fragility_model': model['Fragility Model ID']}
        if component_id:
            query_params['component'] = component_id
        return pages['fragility_model'], query_params

    render_record_table(
        _FRAGILITY_MODELS,
        df,
        table_id,
        link=link,
        export=export,
        file_name=file_name,
    )
