import pandas as pd

from db import (
    get_component_experiments,
    get_component_fragility_models,
    get_component_fragility_models_export,
    get_component_specimens,
)
from views.experiments_table import render_experiments_table, with_reference
from views.fragility_models_table import render_fragility_models_table
from views.specimens_table import render_specimens_table


def render_component_specimens(component_id: str, pages: dict) -> None:
    """One component's tested specimens, with a CSV download."""
    render_specimens_table(
        with_reference(get_component_specimens(component_id)),
        table_id=component_id,
        file_name=f'{component_id}_specimens.csv',
    )


def render_component_fragility_models(component_id: str, pages: dict) -> None:
    """One component's fragility models, with a CSV download.

    The download has the fields shown on the Fragility Model view page,
    including the reference citation, and one row per fragility curve
    (damage state)."""

    def curves(listed: pd.DataFrame) -> pd.DataFrame:
        df = with_reference(get_component_fragility_models_export(component_id))
        ids = listed['Fragility Model ID']
        position = dict(zip(ids, range(len(ids))))
        df = df[df['Fragility Model ID'].isin(ids)]
        return df.sort_values(
            'Fragility Model ID', key=lambda s: s.map(position), kind='stable'
        )

    render_fragility_models_table(
        with_reference(get_component_fragility_models(component_id)),
        pages,
        table_id=component_id,
        component_id=component_id,
        export=curves,
        file_name=f'{component_id}_fragility_models.csv',
    )


def render_component_experiments(component_id: str, pages: dict) -> None:
    """One component's experimental observations, with a CSV download.

    The download has the fields shown on the Experiment view page, including
    the reference citation and study type."""
    render_experiments_table(
        with_reference(get_component_experiments(component_id)),
        pages,
        table_id=component_id,
        file_name=f'{component_id}_experiments.csv',
        component_id=component_id,
    )
