import pandas as pd
import streamlit as st

from utils import (
    FIELD_HELP,
    clamp_cell,
    column_alignment,
    csv_safe,
    esc,
    has_values,
    header_span,
)
from views.pagination import current_page, page_controls

_WIDTHS = {
    'Reference': 1.5,
    'Specimen': 1.8,
    'Location': 1.35,
    'Component Detail': 1.6,
    'Material': 1.5,
    'Size Class': 1.2,
    'Component Description': 2.1,
    '# Observations': 1.6,
}
_HEADER_HELP = {
    'Component Detail': FIELD_HELP['comp_detail'],
    'Material': FIELD_HELP['material'],
    'Size Class': FIELD_HELP['size_class'],
    '# Observations': FIELD_HELP['specimen_observations'],
}
# Often blank, so shown only when a specimen in the table has a value.
_OPTIONAL = ('Material', 'Size Class')


def render_specimens_table(
    df: pd.DataFrame, df_export: pd.DataFrame, file_name: str, page_id: str
) -> None:
    """Render one row per specimen, and a CSV download of ``df_export``.

    Rows are not links: a specimen has no page of its own. Their containers
    are therefore not keyed "row-*", which would make them look and act
    clickable. ``page_id`` (the component id) keeps the page number from
    leaking to the next component."""
    n = len(df)
    st.markdown(f'**{n:,} specimen{"" if n == 1 else "s"}**')

    headers = [h for h in _WIDTHS if h not in _OPTIONAL or has_values(df[h])]
    widths = [_WIDTHS[h] for h in headers]
    for col, label in zip(st.columns(widths), headers):
        col.markdown(
            header_span(label, _HEADER_HELP.get(label)),
            unsafe_allow_html=True,
            text_alignment=column_alignment(label),
        )
    st.markdown(
        "<hr style='margin:0.25rem 0 0.1rem;border:none;border-top:2px solid #e0e0e0;'>",
        unsafe_allow_html=True,
    )

    page_key = f'{page_id}_spec_page'
    for _, row in current_page(df, page_key).iterrows():
        for col, label in zip(st.columns(widths), headers):
            show = clamp_cell if label == 'Component Description' else esc
            col.markdown(
                f"<span style='font-size:0.88rem;'>{show(row[label])}</span>",
                unsafe_allow_html=True,
                text_alignment=column_alignment(label),
            )
    page_controls(n, page_key, 'specimens')

    st.download_button(
        'Download Specimens as CSV',
        csv_safe(df_export).to_csv(index=False).encode('utf-8-sig'),
        file_name=file_name,
        mime='text/csv',
        key='spec_csv',
    )
