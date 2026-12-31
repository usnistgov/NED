import json

import streamlit as st

from db import (
    get_component_for_experiment,
    get_experiment_detail,
    get_experiment_fragility_models,
    get_reference,
)
from utils import FIELD_HELP, attr, build_citation, fmt
from views.components import link_back_params
from views.experiments_table import with_reference
from views.fragility_models_table import render_fragility_models_table


def render(pages: dict) -> None:
    experiment_id = st.query_params.get('experiment', '') or st.session_state.get(
        'selected_experiment_id', ''
    )
    st.session_state['selected_experiment_id'] = experiment_id

    # Deep-link backfill, same as the fragility model view: a URL with only
    # `?experiment=` (no `component`) needs the owning component looked up
    # before the link back is drawn. Only write st.query_params when
    # it's actually missing — see the matching comment in fragility_model.py
    # for why re-asserting an unchanged value on every rerun is harmful.
    component_id = st.query_params.get('component', '') or st.session_state.get(
        'selected_component_id', ''
    )
    if not component_id and experiment_id:
        component_id = get_component_for_experiment(experiment_id) or ''
        if component_id:
            st.query_params['component'] = component_id
    if component_id:
        st.session_state['selected_component_id'] = component_id

    st.page_link(
        pages['components'],
        label='← Back to Component',
        query_params=link_back_params(component_id, show='observations'),
    )

    df_exp_detail = get_experiment_detail(experiment_id)

    if df_exp_detail.empty:
        st.warning(f"Experiment '{experiment_id}' not found.")
        return

    row = df_exp_detail.iloc[0]

    st.markdown(
        '<div class="ned-header"><h1>Experiment View</h1></div>',
        unsafe_allow_html=True,
    )
    st.markdown(f'**{fmt(row["Experiment ID"])}**')
    st.markdown('---')

    attr('Specimen', fmt(row['Specimen']))
    attr(
        'Inspection Sequence',
        fmt(row['Inspection Sequence']),
        help_text=FIELD_HELP['specimen_inspection_sequence'],
    )
    attr('Contributor', fmt(row['Contributor']))
    attr('Test Type', fmt(row['Test Type']))
    attr(
        'Loading Protocol',
        fmt(row['Loading Protocol']),
        help_text=FIELD_HELP['loading_protocol'],
    )
    attr('Peak Test Amplitude', fmt(row['Peak Test Amplitude']))
    attr('Location', fmt(row['Location']))
    attr(
        'Governing Design Standard',
        fmt(row['Governing Design Standard']),
        help_text=FIELD_HELP['governing_design_standard'],
    )
    attr(
        'Design Objective',
        fmt(row['Design Objective']),
        help_text=FIELD_HELP['design_objective'],
    )
    attr(
        'Component Detail',
        fmt(row['Component Detail']),
        help_text=FIELD_HELP['comp_detail'],
    )
    attr('Material', fmt(row['Material']), help_text=FIELD_HELP['material'])
    attr('Size Class', fmt(row['Size Class']), help_text=FIELD_HELP['size_class'])
    attr('Component Description', fmt(row['Component Description']))
    attr('Damage Description', fmt(row['Damage Description']))
    attr('DS Rank', fmt(row['DS Rank']), help_text=FIELD_HELP['ds_rank'])
    attr('DS Class', fmt(row['DS Class']), help_text=FIELD_HELP['ds_class'])
    attr('EDP Metric', fmt(row['EDP Metric']))
    attr('EDP Unit', fmt(row['EDP Unit']))
    attr('EDP Value', fmt(row['EDP Value']))
    attr('Alt EDP Metric', fmt(row['Alt EDP Metric']))
    attr('Alt EDP Unit', fmt(row['Alt EDP Unit']))
    attr('Alt EDP Value', fmt(row['Alt EDP Value']))
    attr(
        'Prior Damage',
        fmt(row['Prior Damage']),
        help_text=FIELD_HELP['prior_damage'],
    )
    attr(
        'Prior Damage Repaired',
        fmt(row['Prior Damage Repaired']),
        help_text=FIELD_HELP['prior_damage_repaired'],
    )
    attr('Notes', fmt(row['Notes']))

    st.markdown('<br>', unsafe_allow_html=True)

    reference_id = row['reference_id']
    df_ref = get_reference(fmt(reference_id)) if reference_id else None
    if df_ref is not None and not df_ref.empty:
        ref = df_ref.iloc[0]

        try:
            csl = json.loads(ref['csl_data']) if ref['csl_data'] else {}
        except (ValueError, TypeError):
            csl = {}

        citation = build_citation(csl)
        if not citation:
            citation = (
                f'{fmt(ref["author"])} ({fmt(ref["year"])}). {fmt(ref["title"])}.'
            )
        attr('Reference', citation)
        attr('Study Type', fmt(ref['study_type']))

    # ── Fragility models informed by this experiment ──
    # The reverse of the fragility model's "Source Data" section: a fragility
    # model cites the experiments beneath it, and here we surface which models
    # (if any) an experiment informed.
    st.markdown('---')
    st.markdown('## Fragility models informed by this experiment')
    df_fm = get_experiment_fragility_models(experiment_id)

    if df_fm.empty:
        st.info('No fragility models currently cite this experiment.')
    else:
        render_fragility_models_table(
            with_reference(df_fm),
            pages,
            table_id=f'exp_{experiment_id}',
            component_id=component_id,
        )
