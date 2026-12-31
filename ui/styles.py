import streamlit as st

_CSS = """
<style>
/* ── Global ── */
html, body, [data-testid="stAppViewContainer"] {
    background-color: #ffffff;
    font-family: "Inter", "Segoe UI", sans-serif;
}

/* ── Top navigation ── */
/* The header is a flex row of logo | nav | toolbar actions. Centering inside
   the nav alone isn't enough: the logo and the toolbar are different widths,
   so the nav's own box is off-center and the links land left of the header's
   midpoint. Giving both flanking sections an equal flex basis makes them the
   same width, which puts the nav box — and so its centered links — at the
   true midpoint. The nav keeps a grow factor so its box stays wider than its
   contents; shrinking it to fit would sit right on the threshold at which the
   nav collapses its links into a "more" menu. */
[data-testid="stToolbar"] > div > *:first-child,
[data-testid="stToolbar"] > div > *:last-child {
    flex: 1 1 0;
    /* A zero flex-basis lets these shrink past their contents, and the logo
       image carries `min-width: 0` and `max-width: 100%`, so on a narrow
       window it would otherwise be squeezed to nothing. Floor them at their
       natural width: wide enough that the equal split still applies, so this
       only bites once the header genuinely runs out of room. */
    min-width: max-content;
}
/* `width: auto` is the load-bearing part: Streamlit gives the nav
   `width: 100%`, which makes it claim the whole row and leaves nothing for
   the flanking sections to grow into. Sizing it to its links instead lets the
   free space split three ways, and keeps its box wider than its contents so
   the nav doesn't sit on the threshold where it collapses the links into a
   "more" menu. Listed after the rule above so it wins for the nav itself. */
[data-testid="stToolbar"] > div > .rc-overflow {
    width: auto;
    flex: 1 1 auto;
    justify-content: center;
}

/* Streamlit reserves 8rem above the content to clear the top nav bar, which
   leaves a wide empty band under it. 60px of this is the header itself. */
[data-testid="stMainBlockContainer"] {
    padding-top: 5rem;
}
/* These styles and the scripts in utils.py show nothing, but each would still
   get a gap of its own above the page title. Scripts are the only thing the
   app draws with st.iframe. Not `display: none`, so that they surely run. */
[data-testid="stElementContainer"]:has(> [data-testid="stIFrame"]),
[data-testid="stElementContainer"]:has([data-testid="stMarkdownContainer"] > style) {
    position: absolute;
}

/* ── Main header area ── */
.ned-header h1 {
    font-size: 1.75rem;
    font-weight: 700;
    color: #1a1a2e;
    padding-top: 0;
    margin-bottom: 0.15rem;
}
.ned-header p {
    font-size: 0.95rem;
    color: #555;
    margin-top: 0;
}

/* ── Summary metric boxes ── */
.metric-row {
    display: flex;
    gap: 1rem;
    margin-bottom: 1.5rem;
}
.metric-box {
    background: #f4f5f7;
    border-radius: 10px;
    padding: 0.75rem 1.25rem;
    min-width: 140px;
}
.metric-box .metric-label {
    font-size: 0.78rem;
    color: #777;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: 0.2rem;
}
.metric-box .metric-value {
    font-size: 1.45rem;
    font-weight: 700;
    color: #1a1a2e;
}

/* ── Clamped long-text table cells ── */
/* Long free-text fields (e.g. Component Description) would otherwise wrap
   to as many lines as the text needs, inflating that row's height for
   every column in it. Clamping to 3 lines with a trailing ellipsis keeps
   row heights bounded; pair this class with a `title` attribute (see
   `clamp_cell()` in utils.py) so hovering still reveals the full text via
   the browser's native tooltip. */
.ned-clamp {
    display: -webkit-box;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
    cursor: help;
}

/* ── Dataframe tweaks ── */
[data-testid="stDataFrame"] {
    border-radius: 8px;
    overflow: hidden;
}

/* ── Inline selectbox labels ── */
div[data-testid="stSelectbox"] {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 0.75rem;
}
div[data-testid="stSelectbox"] label {
    white-space: nowrap;
    margin-bottom: 0;
    min-width: fit-content;
}
div[data-testid="stSelectbox"] > div {
    flex: 1;
}

/* ── Data dictionary tables ── */
/* Every schema table is Field | Type | Required | Description. Automatic
   column sizing gives Type and Required only as much room as the header word,
   so their short, formulaic values wrap over three lines and inflate the row
   height. Pinning the widths trades a little Description width for far fewer
   wrapped rows.

   Only Reference and Component (tables 1 and 2, in assets/data_dictionary.md's
   section order) get fixed widths; the rest keep automatic layout. Keep those
   two sections first, with no table above them. */
.st-key-data-dictionary table:nth-of-type(1),
.st-key-data-dictionary table:nth-of-type(2) {
    table-layout: fixed;
    width: 100%;
}
/* Reference: widen Required so "Required (defaults to `Other`)" fits on two
   lines instead of three. */
.st-key-data-dictionary table:nth-of-type(1) :is(th, td):nth-child(1) { width: 10%; }
.st-key-data-dictionary table:nth-of-type(1) :is(th, td):nth-child(2) { width: 12%; }
.st-key-data-dictionary table:nth-of-type(1) :is(th, td):nth-child(3) { width: 15%; }
/* Component: widen Type so "String (max 10), primary key" stops wrapping. */
.st-key-data-dictionary table:nth-of-type(2) :is(th, td):nth-child(1) { width: 12%; }
.st-key-data-dictionary table:nth-of-type(2) :is(th, td):nth-child(2) { width: 16%; }
.st-key-data-dictionary table:nth-of-type(2) :is(th, td):nth-child(3) { width: 12%; }

/* ── In-page navigation links ── */
/* The View / Back controls are st.page_link rather than st.button, so they
   can carry a query param. The Back links read as quiet table affordances
   without a permanent outline: no border or filled background at rest, just
   the grey wash on hover. Only the in-page links need this — the top nav bar
   is Streamlit's own chrome and is styled above. */
[data-testid="stPageLink"] a[data-testid="stPageLink-NavLink"] {
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 4px 12px;
    min-height: 40px;
    display: inline-flex;
    justify-content: center;
    align-items: center;
    color: rgb(49, 51, 63);
    background-color: transparent;
    text-decoration: none;
    line-height: 1.6;
}
[data-testid="stPageLink"] a[data-testid="stPageLink-NavLink"]:hover {
    color: rgb(49, 51, 63);
    background-color: rgba(151, 166, 195, 0.15);
}

/* ── Clickable table rows ── */
/* Each data row is wrapped in a container keyed "row-*" (components.py,
   record_table.py) so the whole row acts as a single click target for its
   detail page, replacing a separate "View" button. `st.columns()` renders as one flex box per row, so shading the
   row container's own background on hover paints continuously behind the
   inter-column gaps too, with no seam at the column boundaries. The row's
   actual navigation is still a real st.page_link anchor (a st.button in the
   component list, which opens on the page it is on) — kept for the same
   single-history-entry navigation and scroll-restore reasons as the Back
   links above — just visually hidden (not `display:none`, which would drop
   it from the tab order) and reached by anywhere-in-row clicks via the
   delegated click handler in `enable_row_click_navigation` (utils.py).
   The hiding is applied to the anchor's whole stElementContainer, not just
   the anchor: the link now shares the row's first data column rather than
   sitting in a column of its own, and taking the container out of flow
   entirely means it contributes neither width nor a share of the column's
   flex `gap` to that cell. `position: relative` on the row keeps the
   absolutely positioned container anchored to its own row. */
[class*="st-key-row-"] {
    position: relative;
}
[class*="st-key-row-"]:hover {
    background-color: rgba(151, 166, 195, 0.15);
    cursor: pointer;
}
[class*="st-key-row-"]
    div[data-testid="stElementContainer"]:has(
        a[data-testid="stPageLink-NavLink"], button
    ) {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
}

/* ── Record tables (record_table.py) ── */
/* The header labels are buttons that sort, and look like the headers of the
   component list until the pointer is on them. */
[class*="_table-header"] {
    border-bottom: 2px solid #e0e0e0;
    padding-bottom: 0.4rem;
}
[class*="_table-header"] button {
    min-height: 0;
    padding: 0;
    border: 0;
    text-align: inherit;
    vertical-align: top;
}
[class*="_table-header"] button p {
    font-size: 0.8rem;
    font-weight: 600;
    color: #555;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    text-align: inherit;
    white-space: normal;
}
/* The info icon, which upper case would turn into another character, and the
   arrow of the column that the table is sorted by. */
[class*="_table-header"] button p span {
    font-size: 0.75rem;
    font-weight: 400;
    text-transform: none;
}
[class*="_table-header"] button:hover p {
    color: rgb(28, 98, 185);
}
.ned-cell {
    display: block;
    font-size: 0.88rem;
    line-height: 1.45;
}
/* With many columns in a narrow window, a long word gets a hyphen where it has
   to break. */
.ned-cell,
[class*="_table-header"] button p {
    hyphens: auto;
}
/* The active filters. */
[class*="_filter-chips"] button[kind="secondary"] {
    min-height: 0;
    padding: 0.1rem 0.7rem;
    border-radius: 1rem;
    border-color: rgba(28, 98, 185, 0.35);
    background-color: rgba(28, 98, 185, 0.08);
}
[class*="_filter-chips"] button[kind="secondary"] :is(p, span) {
    font-size: 0.85rem;
    color: rgb(28, 98, 185);
}

/* ── Component list ── */
/* The list scrolls in a box of fixed height (components.py), so its header row
   is pinned to the top of the box and the rows sit closer together than in the
   full-page tables. */
.st-key-component-list {
    gap: 0;
    padding-top: 0;
}
/* Streamlit wraps the header row in a box of its own size, so that box is the
   one that has to stick. */
.st-key-component-list > :has(> .st-key-component-list-header) {
    position: sticky;
    top: 0;
    z-index: 1;
}
.st-key-component-list-header {
    padding: 0.6rem 0.5rem 0.4rem;
    background-color: #ffffff;
    border-bottom: 2px solid #e0e0e0;
}
.st-key-component-list [class*="st-key-row-"] {
    padding: 0.35rem 0.5rem;
}
.st-key-component-list .st-key-row-comp-selected,
.st-key-component-list .st-key-row-comp-selected:hover {
    background-color: rgba(28, 98, 185, 0.12);
    box-shadow: inset 3px 0 0 rgb(28, 98, 185);
}

/* Has a script but nothing to show; see follow_browser_url in utils.py. */
.st-key-browser-url {
    display: none;
}

/* ── Component detail attribute grid ── */
.attr-grid {
    display: grid;
    grid-template-columns: 200px 1fr;
    row-gap: 0.6rem;
    column-gap: 1rem;
    margin-bottom: 1.5rem;
}
.attr-label {
    font-size: 0.88rem;
    color: #555;
    font-weight: 600;
}
.attr-value {
    font-size: 0.95rem;
    color: #1a1a2e;
}
.attr-hint {
    grid-column: 2;
    font-size: 0.78rem;
    color: #888;
    margin-top: -0.4rem;
}

/* ── Compare Fragilities: divider between baseline/comparison attributes ── */
[class*="st-key-cmp-attr-right-"] {
    border-left: 1px solid #d8dce3;
    padding-left: 0.75rem;
}

/* ── Compare Fragilities: damage-state comparison table ── */
.ds-cmp-table {
    width: 100%;
    table-layout: fixed;
    border-collapse: collapse;
    font-size: 0.88rem;
}
.ds-cmp-table th,
.ds-cmp-table td {
    padding: 0.45rem 0.6rem;
    text-align: left;
    vertical-align: top;
    white-space: normal;
    overflow-wrap: break-word;
    border-bottom: 1px solid #ececec;
}
.ds-cmp-table th.ds-cmp-attr,
.ds-cmp-table td.ds-cmp-attr {
    font-weight: 600;
    color: #1a1a2e;
}
.ds-cmp-table th.ds-cmp-group {
    background-color: #eef1f5;
    font-weight: 700;
    color: #1a1a2e;
    text-align: center;
    border-bottom: 1px solid #d8dce3;
}
.ds-cmp-table th.ds-cmp-side {
    font-size: 0.76rem;
    font-weight: 600;
    color: #777;
    text-transform: uppercase;
    letter-spacing: 0.03em;
}
.ds-cmp-table th.ds-cmp-shaded,
.ds-cmp-table td.ds-cmp-shaded {
    background-color: #f4f5f7;
}
.ds-cmp-table th.ds-cmp-group-start,
.ds-cmp-table td.ds-cmp-group-start {
    border-left: 2px solid #c9ccd3;
}
</style>
"""


def inject() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)
