import math

import pandas as pd
import streamlit as st

# Rows shown per page. Rendering every row at once makes the long tables
# (200+ experiments) slow to build on each rerun and slow to paint in the
# browser.
PAGE_SIZE = 50


def current_page(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """The rows of ``df`` on the page chosen in ``page_controls``.

    Those controls are drawn below the table, so the page number is read from
    session state here, before the widget exists."""
    n_pages = max(math.ceil(len(df) / PAGE_SIZE), 1)
    # Clamp a page number chosen before a filter shortened the table, so the
    # widget doesn't raise when its max shrinks.
    if st.session_state.get(key, 1) > n_pages:
        st.session_state[key] = n_pages
    start = (st.session_state.get(key, 1) - 1) * PAGE_SIZE
    return df.iloc[start : start + PAGE_SIZE]


def page_controls(n: int, key: str, noun: str) -> None:
    """The page number input and row count below a table of ``n`` rows, for a
    table longer than one page. ``noun`` is what a row is, in the plural."""
    if n <= PAGE_SIZE:
        return
    n_pages = math.ceil(n / PAGE_SIZE)
    c_info, c_page = st.columns([5, 1], vertical_alignment='bottom')
    page = c_page.number_input(
        'Page', min_value=1, max_value=n_pages, key=key, persist_state='session'
    )
    start = (page - 1) * PAGE_SIZE
    c_info.caption(
        f'Showing {noun} {start + 1}–{min(start + PAGE_SIZE, n)} of {n} '
        f'(page {page} of {n_pages}). The CSV download includes all {noun}.'
    )
