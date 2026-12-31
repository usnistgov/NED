import streamlit as st

from db import (
    get_component_experiments,
    get_component_experiments_export,
    get_component_fragility_models,
    get_component_fragility_models_export,
    get_component_specimens,
    get_component_specimens_export,
)
from utils import csv_safe
from views.experiments_table import render_experiments_table, with_reference
from views.fragility_models_table import render_fragility_models_table
from views.specimens_table import render_specimens_table


def render_component_specimens(component_id: str, pages: dict) -> None:
    """One component's tested specimens, with a CSV download.

    The download has every field recorded for a specimen, including the
    reference citation and study type."""
    render_specimens_table(
        get_component_specimens(component_id),
        with_reference(get_component_specimens_export(component_id)),
        file_name=f'{component_id}_specimens.csv',
        page_id=component_id,
    )


def render_component_fragility_models(component_id: str, pages: dict) -> None:
    """One component's fragility models, with a CSV download.

    The download has the fields shown on the Fragility Model view page,
    including the reference citation, and one row per fragility curve
    (damage state)."""
    render_fragility_models_table(
        get_component_fragility_models(component_id),
        pages,
        component_id=component_id,
    )

    df_export = with_reference(get_component_fragility_models_export(component_id))
    st.download_button(
        'Download Fragilities as CSV',
        csv_safe(df_export).to_csv(index=False).encode('utf-8-sig'),
        file_name=f'{component_id}_fragility_models.csv',
        mime='text/csv',
        key='fm_csv',
    )


def render_component_experiments(component_id: str, pages: dict) -> None:
    """One component's experimental observations, with a CSV download.

    The download has the fields shown on the Experiment view page, including
    the reference citation and study type."""
    render_experiments_table(
        get_component_experiments(component_id),
        with_reference(get_component_experiments_export(component_id)),
        file_name=f'{component_id}_experiments.csv',
        pages=pages,
        component_id=component_id,
        page_id=component_id,
    )
