import json
import math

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
)

# Rows shown per page. Rendering every experiment at once makes the heavily
# referenced models (200+ experiments) slow to build on each rerun and slow
# to paint in the browser, so long tables are paginated.
_PAGE_SIZE = 50

_EXP_WIDTHS = [1.5, 1.5, 1.2, 1.5, 2, 1.5, 1, 1.2]
_EXP_HEADERS = [
    'Reference',
    'Specimen',
    'Location',
    'Component Detail',
    'Component Description',
    'EDP Metric',
    'EDP Value',
    'DS Class',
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
    Shared by the component detail and fragility model views; ``key_prefix``
    keeps widget keys unique across pages, and ``page_id`` (the component or
    fragility model id) keeps filter/pagination state from leaking when the
    user navigates from one component/model page to another. Tables longer
    than ``_PAGE_SIZE`` are paginated; the CSV download always contains every
    experiment, regardless of the EDP/DS Class filters below.
    ``component_id``, when known from the calling page, is carried along in
    the row link's query params so the destination doesn't have to fall
    back to the database backfill for it."""
    c_edp, c_ds = st.columns(2)
    edp_options = ['All EDPs'] + sorted(df_exp['EDP Metric'].dropna().unique())
    edp_choice = c_edp.selectbox(
        'Filter by EDP Metric', edp_options, key=f'{key_prefix}{page_id}_edp_filter'
    )
    ds_options = ['All DS Classes'] + sorted(df_exp['DS Class'].dropna().unique())
    ds_choice = c_ds.selectbox(
        'Filter by DS Class',
        ds_options,
        key=f'{key_prefix}{page_id}_ds_filter',
        help=FIELD_HELP['ds_class'],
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

    paginated = n > _PAGE_SIZE
    if paginated:
        n_pages = math.ceil(n / _PAGE_SIZE)
        page_key = f'{key_prefix}exp_page'
        # Clamp state left over from a longer table viewed earlier so the
        # widget doesn't raise when its max shrinks.
        if st.session_state.get(page_key, 1) > n_pages:
            st.session_state[page_key] = n_pages
        # Read the current page from session state (rather than creating the
        # widget here) so the table can be sliced before the page controls
        # are drawn below it.
        page = st.session_state.get(page_key, 1)
        start = (page - 1) * _PAGE_SIZE
        stop = min(start + _PAGE_SIZE, n)
        df_exp = df_exp.iloc[start:stop]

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
                    esc(erow['Source']),
                    esc(erow['Specimen']),
                    esc(erow['Location']),
                    esc(erow['Component Detail']),
                    clamp_cell(erow['Component Description']),
                    esc(erow['EDP Metric']),
                    esc(erow['EDP Value']),
                    esc(erow['DS Class']),
                ],
            ):
                ci.markdown(
                    f"<span style='font-size:0.88rem;'>{val}</span>",
                    unsafe_allow_html=True,
                )

    if paginated:
        c_info, c_page = st.columns([5, 1], vertical_alignment='bottom')
        page = c_page.number_input(
            'Page', min_value=1, max_value=n_pages, key=page_key
        )
        c_info.caption(
            f'Showing observations {start + 1}–{stop} of {n} '
            f'(page {page} of {n_pages}). The CSV download includes all '
            'observations.'
        )

    st.download_button(
        'Download Experiments as CSV',
        csv_safe(df_export).to_csv(index=False).encode('utf-8-sig'),
        file_name=file_name,
        mime='text/csv',
        key=f'{key_prefix}exp_csv',
    )
