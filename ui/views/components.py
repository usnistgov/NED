from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd
import streamlit as st

from db import get_components, group_filter_options, resolve_group_filter
from utils import (
    FIELD_HELP,
    column_alignment,
    esc,
    header_span,
    scroll_to_picked_row,
)
from views.component_records import (
    render_component_experiments,
    render_component_fragility_models,
    render_component_specimens,
)


@dataclass(frozen=True)
class RecordView:
    """One kind of record of the picked component, shown by its own button."""

    label: str
    count: str  # its count column in the component list
    render: Callable[[str, dict], None]


# In the order of the buttons, by their `show` query param.
_RECORD_VIEWS = {
    'specimens': RecordView('Specimens', '# Specimens', render_component_specimens),
    'observations': RecordView(
        'Observations', '# Observations', render_component_experiments
    ),
    'fragility-models': RecordView(
        'Fragility Models', '# Fragility Models', render_component_fragility_models
    ),
}
_COUNTS = [view.count for view in _RECORD_VIEWS.values()]

# Height of the scrolling component list. Short enough that the picked
# component's records start on the first screen of a laptop.
_LIST_HEIGHT = 320

# Synonym groups for component search.
#
# Each inner list is a set of interchangeable practitioner terms. When a
# search matches any term in a group, every other term in that group is
# searched too — so field vocabulary ("riser", "gypsum", "glazing") reaches
# the canonical component names, elements, and sub-elements stored in the
# database, even when the typed word never appears in the data verbatim.
#
# To extend: add a term to an existing group, or append a new group. No other
# code changes are required — this is the single source of truth for synonyms.
_SEARCH_SYNONYMS: list[list[str]] = [
    [
        'sprinkler',
        'sprinkler drop',
        'riser',
        'branch line',
        'standpipe',
        'fire suppression',
    ],
    ['pipe', 'piping', 'plumbing', 'conduit'],
    ['glass', 'glazing', 'glazed', 'curtain wall', 'storefront', 'window'],
    ['partition', 'drywall', 'gypsum', 'gyp board', 'wall board', 'stud wall'],
    ['hvac', 'duct', 'ductwork', 'diffuser', 'air handler', 'air distribution'],
]

_GROUP_FILTER_HELP = (
    f'{FIELD_HELP["major_group"]} {FIELD_HELP["group"]} Major groups are '
    'listed above their groups — pick one to filter to everything under '
    'it, or pick a specific group indented beneath it.'
)

_HEADERS = ('ID', 'Group', 'Subelement', 'Component')
_COLUMN_HELP = {
    'Group': FIELD_HELP['group'],
    'Subelement': FIELD_HELP['subelement'],
    '# Specimens': FIELD_HELP['component_specimens'],
    '# Observations': FIELD_HELP['component_observations'],
}
_WIDTHS = (1, 2.2, 2.2, 2.6, 1.35, 1.72, 1.2)

# The filters' query params: the Group option and the search text.
_FILTER_PARAMS = ('group', 'search')


def link_back_params(component_id: str, show: str) -> dict[str, str]:
    """Query params for a detail page's link back to its component, with the
    list and records as the user left them. ``show`` is the view to open when
    there is none to go back to, e.g. after opening a shared link.

    Such a link sets an explicit target URL, so it has to carry them all."""
    params = dict(st.session_state.get('components_filters', {}))
    params['show'] = st.session_state.get('components_show', show)
    if component_id:
        params['component'] = component_id
    return params


def _seed_filters_from_url(group_options: list[str]) -> None:
    """Set the filter widgets from the URL, unless the URL still says what
    ``_sync_filters`` last wrote, i.e. the user has only used the widgets.

    A link, Back or Forward changes the URL under the widgets. Picking a
    component stays on this page, so the widgets would otherwise keep their
    values and write them over the URL the user just went back to."""
    url = {n: st.query_params[n] for n in _FILTER_PARAMS if n in st.query_params}
    if (
        url == st.session_state.get('components_filters')
        and 'components_search' in st.session_state
    ):
        return
    group = url.get('group')
    st.session_state['components_group'] = (
        group if group in group_options else group_options[0]
    )
    st.session_state['components_search'] = url.get('search', '')


def _sync_filters(active: dict[str, str]) -> None:
    """Mirror the filters into the URL, so the view can be shared and Back
    restores it, and into session_state for ``link_back_params``. ``active``
    has only the filters in use, which keeps the URL clean."""
    for name in _FILTER_PARAMS:
        if name in active:
            if st.query_params.get(name) != active[name]:
                st.query_params[name] = active[name]
        elif name in st.query_params:
            del st.query_params[name]

    st.session_state['components_filters'] = active


def _expand_search_terms(query: str) -> list[str]:
    """Return the search query plus any synonymous terms.

    A synonym group is pulled in when the query matches one of its terms in
    either substring direction, so both "riser" -> "sprinkler" and
    "sprinkler" -> "riser" expansions resolve. The original query is always
    included so exact matching behavior is never lost.
    """
    q = query.strip().lower()
    terms = {q}
    for group in _SEARCH_SYNONYMS:
        if any(q in term or term in q for term in group):
            terms.update(group)
    return [t for t in terms if t]


def _cell(col, label: str, value: str) -> None:
    """Render the text of one cell of column ``label`` at the table's body
    font size."""
    col.markdown(
        f"<span style='font-size:0.88rem;'>{value}</span>",
        unsafe_allow_html=True,
        text_alignment=column_alignment(label),
    )


def _filter_by_search(df: pd.DataFrame, search: str) -> pd.DataFrame:
    """Return the rows of `df` matching `search`, or all rows if it is blank.

    The guard is on `search.strip()`, not on `search`. A whitespace-only
    query is truthy but _expand_search_terms strips it to '', which is a
    substring of every synonym term, so every group is pulled in while the
    query itself is dropped from the returned list. Filtering on that gives
    an OR over every synonym with nothing that matches everything, silently
    hiding any row that mentions no synonym -- so blank input has to skip
    filtering entirely rather than fall through to the mask.
    """
    if not search.strip():
        return df

    terms = _expand_search_terms(search)
    search_cols = ['ID', 'Name', 'Element', 'Subelement']
    mask = pd.Series(False, index=df.index)
    for term in terms:
        for col in search_cols:
            mask |= df[col].str.contains(term, case=False, na=False, regex=False)
    return df[mask]


def _view_for(row: pd.Series) -> str | None:
    """Which records to show for a component: the kind chosen last if it has
    any, else the first kind it has. None when it has no records at all."""
    has = [name for name, view in _RECORD_VIEWS.items() if row[view.count]]
    chosen = st.query_params.get('show')
    if chosen in has:
        return chosen
    return has[0] if has else None


def _open(**params: str | None) -> None:
    """Change what the page shows, by putting it in the URL: the view can then
    be shared, and Back returns to the one before. All in one update, because
    every update adds a step to the browser's history."""
    st.query_params.update({k: v for k, v in params.items() if v})


def _render_list(df: pd.DataFrame, selected_id: str) -> None:
    """Render the component list: a header row that stays in view, and one
    row per component, which opens that component when clicked.

    Each row holds a button, not a st.page_link as in the other tables: a
    page_link to the page it is on reruns it without updating the browser's
    URL, so the picked component would be lost on the next interaction."""
    with st.container(key='component-list-header'):
        h = st.columns(_WIDTHS, gap='xsmall')
        for col, label in zip(h, (*_HEADERS, *_COUNTS)):
            col.markdown(
                header_span(label, _COLUMN_HELP.get(label)),
                unsafe_allow_html=True,
                text_alignment=column_alignment(label),
            )

    for i, (_, row) in enumerate(df.iterrows()):
        key = 'row-comp-selected' if row['ID'] == selected_id else f'row-comp-{i}'
        with st.container(key=key):
            c = st.columns(_WIDTHS, gap='xsmall')
            # The row's button rides along in the first data column —
            # styles.py takes it out of flow, so it costs the cell neither
            # width nor spacing.
            c[0].button(
                f'Open {row["ID"]}',
                key=f'components_open_{row["ID"]}',
                on_click=_open,
                kwargs={'component': row['ID'], 'show': _view_for(row)},
            )
            _cell(c[0], 'ID', esc(row['ID']))
            _cell(c[1], 'Group', esc(row['Group']))
            _cell(c[2], 'Subelement', esc(row['Subelement']))
            _cell(c[3], 'Component', esc(row['Name']))
            for col, label in zip(c[4:], _COUNTS):
                _cell(col, label, f'{row[label]:,}')


def _render_selected(component_id: str, pages: dict, listed: bool) -> None:
    """Render the picked component's name, a button for each kind of record,
    and the table of the kind being shown."""
    df = get_components()
    match = df[df['ID'] == component_id]
    if match.empty:
        st.warning(f"Component '{component_id}' not found.")
        return
    row = match.iloc[0]

    st.markdown(f'### {esc(row["ID"])} – {esc(row["Name"])}')
    if not listed:
        st.caption('The current filters leave this component out of the list above.')

    shown = _view_for(row)
    with st.container(horizontal=True, key='record-buttons'):
        for name, view in _RECORD_VIEWS.items():
            st.button(
                view.label,
                key=f'components_show_{name}',
                type='primary' if name == shown else 'secondary',
                disabled=not row[view.count],
                on_click=_open,
                kwargs={'show': name},
            )
    if shown is None:
        st.info('NED has no records for this component yet.')
        return

    st.session_state['components_show'] = shown
    _RECORD_VIEWS[shown].render(component_id, pages)


def render(pages: dict) -> None:
    """Render the component list on top, and the records of the component
    picked in it below."""
    st.markdown(
        '<div class="ned-header"><h1>Nonstructural Element Database</h1></div>',
        unsafe_allow_html=True,
    )

    group_options, group_labels = group_filter_options()
    _seed_filters_from_url(group_options)

    c_group, c_search = st.columns(2)
    selected_option = c_group.selectbox(
        'Group',
        group_options,
        format_func=lambda v: group_labels.get(v, v),
        help=_GROUP_FILTER_HELP,
        key='components_group',
    )
    search = c_search.text_input(
        'Search',
        placeholder='Search by name, ID, element, sub-element, or keyword…',
        label_visibility='collapsed',
        icon=':material/search:',
        key='components_search',
    )

    active: dict[str, str] = {}
    if selected_option != group_options[0]:
        active['group'] = selected_option
    if search:
        active['search'] = search
    _sync_filters(active)

    df_all = df = get_components()
    major_filter, group_filter = resolve_group_filter(selected_option)
    if major_filter:
        df = df[df['major_group'] == major_filter]
    if group_filter:
        df = df[df['Group'] == group_filter]
    df = _filter_by_search(df, search)

    component_id = st.query_params.get('component', '')
    with st.container(height=_LIST_HEIGHT, key='component-list'):
        if df.empty:
            st.info('No components match the current filters.')
        else:
            _render_list(df, component_id)
    st.caption(f'Showing {len(df)} of {len(df_all)} components')

    listed = component_id in df['ID'].values
    if component_id:
        _render_selected(component_id, pages, listed)
    else:
        st.info(
            'Pick a component above to see its specimens, observations and '
            'fragility models.'
        )

    if listed:
        scroll_to_picked_row(component_id)
