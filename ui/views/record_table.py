"""The table that lists specimens, observations and fragility models.

A record has more fields than fit across a page, and a table that scrolls
sideways is hard to use. So the table shows a few of them, and the user can sort
by any column, choose other columns, and filter by any field, shown or not.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd
import streamlit as st

from utils import (
    clamp_cell,
    column_alignment,
    csv_safe,
    esc,
    fmt,
    id_cell,
    md_escape,
)
from views.pagination import current_page, page_controls

# As many columns as stay readable without scrolling sideways.
MAX_COLUMNS = 9

# What ``fmt()`` makes of a missing value.
_BLANK = fmt(None)

# Text longer than this is cut to three lines in a cell.
_LONG_TEXT = 60

# A filter lists its field's values, unless there are more than this many or one
# is longer than this. Then it searches them. A few are listed as buttons.
_MANY_VALUES = 40
_LONG_VALUE = 100
_FEW_VALUES = 8

# A filter's setting: the values picked, the words to look for, or the lowest
# and highest number.
Setting = list[str] | str | tuple[float | None, float | None]


@dataclass(frozen=True)
class Field:
    """A field of a record. ``label`` is its name in the DataFrame, the menus
    and, unless there is a ``header``, above its column."""

    label: str
    width: float = 1.5
    help: str | None = None
    header: str | None = None
    # Whether its column is shown until the user chooses other columns.
    default: bool = False
    # Whether to filter it by lowest and highest value.
    number: bool = False
    # Another column of the DataFrame, whose values the filter goes by instead.
    filter_by: str | None = None

    @property
    def filter_column(self) -> str:
        return self.filter_by or self.label


@dataclass(frozen=True)
class RecordType:
    """What a table lists. The first field is the record's id, whose column is
    always shown."""

    singular: str
    plural: str
    fields: tuple[Field, ...]
    # The field the filter menu opens on.
    first_filter: str

    @property
    def key(self) -> str:
        return self.plural.replace(' ', '-')


def count_records(record: RecordType, n: int, total: int) -> str:
    """How many of ``total`` records are listed, such as "3 of 8 specimens"."""
    noun = record.singular if total == 1 else record.plural
    return f'{n:,} {noun}' if n == total else f'{n:,} of {total:,} {noun}'


def _text(val) -> str:
    """A value as the table shows it. SQLite returns whole numbers such as a
    damage state's rank as floats when some rows have none."""
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return fmt(val)


def as_text(df: pd.DataFrame, fields: tuple[Field, ...]) -> pd.DataFrame:
    """The columns of ``df`` that ``fields`` use, as the table shows them. The
    filters and the order of the rows go by this text too."""
    columns = dict.fromkeys(c for f in fields for c in (f.label, f.filter_column))
    return pd.DataFrame({c: df[c].map(_text) for c in columns}, index=df.index)


def _searchable(text: str) -> str:
    """Ids have "_" and "|" where a reader sees a space."""
    return re.sub(r'[\s_|]+', ' ', text.casefold())


def matches(values: pd.Series, setting: Setting) -> pd.Series:
    """Which ``values`` a filter's setting keeps. A search keeps those with every
    word in it, and a lowest or highest value leaves blanks out."""
    if isinstance(setting, list):
        return values.isin(setting)
    if isinstance(setting, str):
        words = _searchable(setting).split()
        return values.map(lambda v: all(w in _searchable(v) for w in words))
    low, high = setting
    return pd.to_numeric(values, errors='coerce').between(
        float('-inf') if low is None else low,
        float('inf') if high is None else high,
    )


def sorted_index(values: pd.Series, ascending: bool = True) -> list:
    """The index of ``values`` in sorted order. Numbers within text count as
    numbers, so "S10" follows "S9". Blanks come last either way."""
    filled = values[values != _BLANK]
    numbers = pd.to_numeric(filled, errors='coerce')
    if numbers.notna().all():
        keys = dict(zip(filled.index, numbers))
    else:
        keys = {}
        for i, value in filled.items():
            parts = re.split(r'(\d+)', value.casefold())
            parts[1::2] = [int(p) for p in parts[1::2]]
            keys[i] = parts
    order = sorted(keys, key=keys.__getitem__, reverse=not ascending)
    return order + values.index[values == _BLANK].tolist()


def _menu_label(label: str) -> str:
    """A field's label for a button. Without the no-break space, Markdown reads
    the "# " of a count as the start of a heading."""
    return label.replace('# ', '#\u00a0')


def _header_label(field: Field, sort: tuple[str, bool] | None) -> str:
    """The label of a column's header button, with an info icon if there is help
    and an arrow if the table is sorted by it. The icon stays with the last word,
    but may leave a word that is alone on its line, which beats breaking it."""
    label = _menu_label(field.header or field.label)
    if field.help:
        label += ('\u00a0' if ' ' in label else ' ') + ':gray[ⓘ]'
    if sort and sort[0] == field.label:
        label += f' :primary[{"↑" if sort[1] else "↓"}]'
    return label


def _describe(setting: Setting) -> str:
    """A filter's setting, in short."""
    if isinstance(setting, str):
        return f'“{setting}”'
    if isinstance(setting, tuple):
        low, high = setting
        if high is None:
            return f'at least {low:g}'
        if low is None:
            return f'at most {high:g}'
        return f'{low:g} to {high:g}'
    names = ['Blank' if v == _BLANK else v for v in setting]
    more = f' +{len(names) - 2}' if len(names) > 2 else ''
    return ', '.join(names[:2]) + more


# ── Callbacks ──
# ``key`` is the table's own prefix for its keys in the session state. What the
# user chose is kept under names of its own rather than read from the widgets,
# since Streamlit forgets a widget's value while it is not on the page.


def _back_to_first_page(key: str) -> None:
    st.session_state[f'{key}_page'] = 1


def _sort_by(key: str, label: str) -> None:
    """Sort up, then down, then not at all."""
    now = st.session_state.get(f'{key}_sort')
    st.session_state[f'{key}_sort'] = {
        (label, True): (label, False),
        (label, False): None,
    }.get(now, (label, True))
    _back_to_first_page(key)


def _set_filter(key: str, label: str, widget_keys: list[str]) -> None:
    values = [st.session_state[k] for k in widget_keys]
    setting = tuple(values) if len(values) == 2 else values[0]
    filters = dict(st.session_state.get(f'{key}_filters', {}))
    if setting in ([], '', (None, None)):
        filters.pop(label, None)
    else:
        filters[label] = setting
    st.session_state[f'{key}_filters'] = filters
    _back_to_first_page(key)


def _clear_filters(key: str, labels: list[str]) -> None:
    filters = st.session_state[f'{key}_filters']
    st.session_state[f'{key}_filters'] = {
        label: s for label, s in filters.items() if label not in labels
    }
    _back_to_first_page(key)


def _set_columns(key: str, record: RecordType, offered: list[str]) -> None:
    """Show the picked columns in every table of this type. Those chosen before
    that this table has no data for stay chosen for the others."""
    picked = st.session_state[f'{key}_columns']
    if len(picked) >= MAX_COLUMNS:  # The id takes up one column too.
        st.session_state[f'{key}_columns_full'] = True
        return
    chosen = _chosen_columns(record)
    st.session_state[f'{record.key}_columns'] = [
        *(c for c in chosen if c not in offered),
        *picked,
    ]
    st.session_state[f'{record.key}_columns_changed'] = True


def _reset_columns(record: RecordType) -> None:
    st.session_state.pop(f'{record.key}_columns', None)
    st.session_state[f'{record.key}_columns_changed'] = True


def _default_columns(record: RecordType) -> list[str]:
    return [f.label for f in record.fields if f.default]


def _chosen_columns(record: RecordType) -> list[str]:
    return st.session_state.get(f'{record.key}_columns', _default_columns(record))


# ── Parts of the table ──


def _filter_widget(key: str, field: Field, values: pd.Series) -> None:
    """The widget that sets one field's filter: a list to pick from, a search,
    or a lowest and highest value, whichever suits ``values``."""
    label = field.label
    setting = st.session_state.get(f'{key}_filters', {}).get(label)
    widget_key = f'{key}_filter_{label}'

    if field.number:
        numbers = pd.to_numeric(values, errors='coerce')
        keys = [f'{widget_key}_from', f'{widget_key}_to']
        for col, name, k, value, bound in zip(
            st.columns(2),
            ('From', 'To'),
            keys,
            setting or (None, None),
            (numbers.min(), numbers.max()),
        ):
            st.session_state[k] = value
            col.number_input(
                name,
                value=None,
                placeholder=f'{bound:g}',
                format='%g',
                key=k,
                on_change=_set_filter,
                args=(key, label, keys),
            )
        return

    common = {
        'label': label,
        'label_visibility': 'collapsed',
        'key': widget_key,
        'on_change': _set_filter,
        'args': (key, label, [widget_key]),
    }
    counts = values.value_counts()
    if len(counts) > _MANY_VALUES or values.str.len().max() > _LONG_VALUE:
        st.session_state[widget_key] = setting or ''
        st.text_input(placeholder='Contains…', **common)
        return

    def name(value: str) -> str:
        return f'{"Blank" if value == _BLANK else value} ({counts[value]:,})'

    st.session_state[widget_key] = setting or []
    distinct = values.drop_duplicates()
    options = distinct[sorted_index(distinct)].tolist()
    if len(options) <= _FEW_VALUES:
        # Unlike a list, buttons read Markdown.
        st.pills(
            options=options,
            selection_mode='multi',
            format_func=lambda v: md_escape(name(v)),
            **common,
        )
    else:
        st.multiselect(options=options, format_func=name, **common)


def _filter_menu(key: str, record: RecordType, text: pd.DataFrame) -> None:
    """The menu that filters by one field at a time. It leaves out the fields
    that are the same for every record."""
    fields = {
        f.label: f for f in record.fields if text[f.filter_column].nunique() > 1
    }
    if not fields:
        return
    labels = list(fields)
    first = labels.index(record.first_filter) if record.first_filter in labels else 0
    with st.popover('Filter', icon=':material/filter_list:', key=f'{key}_filter'):
        label = st.selectbox(
            'Field',
            labels,
            index=first,
            key=f'{key}_filter_field',
            persist_state='session',
        )
        _filter_widget(key, fields[label], text[fields[label].filter_column])


def _columns_menu(
    key: str, record: RecordType, offered: list[Field], shown: list[Field]
) -> None:
    """The menu that chooses the columns next to the id."""
    if not offered:
        return
    with st.popover('Columns', icon=':material/view_column:', key=f'{key}_cols'):
        st.session_state[f'{key}_columns'] = [f.label for f in shown]
        st.pills(
            'Columns',
            [f.label for f in offered],
            selection_mode='multi',
            format_func=_menu_label,
            label_visibility='collapsed',
            key=f'{key}_columns',
            on_change=_set_columns,
            args=(key, record, [f.label for f in offered]),
        )
        foot = st.container(
            horizontal=True,
            horizontal_alignment='distribute',
            vertical_alignment='center',
        )
        full = st.session_state.pop(f'{key}_columns_full', False)
        foot.caption(
            f'{len(shown) + 1} of up to {MAX_COLUMNS} columns shown.'
            + (' **Remove one to add another.**' if full else ''),
            width='content',
        )
        if set(_chosen_columns(record)) != set(_default_columns(record)):
            foot.button(
                'Reset',
                type='tertiary',
                key=f'{key}_columns_reset',
                on_click=_reset_columns,
                args=(record,),
            )


def _active_filters(key: str, filters: dict[str, Setting]) -> None:
    """A button for each active filter, which removes it."""
    with st.container(horizontal=True, gap='xsmall', key=f'{key}_filter-chips'):
        for label, setting in filters.items():
            st.button(
                f'{_menu_label(label)}: {md_escape(_describe(setting))}',
                icon=':material/close:',
                icon_position='right',
                key=f'{key}_remove_{label}',
                on_click=_clear_filters,
                args=(key, [label]),
            )
        if len(filters) > 1:
            st.button(
                'Clear all',
                type='tertiary',
                key=f'{key}_clear',
                on_click=_clear_filters,
                args=(key, list(filters)),
            )


def _header(key: str, fields: list[Field], sort: tuple[str, bool] | None) -> None:
    """The column headers, each a button that sorts by its column."""
    with st.container(key=f'{key}_table-header'):
        for col, f in zip(
            st.columns([f.width for f in fields], gap='xsmall'), fields
        ):
            count = column_alignment(f.label) == 'center'
            col.container(horizontal_alignment='center' if count else 'left').button(
                _header_label(f, sort),
                type='tertiary',
                help=f.help,
                key=f'{key}_sort_{f.label}',
                on_click=_sort_by,
                args=(key, f.label),
            )


def _rows(
    key: str,
    df: pd.DataFrame,
    text: pd.DataFrame,
    fields: list[Field],
    link: Callable | None,
) -> None:
    long = {f.label for f in fields if text[f.label].str.len().max() > _LONG_TEXT}
    # Only rows that are links are keyed "row-*", which makes them look and act
    # clickable.
    prefix = f'row-{key}' if link else f'{key}_row'
    for i, row in enumerate(df.index):
        with st.container(key=f'{prefix}-{i}'):
            cols = st.columns([f.width for f in fields], gap='xsmall')
            if link:
                # The link rides along in the first data column. styles.py takes
                # it out of flow, so it costs the cell neither width nor spacing.
                page, query_params = link(df.loc[row])
                cols[0].page_link(page, label='View', query_params=query_params)
            for col, f in zip(cols, fields):
                show = (
                    id_cell
                    if f is fields[0]
                    else clamp_cell
                    if f.label in long
                    else esc
                )
                col.markdown(
                    f"<span class='ned-cell'>{show(text.at[row, f.label])}</span>",
                    unsafe_allow_html=True,
                    text_alignment=column_alignment(f.label),
                )


@st.fragment
def render_record_table(
    record: RecordType,
    df: pd.DataFrame,
    table_id: str,
    link: Callable[[pd.Series], tuple] | None = None,
    summarize: Callable[[pd.DataFrame], str] | None = None,
    export: Callable[[pd.DataFrame], pd.DataFrame] | None = None,
    file_name: str = '',
    paired: bool = False,
) -> None:
    """Render the records in ``df``, one row each: how many there are, the
    Filter and Columns menus, and the table.

    ``table_id`` says whose records these are, such as a component's id. The
    filters, the order and the page belong to that one table, while the chosen
    columns apply to every table of the same type. All of them are kept while
    another table or page is open.

    ``link`` returns the page a row opens and its query params. Without it, rows
    are not clickable. ``summarize`` adds to the count of the records listed.
    ``export`` makes the CSV download from the rows the filters leave, in the
    order shown. Without it, there is no download.

    This is a fragment, so a click in the table redraws the table alone. With
    ``paired``, for a page with two tables of the same type, choosing columns
    redraws the page, so that both show them."""
    if st.session_state.pop(f'{record.key}_columns_changed', False) and paired:
        st.rerun()

    key = f'{record.key}_{table_id}'
    df = df.reset_index(drop=True)
    text = as_text(df, record.fields)

    filters = st.session_state.get(f'{key}_filters', {})
    keep = pd.Series(True, index=df.index)
    for f in record.fields:
        if f.label in filters:
            keep &= matches(text[f.filter_column], filters[f.label])
    offered = [f for f in record.fields[1:] if (text[f.label] != _BLANK).any()]
    chosen = _chosen_columns(record)
    shown = [f for f in offered if f.label in chosen][: MAX_COLUMNS - 1]
    fields = [record.fields[0], *shown]

    sort = st.session_state.get(f'{key}_sort')
    if sort and sort[0] not in {f.label for f in fields}:
        sort = None  # Nothing on the page would say what the order is.
    order = sorted_index(text[sort[0]], sort[1]) if sort else df.index
    listed = df.loc[[i for i in order if keep[i]]]

    with st.container(
        horizontal=True,
        horizontal_alignment='distribute',
        vertical_alignment='center',
    ):
        st.markdown(
            f'**{count_records(record, len(listed), len(df))}'
            f'{summarize(listed) if summarize else ""}**',
            width='content',
        )
        with st.container(horizontal=True, width='content', gap='xsmall'):
            _filter_menu(key, record, text)
            _columns_menu(key, record, offered, shown)
    if filters:
        _active_filters(key, filters)
    if listed.empty:
        st.info(f'No {record.plural} match these filters.')
        return

    _header(key, fields, sort)
    page_key = f'{key}_page'
    _rows(key, current_page(listed, page_key), text, fields, link)
    page_controls(len(listed), page_key, record.plural)

    if export:
        n = len(listed)
        noun = (record.singular if n == 1 else record.plural).title()
        st.download_button(
            f'Download {n:,} {noun} as CSV',
            csv_safe(export(listed)).to_csv(index=False).encode('utf-8-sig'),
            file_name=file_name,
            mime='text/csv',
            key=f'{key}_csv',
        )
