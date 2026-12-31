import json

import pandas as pd
import streamlit as st

from utils import (
    FIELD_HELP,
    build_citation,
    clamp_cell,
    csv_safe,
    esc,
    fmt,
    header_span,
    id_cell,
)
from views.pagination import current_page, page_controls

_EXP_WIDTHS = [2.2, 1.5, 1.9, 1.4, 1, 1.6, 1.9]
_EXP_HEADERS = [
    'Reference | Specimen ID',
    'Component Detail',
    'Component Description',
    'EDP Metric',
    'EDP Value',
    'DS Class',
    'Notes',
]
_EXP_HEADER_HELP = {
    'Component Detail': FIELD_HELP['comp_detail'],
    'DS Class': FIELD_HELP['ds_class'],
}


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


def observation_summary(df: pd.DataFrame) -> str:
    """How many observations (rows) ``df`` has, and from how many specimens.

    Specimens are counted by id, since papers reuse names such as "S1"."""
    n_obs, n_spec = len(df), df['specimen_id'].nunique()
    return (
        f'{n_obs:,} observation{"" if n_obs == 1 else "s"} from '
        f'{n_spec:,} specimen{"" if n_spec == 1 else "s"}'
    )


def render_experiments_table(
    df_exp: pd.DataFrame,
    df_export: pd.DataFrame,
    file_name: str,
    pages: dict,
    component_id: str = '',
    key_prefix: str = '',
    page_id: str = '',
) -> None:
    """Render the experiments summary table (a count of the observations and
    specimens, a header row, one clickable row per observation, and a CSV
    download of ``df_export``).
    Shared by the component and fragility model views; ``key_prefix``
    keeps widget keys unique across pages, and ``page_id`` (the component or
    fragility model id) keeps filter/pagination state from leaking when the
    user navigates from one component/model page to another. Those widgets keep
    their values while another table or page is shown. The CSV download always
    contains every experiment, regardless of the EDP/DS Class filters below.
    ``component_id``, when known from the calling page, is carried along in
    the row link's query params so the destination doesn't have to fall
    back to the database backfill for it."""
    c_edp, c_ds = st.columns(2)
    edp_options = ['All EDPs'] + sorted(df_exp['EDP Metric'].dropna().unique())
    edp_choice = c_edp.selectbox(
        'Filter by EDP Metric',
        edp_options,
        key=f'{key_prefix}{page_id}_edp_filter',
        persist_state='session',
    )
    ds_options = ['All DS Classes'] + sorted(df_exp['DS Class'].dropna().unique())
    ds_choice = c_ds.selectbox(
        'Filter by DS Class',
        ds_options,
        key=f'{key_prefix}{page_id}_ds_filter',
        help=FIELD_HELP['ds_class'],
        persist_state='session',
    )
    if edp_choice != 'All EDPs':
        df_exp = df_exp[df_exp['EDP Metric'] == edp_choice]
    if ds_choice != 'All DS Classes':
        df_exp = df_exp[df_exp['DS Class'] == ds_choice]

    n = len(df_exp)
    if n == 0:
        st.info('No experiments match the selected filters.')
    else:
        st.markdown(f'**{observation_summary(df_exp)}**')

    page_key = f'{key_prefix}{page_id}_exp_page'
    df_exp = current_page(df_exp, page_key)

    h = st.columns(_EXP_WIDTHS)
    for col, label in zip(h, _EXP_HEADERS):
        col.markdown(
            header_span(label, _EXP_HEADER_HELP.get(label)),
            unsafe_allow_html=True,
        )
    st.markdown(
        "<hr style='margin:0.25rem 0 0.1rem;border:none;border-top:2px solid #e0e0e0;'>",
        unsafe_allow_html=True,
    )

    for i, (_, erow) in enumerate(df_exp.iterrows()):
        with st.container(key=f'row-exp-{key_prefix}{i}'):
            c = st.columns(_EXP_WIDTHS)
            query_params = {'experiment': erow['experiment_id']}
            if component_id:
                query_params['component'] = component_id
            # The row's navigation link rides along in the first data
            # column — styles.py takes it out of flow, so it costs the cell
            # neither width nor spacing.
            with c[0]:
                st.page_link(
                    pages['experiment'], label='View', query_params=query_params
                )
            for ci, val in zip(
                c,
                [
                    # A specimen's id is its reference's id and its own label.
                    id_cell(erow['specimen_id']),
                    esc(erow['Component Detail']),
                    clamp_cell(erow['Component Description']),
                    esc(erow['EDP Metric']),
                    esc(erow['EDP Value']),
                    esc(erow['DS Class']),
                    clamp_cell(erow['Notes']),
                ],
            ):
                ci.markdown(
                    f"<span style='font-size:0.88rem;'>{val}</span>",
                    unsafe_allow_html=True,
                )

    page_controls(n, page_key, 'observations')

    st.download_button(
        'Download Experiments as CSV',
        csv_safe(df_export).to_csv(index=False).encode('utf-8-sig'),
        file_name=file_name,
        mime='text/csv',
        key=f'{key_prefix}exp_csv',
    )
