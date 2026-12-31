import json
import math
import textwrap

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from db import (
    get_component_for_fragility_model,
    get_components,
    get_fragility_curves,
    get_fragility_model_available_experiments,
    get_fragility_model_available_experiments_export,
    get_fragility_model_detail,
    get_fragility_model_experiments,
    get_fragility_model_experiments_export,
    get_fragility_models,
    get_reference,
)
from utils import FIELD_HELP, attr, build_citation, csv_safe, fmt
from views.components import link_back_params
from views.experiments_table import render_experiments_table, with_reference


def lognormal_curves(
    df_curves: pd.DataFrame, n_points: int = 200
) -> pd.DataFrame | None:
    """Build long-format plot data from median/beta pairs. Returns None if no
    damage state has a usable (positive) median and beta."""
    valid = df_curves.dropna(subset=['Median', 'Beta']).copy()
    valid = valid[(valid['Median'] > 0) & (valid['Beta'] > 0)]
    if valid.empty:
        return None

    lo = float((valid['Median'] * np.exp(-3.5 * valid['Beta'])).min())
    hi = float((valid['Median'] * np.exp(2.5 * valid['Beta'])).max())
    edps = np.linspace(lo, hi, n_points)
    erf_v = np.vectorize(math.erf)

    frames = []
    for _, r in valid.iterrows():
        median, beta = float(r['Median']), float(r['Beta'])
        z = np.log(edps / median) / beta
        probs = 0.5 * (1.0 + erf_v(z / math.sqrt(2)))
        ds_rank = int(r['DS Rank']) if pd.notna(r['DS Rank']) else 0
        desc = str(r.get('DS Description') or '').strip()
        if desc:
            head = f'DS {ds_rank}: '
            wrapped = textwrap.wrap(
                head + desc,
                width=38,
                subsequent_indent=' ' * len(head),
                break_long_words=False,
            )
            label = '<br>'.join(wrapped) if wrapped else head + desc
        else:
            label = f'DS {ds_rank}'
        frames.append(
            pd.DataFrame({
                'EDP': edps,
                'Probability': probs,
                'Damage State': label,
                '_rank': ds_rank,
            })
        )
    return pd.concat(frames, ignore_index=True)


def median_display(edp_unit: str) -> tuple[float, str]:
    """Return the ``(scale, printf format)`` a damage-state median should be
    displayed with, given its model's EDP unit. Medians carry the model's EDP
    unit, so the curve tables show that unit next to the value; ratios read
    more naturally as a percentage, which means scaling by 100 on top of
    relabelling. ``edp_unit`` is the ``fmt()``-formatted unit, so '—' means
    the model has no unit to show."""
    if edp_unit.strip().lower() == 'ratio':
        return 100.0, '%.2f%%'
    if edp_unit == '—':
        return 1.0, '%.4f'
    return 1.0, f'%.2f {edp_unit}'


def _navigate_to_compare(fragility_model_id: str, pages: dict) -> None:
    """Populate the Compare Fragilities filters from this model — all four
    filters on the left panel, and the taxonomy filters (major group, group)
    on the right — and navigate there, so the user lands already comparing
    this model instead of starting from a blank drill-down."""
    df_fm = get_fragility_models()
    match = df_fm[df_fm['fragility_model_id'] == fragility_model_id]
    comp_id = match.iloc[0]['comp_id'] if not match.empty else None

    major_group = group = None
    if comp_id is not None:
        df_components = get_components()
        comp_match = df_components[df_components['ID'] == comp_id]
        if not comp_match.empty:
            major_group = comp_match.iloc[0]['major_group']
            group = comp_match.iloc[0]['Group']

    if major_group:
        st.session_state['cmp_major_left'] = major_group
        st.session_state['cmp_major_right'] = major_group
    if group:
        st.session_state['cmp_group_left'] = group
        st.session_state['cmp_group_right'] = group
    if comp_id is not None:
        st.session_state['cmp_comp_left'] = comp_id
    st.session_state['cmp_frag_left'] = fragility_model_id
    # Leave the right-hand component/fragility filters blank for the user to
    # pick, clearing out any stale selection from a previous comparison.
    st.session_state.pop('cmp_comp_right', None)
    st.session_state.pop('cmp_frag_right', None)

    st.session_state['compare_return_to_fragility'] = fragility_model_id
    st.switch_page(pages['compare'])


def get_model_attributes(
    fragility_model_id: str,
) -> list[tuple[str, str, str | None]] | None:
    """Fetch a fragility model's identity/taxonomy attributes and reference
    citation as an ordered list of ``(label, value, help_text)`` tuples, or
    ``None`` if the model id doesn't resolve. Shared by the single-model
    detail view (rendered as label/value rows) and the compare view (rendered
    as a tabular attribute-by-attribute comparison)."""
    df_fm_detail = get_fragility_model_detail(fragility_model_id)
    if df_fm_detail.empty:
        return None

    row = df_fm_detail.iloc[0]

    items: list[tuple[str, str, str | None]] = [
        ('Fragility Model ID', fmt(row['fragility_model_id']), None),
        ('P-58 Fragility', fmt(row['p58_fragility']), None),
        ('Component Detail', fmt(row['comp_detail']), FIELD_HELP['comp_detail']),
        ('Material', fmt(row['material']), FIELD_HELP['material']),
        ('Size Class', fmt(row['size_class']), FIELD_HELP['size_class']),
        ('Component Description', fmt(row['comp_description']), None),
        ('EDP Metric', fmt(row['edp_metric']), None),
        ('EDP Unit', fmt(row['edp_unit']), None),
        ('Contributor', fmt(row['contributor']), None),
        ('Source', fmt(row['source']), None),
    ]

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
        items.extend([
            ('Reference', citation, None),
            ('Study Type', fmt(ref['study_type']), None),
        ])

    return items


def render_model_attributes(
    fragility_model_id: str,
    key_prefix: str = '',
    show_compare_button: bool = False,
    pages: dict | None = None,
) -> pd.Series | None:
    """Render a fragility model's identity, attributes, and reference citation
    (everything above the damage-state chart/table). ``key_prefix`` makes the
    widget keys unique so this can be rendered more than once on a page (e.g.
    the side-by-side compare view). Set ``show_compare_button`` to ``True`` to
    show a button that jumps to the Compare Fragilities view with this model
    preselected — ``pages`` is required in that case. Returns the model's
    detail row (e.g. for its EDP metric/unit), or ``None`` if the model id
    doesn't resolve."""
    df_fm_detail = get_fragility_model_detail(fragility_model_id)

    if df_fm_detail.empty:
        st.warning(f"Fragility model '{fragility_model_id}' not found.")
        return None

    row = df_fm_detail.iloc[0]

    st.markdown(f'**{fmt(row["fragility_model_id"])}**')
    if show_compare_button:
        if st.button(
            '⚖️ Compare with another fragility model',
            key=f'{key_prefix}compare_fragilities',
        ):
            _navigate_to_compare(fragility_model_id, pages)
    st.markdown('---')

    for label, value, help_text in get_model_attributes(fragility_model_id):
        attr(label, value, help_text=help_text)

    return row


def render_damage_states(
    fragility_model_id: str,
    edp_metric: str,
    edp_unit: str,
    key_prefix: str = '',
    show_download: bool = True,
) -> None:
    """Render the damage-state chart and curve table for a single fragility
    model. Set ``show_download`` to ``False`` to omit the curve CSV download
    button."""
    df_curves = get_fragility_curves(fragility_model_id)

    if df_curves.empty:
        st.info('No fragility curves are associated with this model.')
        return

    plot_df = lognormal_curves(df_curves)
    if plot_df is not None:
        x_title = f'{edp_metric} [{edp_unit}]' if edp_unit != '—' else edp_metric

        fig = go.Figure()
        # Sort by EDP as well: rows within a damage state share the same
        # _rank, and an unstable sort on ties scrambles the point order,
        # making the CDF trace double back on itself.
        for ds_label, group in plot_df.sort_values(['_rank', 'EDP']).groupby(
            'Damage State', sort=False
        ):
            fig.add_trace(
                go.Scatter(
                    x=group['EDP'],
                    y=group['Probability'],
                    mode='lines',
                    name=ds_label,
                    hovertemplate=(
                        f'{x_title}: %{{x:.3f}}<br>'
                        'Probability: %{y:.2f}<extra></extra>'
                    ),
                )
            )

        fig.update_layout(
            height=360,
            autosize=True,
            margin={'l': 10, 'r': 10, 't': 10, 'b': 10},
            xaxis={
                'title': x_title,
                'showgrid': False,
            },
            yaxis={
                'title': 'Probability of Exceedance',
                'range': [0, 1],
                'showgrid': True,
                'gridcolor': '#e0e0e0',
            },
            hovermode='closest',
            hoverdistance=12,
            legend={
                'orientation': 'v',
                'x': 1.02,
                'y': 1,
                'xanchor': 'left',
                'yanchor': 'top',
                'font': {'size': 11},
            },
        )
        st.plotly_chart(fig, width='stretch', key=f'{key_prefix}curves_chart')
    else:
        st.info('No fragility curves with usable median/beta values for this model.')

    df_table = df_curves.copy()
    median_scale, median_format = median_display(edp_unit)
    # median_scale is always one of a small set of literal constants (1.0 or
    # 100.0) returned by median_display, never an arithmetic result, so exact
    # comparison is safe here.
    if median_scale != 1.0:  # noqa: RUF069
        df_table['Median'] = df_table['Median'] * median_scale

    st.dataframe(
        df_table,
        width='stretch',
        hide_index=True,
        column_config={
            'DS Rank': st.column_config.NumberColumn('DS Rank', format='%d'),
            'DS Description': st.column_config.TextColumn('DS Description'),
            'Basis': st.column_config.TextColumn('Basis'),
            '# Observations': st.column_config.NumberColumn(
                '# Observations', format='%d', alignment='center'
            ),
            'Median': st.column_config.NumberColumn('Median', format=median_format),
            'Beta': st.column_config.NumberColumn('Beta', format='%.3f'),
            'Probability': st.column_config.NumberColumn(
                'Probability', format='%.2f', help=FIELD_HELP['probability']
            ),
        },
    )
    st.caption(f'**Probability:** {FIELD_HELP["probability"]}')
    if show_download:
        st.download_button(
            'Download CSV',
            csv_safe(df_curves).to_csv(index=False).encode('utf-8-sig'),
            file_name=f'{fragility_model_id}_curves.csv',
            mime='text/csv',
            key=f'{key_prefix}curves_csv',
        )


def render_model_body(
    fragility_model_id: str,
    key_prefix: str = '',
    show_download: bool = True,
    show_compare_button: bool = False,
    pages: dict | None = None,
) -> None:
    """Render the full fragility-model detail (attributes, reference, damage-state
    chart, and curve table) for the given model. ``key_prefix`` makes the widget
    keys unique so this can be rendered more than once on a page (e.g. the
    side-by-side compare view). Set ``show_download`` to ``False`` to omit the
    curve CSV download button. Set ``show_compare_button`` to ``True`` to show
    a button that jumps to the Compare Fragilities view with this model
    preselected — ``pages`` is required in that case."""
    row = render_model_attributes(
        fragility_model_id, key_prefix, show_compare_button, pages
    )
    if row is None:
        return

    st.markdown('---')
    st.markdown('## Damage States')
    render_damage_states(
        fragility_model_id,
        edp_metric=fmt(row['edp_metric']),
        edp_unit=fmt(row['edp_unit']),
        key_prefix=key_prefix,
        show_download=show_download,
    )


def render(pages: dict) -> None:
    fragility_model_id = st.query_params.get(
        'fragility_model', ''
    ) or st.session_state.get('selected_fragility_model_id', '')
    st.session_state['selected_fragility_model_id'] = fragility_model_id

    # Deep-link backfill: a URL with only `?fragility_model=` (no `component`)
    # would otherwise leave the link back with no component to open. Look up
    # the owning component (a model can be linked to more than one; the first
    # is good enough for a back-link) and write it into both session state
    # and the query param before the link below is drawn. Only touch
    # st.query_params when it's actually missing — writing it back on every
    # rerun even when unchanged causes Streamlit to re-sync the URL to the
    # frontend on every rerun, which was observed (via a Playwright repro) to
    # corrupt the browser's forward-navigation history entry.
    component_id = st.query_params.get('component', '') or st.session_state.get(
        'selected_component_id', ''
    )
    if not component_id and fragility_model_id:
        component_id = get_component_for_fragility_model(fragility_model_id) or ''
        if component_id:
            st.query_params['component'] = component_id
    if component_id:
        st.session_state['selected_component_id'] = component_id

    st.page_link(
        pages['components'],
        label='← Back to Component',
        query_params=link_back_params(component_id, show='fragility-models'),
    )

    st.markdown(
        '<div class="ned-header"><h1>Fragility Model View</h1></div>',
        unsafe_allow_html=True,
    )
    render_model_body(fragility_model_id, show_compare_button=True, pages=pages)

    # ── Source Data ──
    st.markdown('---')
    st.markdown('## Source Data')
    df_exp = get_fragility_model_experiments(fragility_model_id)

    if df_exp.empty:
        st.info('No experiments are have been linked with this fragility model.')
    else:
        render_experiments_table(
            df_exp,
            with_reference(
                get_fragility_model_experiments_export(fragility_model_id)
            ),
            file_name=f'{fragility_model_id}_experiments.csv',
            pages=pages,
            component_id=component_id,
            key_prefix='src_',
            page_id=fragility_model_id,
        )

    # ── Available Experiments Not Used ──
    st.markdown('---')
    st.markdown('## Available Experiments Not Used in This Fragility')
    df_avail = get_fragility_model_available_experiments(fragility_model_id)

    if df_avail.empty:
        st.info(
            'No additional experiments on this component are available '
            'beyond the ones already linked to this fragility model.'
        )
    else:
        render_experiments_table(
            df_avail,
            with_reference(
                get_fragility_model_available_experiments_export(fragility_model_id)
            ),
            file_name=f'{fragility_model_id}_available_experiments.csv',
            pages=pages,
            component_id=component_id,
            key_prefix='avail_',
            page_id=fragility_model_id,
        )
