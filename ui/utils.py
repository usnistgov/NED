import html
import re
from urllib.parse import parse_qs

import pandas as pd
import streamlit as st

# Both of the behaviours below are pure <script> blobs with nothing to show,
# run inside a component iframe -- which is also what makes `window.parent`
# throughout them the app's own window. `st.iframe` is the supported way to
# render one: `st.components.v1.html` does the same thing but is deprecated in
# favour of it and logs a warning on every call, so on every rerun. It is not
# quite a drop-in, though -- it rejects the height=0 those calls passed, so
# these render at the 1px minimum instead. The inline reset keeps the srcdoc
# document's default 8px body margin from overflowing that 1px box, since
# `st.iframe` always enables scrolling.
_JS_IFRAME_RESET = '<style>html,body{margin:0;padding:0;overflow:hidden}</style>'


def _inject_js(markup: str) -> None:
    """Execute `markup` -- a <script> blob -- in an effectively invisible
    component iframe."""
    st.iframe(f'{_JS_IFRAME_RESET}{markup}', height=1)


_RESTORE_SCROLL_JS = """
<script>
    const win = window.parent;
    const doc = win.document;
    const container = (
        doc.querySelector('[data-testid="stMain"]')
        || doc.querySelector('[data-testid="stAppViewContainer"]')
        || doc.scrollingElement
    );

    // Saved by the listener in _CLICK_JS, under the same key. The params are
    // sorted because a link back need not have them in the order the user set
    // them in.
    const params = new URLSearchParams(win.location.search);
    params.sort();
    const key = 'ned-scroll:' + win.location.pathname + '?' + params;
    let target = 0;
    try {
        const saved = win.sessionStorage.getItem(key);
        if (saved !== null) target = parseFloat(saved) || 0;
    } catch (e) {}

    const applyScroll = () => {
        if (container) container.scrollTo(0, target);
        win.scrollTo(0, target);
    };
    // The new page (e.g. a long Components table) is often still painting
    // rows well after this first runs, and each layout shift can undo the
    // restored offset, so keep reapplying it until the container's height
    // has held steady for a few checks in a row (content has settled) or a
    // hard cap is hit, rather than a fixed handful of early retries. A page
    // too short to reach the offset has not settled, however steady: it stays
    // empty for a while before its records arrive.
    let lastHeight = -1;
    let stableChecks = 0;
    let ticks = 0;
    const tick = () => {
        applyScroll();
        const height = container ? container.scrollHeight : 0;
        const reachable = !container || height - container.clientHeight >= target;
        if (height === lastHeight && reachable) {
            stableChecks += 1;
        } else {
            stableChecks = 0;
            lastHeight = height;
        }
        ticks += 1;
        if (stableChecks >= 3 || ticks >= 30) {
            win.clearInterval(intervalId);
        }
    };
    const intervalId = win.setInterval(tick, 100);
    tick();
</script>
"""


def restore_scroll_on_page_change(page: str) -> None:
    """Restore the browser's remembered scroll position for the current URL
    when `page` differs from the page rendered on the previous run, falling
    back to the top of the page if nothing was remembered for it.

    Streamlit reruns the whole script in place rather than doing a real page
    navigation, so the browser keeps whatever scroll position it had before
    (e.g. partway down the Components table) instead of landing on the new
    page's own scroll position. The remembered position is keyed by the full
    URL (path *and* query params) in the browser's sessionStorage — saved
    client-side when the user clicks away from the page — so returning to
    it (e.g. via "Back to Components", or a real browser Back press)
    resumes where that exact view left off, including an active
    search/filter, while landing on a not-yet-visited page still starts at
    the top. Comparing against the last-rendered page (rather than firing on
    every run) avoids fighting same-page interactions like typing a filter.
    """
    if st.session_state.get('_last_rendered_page') == page:
        return
    st.session_state['_last_rendered_page'] = page
    # Streamlit reuses the existing component iframe when the markup is
    # byte-for-byte identical to what sits at the same position in the previous
    # render, and a reused iframe never re-executes its script. A nonce that
    # changes on every navigation forces a fresh iframe, so the scroll fires on
    # every page change rather than only the first one.
    nonce = st.session_state.get('_restore_scroll_nonce', 0) + 1
    st.session_state['_restore_scroll_nonce'] = nonce
    _inject_js(f'<!-- restore-scroll {nonce} -->{_RESTORE_SCROLL_JS}')


_CLICK_JS = """
<script>
    const win = window.parent;
    const doc = win.document;

    // Save the departing page's own scroll position the instant the user
    // clicks something that navigates away from it (every in-app navigation
    // control -- page_link, the top nav, a table's View link -- renders as
    // an <a>). This only fires on that genuine user action rather than on
    // `scroll` events, which also fire as a side effect of Streamlit tearing
    // the old page's content down once the new page starts mounting -- that
    // teardown collapses the container's scrollHeight and forces scrollTop
    // to 0, and a listener reacting to it would save that 0 under the
    // *old* page's key, overwriting the position being navigated away from
    // right as it's needed. Attached at most once per browser tab, and in the
    // capture phase so it always runs before the click's own navigation
    // handling. It is here and not in _RESTORE_SCROLL_JS because a listener
    // stops working once the iframe that added it is gone: that script's
    // iframe is replaced on every page change, this one stays.
    if (!win.__nedScrollListenerAttached) {
        win.__nedScrollListenerAttached = true;
        doc.addEventListener('click', (event) => {
            const target = event.target;
            const link = target && target.closest ? target.closest('a') : null;
            const container = doc.querySelector('[data-testid="stMain"]');
            if (!link || !container) return;
            const params = new URLSearchParams(win.location.search);
            params.sort();
            const key = 'ned-scroll:' + win.location.pathname + '?' + params;
            try {
                win.sessionStorage.setItem(key, String(container.scrollTop));
            } catch (e) {}
        }, true);
    }

    // Forward a click anywhere in a keyed "row-*" table-row container
    // (components.py, experiments_table.py, fragility_models_table.py) to
    // that row's own control -- a st.page_link anchor, or a st.button in the
    // component list -- which styles.py visually hides
    // (not `display:none`, so it stays reachable via Tab+Enter) so the row
    // reads as one clickable unit instead of a separate "View" button.
    // Dispatching a real .click() on the real control -- rather than
    // navigating directly -- means Streamlit's SPA-navigation interception
    // and the scroll-position save above both fire exactly as they do for a
    // literal click on a visible link. Guarded on `win` (survives every
    // rerun) so it's attached at most once per browser tab; a click that
    // already landed on the control is left alone so the synthetic .click()
    // doesn't recurse back into this same handler.
    if (!win.__nedRowClickDelegationAttached) {
        win.__nedRowClickDelegationAttached = true;
        const control = 'a[data-testid="stPageLink-NavLink"], button';
        doc.addEventListener('click', (event) => {
            const target = event.target;
            if (!target || !target.closest) return;
            const row = target.closest('[class*="st-key-row-"]');
            if (!row || target.closest(control)) return;
            const own = row.querySelector(control);
            if (own) own.click();
        }, true);
    }
</script>
"""


def enable_row_click_navigation() -> None:
    """Make every keyed "row-*" table-row container clickable anywhere in
    the row, not just on its own control (see `_CLICK_JS` above).
    Injected once, up front, so it covers all four row-tables (Components,
    Experiments, and the two Fragility Models tables) rather than needing a
    separate call per page. The same script saves the scroll position that
    ``restore_scroll_on_page_change`` goes back to."""
    _inject_js(_CLICK_JS)


_PICKED_ROW_JS = """
<script>
    const doc = window.parent.document;

    // Bring the picked row into view, e.g. after opening a shared link. A row
    // picked by clicking on it is already in view, and is left where it is.
    const row = doc.querySelector('.st-key-row-comp-selected');
    const header = doc.querySelector('.st-key-component-list-header');
    let list = header;
    while (list && getComputedStyle(list).overflowY !== 'auto') {
        list = list.parentElement;
    }
    const show = () => {
        const top = header.getBoundingClientRect().bottom;
        const bottom = list.getBoundingClientRect().bottom;
        const box = row.getBoundingClientRect();
        if (box.top < top || box.bottom > bottom) {
            list.scrollTop += box.top - top;
        }
    };
    if (row && list) {
        show();
        // Once more when a newly opened page has finished laying out its rows.
        setTimeout(show, 300);
    }
</script>
"""


def scroll_to_picked_row(picked: str) -> None:
    """Scroll the component list to the row of ``picked``.

    Draw it after the list. The script runs again only when its markup
    changes (see ``restore_scroll_on_page_change``), so the id goes into it;
    ``picked`` must be a known id, never text straight from the URL."""
    _inject_js(f'<!-- {esc(picked)} -->{_PICKED_ROW_JS}')


# Reports the query string in the browser's address bar after Back or Forward.
_BROWSER_URL_JS = """
export default function ({ data, setTriggerValue }) {
    // Streamlit calls this again whenever it redraws the component, without
    // cleaning up after the call before. So the listener is added once per
    // browser tab, and reads what the latest call stored here.
    const state = (window.__nedBrowserUrl ??= {});
    state.report = (arrived) => {
        // Streamlit does not let the app set the embed options.
        const params = new URLSearchParams(window.location.search);
        params.delete('embed');
        params.delete('embed_options');
        setTriggerValue('went', { search: params.toString(), arrived });
    };
    // `data` names the page being shown. After going back to another page,
    // report only once it is shown: a report from the page being left would
    // call the move off.
    if (state.left !== undefined && state.left !== data) {
        state.left = undefined;
        state.report(true);
    }
    state.page = data;
    state.path = window.location.pathname;

    if (!state.listening) {
        state.listening = true;
        window.addEventListener('popstate', () => {
            if (window.location.pathname === state.path) {
                state.report(false);
            } else {
                state.left = state.page;
            }
        });
    }
}
"""
_BROWSER_URL_KEY = 'browser-url'


def _use_browser_url() -> None:
    reported = st.session_state.get(_BROWSER_URL_KEY)
    if reported is None or reported.went is None:
        return
    search = reported.went['search']
    st.query_params.from_dict(parse_qs(search, keep_blank_values=True))
    if reported.went['arrived']:
        # This run replaces the one that opened the page, and cuts its return
        # to the saved scroll position short. Start that again.
        st.session_state.pop('_last_rendered_page', None)


def follow_browser_url(page: str) -> None:
    """Keep ``st.query_params`` in step with the address bar on Back and
    Forward. Call it once per run, before the page is drawn.

    Streamlit reruns the app then, but with the query string it remembers from
    before, so the app would keep showing the record the user just left."""
    st.components.v2.component('ned_browser_url', js=_BROWSER_URL_JS)(
        key=_BROWSER_URL_KEY, data=page, on_went_change=_use_browser_url
    )


def fmt(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return '—'
    s = str(val).strip()
    return s or '—'


def has_values(series: pd.Series) -> bool:
    """Whether at least one entry in ``series`` has a real (non-blank) value,
    using the same notion of "blank" as the rest of the tables (``fmt()``
    turns ``None``/``NaN``/empty strings into '—')."""
    return series.apply(fmt).ne('—').any()


def esc(val) -> str:
    return html.escape(fmt(val), quote=True)


def id_cell(val) -> str:
    """HTML for a table cell showing a record id such as
    "ArayaLetelier-2012|Wall_Specimen_A".

    An id has no spaces, so without help a narrow column breaks it in the
    middle of a word. This lets it break after "|" and "_". The underscores
    are written as entities, because Markdown would read some as italics."""
    return esc(val).replace('|', '|<wbr>').replace('_', '&#95;<wbr>')


# Any run of whitespace — including the newlines that many free-text fields
# carry over from their source documents (see `clamp_cell` below).
_WHITESPACE_RUN = re.compile(r'\s+')


def clamp_cell(val) -> str:
    """HTML for a table cell whose text is visually clamped to 3 lines with
    a trailing ellipsis (see `.ned-clamp` in styles.py), with the full text
    available as a native tooltip on hover. Used for long free-text fields
    (e.g. Component Description) that would otherwise wrap to as many lines
    as the text needs and inflate that row's height for every column in it.

    Whitespace is collapsed to single spaces first. Many Component
    Description values arrive as several lines, most often a prose lead-in
    followed by a numbered list on the following lines, and the cell is
    handed to `st.markdown(unsafe_allow_html=True)`, which runs a Markdown
    pass before the HTML is parsed. A list marker at the start of a line
    interrupts the enclosing paragraph, closing it in the middle of this
    function's own `<span>` tag — so the opening tag was emitted as literal
    text ('<span class="ned-clamp" title="...'), the rest rendered as an
    unclamped list, and the row grew to the description's full height. On
    one line there are no line starts for a Markdown block construct to
    begin at, so the span stays inline HTML and the clamp applies. A
    tooltip is a single run of text either way, and the detail pages still
    render the description with its original line breaks intact."""
    text = esc(_WHITESPACE_RUN.sub(' ', fmt(val)))
    return f'<span class="ned-clamp" title="{text}">{text}</span>'


def attr(
    label: str,
    value: str,
    caption: str | None = None,
    help_text: str | None = None,
) -> None:
    c1, c2 = st.columns([1, 3])
    c1.markdown(f'**{label}**', help=help_text)
    c2.markdown(value)
    if caption:
        c2.caption(caption)


def _md_to_plain(text: str) -> str:
    """Strip the light Markdown used in FIELD_HELP entries (``**bold**`` and
    ``- `` bullets) down to plain text.

    FIELD_HELP strings are written for Streamlit's own ``help=`` tooltip,
    which renders Markdown. Embedding one verbatim in an HTML attribute (as
    ``header_span`` does below) instead runs it through Streamlit's Markdown
    pass a second time, splicing literal ``<strong>``/list HTML into the
    middle of the attribute string and corrupting the tag it belongs to.
    """
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    return re.sub(r'^- ', '• ', text, flags=re.MULTILINE)


def column_alignment(label: str) -> str:
    """How to align a table column, header included: counts, whose labels
    start with "# ", are centered."""
    return 'center' if label.startswith('# ') else 'left'


def header_span(label: str, help_text: str | None = None) -> str:
    """HTML for a table column header label, with an inline help icon placed
    immediately after the text when ``help_text`` is given.

    Streamlit's own ``help=`` tooltip renders its icon flush with the right
    edge of the container passed to it, which — inside a ``st.columns()``
    cell — is the full column width rather than the (usually narrower) label
    text, making the icon look attached to whichever column happens to sit
    next to it. Rendering the icon inline as part of the same markdown
    string keeps it next to the text it actually describes.

    In a narrow column the label wraps, but "#" stays with the word after it,
    and the icon with the last word. Only the icon of a one-word label can go
    to a line of its own, which beats breaking the word.
    """

    def text(part: str) -> str:
        return (
            "<span style='font-size:0.8rem;font-weight:600;color:#555;"
            f"text-transform:uppercase;letter-spacing:0.04em;'>{part}</span>"
        )

    label = label.replace('# ', '#&nbsp;')
    if not help_text:
        return text(label)
    icon = (
        f'<span title="{esc(_md_to_plain(help_text))}" '
        "style='cursor:help;color:#888;margin-left:0.3rem;"
        "font-size:0.75rem;'>&#9432;</span>"
    )
    start, _, last = label.rpartition(' ')
    if not start:
        return f'{text(label)}<wbr>{icon}'
    return (
        f"{text(start)} <span style='white-space:nowrap;'>{text(last)}{icon}</span>"
    )


# Pop-up helper descriptions for database fields, keyed by model field name.
# Wording follows the data dictionary (assets/data_dictionary.md); update both
# together if a definition changes.
FIELD_HELP = {
    'major_group': (
        'UNIFORMAT II / NISTIR level-1 ID and description (e.g., '
        '"A - Substructure").'
    ),
    'group': ('UNIFORMAT II / NISTIR level-2 ID and description.'),
    'subelement': ('UNIFORMAT II / NISTIR level-4 ID and description.'),
    'comp_detail': (
        'Classification or short description of the component '
        'attachment/connection detailing (e.g., perimeter-fixed vs. '
        'back-braced ceilings).'
    ),
    'material': (
        'General material grouping of the component, if applicable '
        '(e.g., CPVC vs. iron sprinkler pipes).'
    ),
    'size_class': (
        'General size grouping of this component relative to others of the '
        'same type, if applicable (e.g., large gridded area of ceiling tiles '
        'or specific equipment size).'
    ),
    'ds_class': (
        'First-pass classification of whether the observed damage is '
        'consequential:\n'
        '- **No damage** — no change in state was observed from the test.\n'
        '- **Inconsequential** — (aesthetic) damage was observed but is '
        'unlikely to require repair or impact system operation (no action '
        'required).\n'
        '- **Consequential** — damage that may require repair or impact '
        'system operation (observable and requires action).\n'
        '- **Unknown** — a damage state class could not be identified by '
        'the contributor.'
    ),
    'specimen_inspection_sequence': (
        'Which test of this specimen the observation comes from (the ith '
        'test), when a specimen was tested/inspected multiple times.'
    ),
    'loading_protocol': (
        'Name, ID, or general description of the ground motion or loading '
        'protocol used in the test.'
    ),
    'governing_design_standard': (
        'Name of the standard governing the design of the specimen, if applicable.'
    ),
    'design_objective': (
        'Performance level to which the specimen was designed, e.g., code '
        'compliant, common construction practice, low-damage design, or '
        'meeting a certain damage objective under a specific loading '
        'condition.'
    ),
    'ds_rank': (
        'Integer rank ordering this observed damage relative to other damage '
        'observed in the same specimen (1 = first/least severe), as recorded '
        'by the original author in the reference. Blank if not noted in the '
        'reference.'
    ),
    'prior_damage': (
        'Description of any damage noted during a previous test of this '
        'specimen, including if and how the specimen was repaired before '
        'this test. Empty if no prior damage was noted.'
    ),
    'prior_damage_repaired': (
        'TRUE if prior damage was noted and repaired before this test; '
        'FALSE if noted and not repaired; or a general description of the '
        'previous damage that was repaired.'
    ),
    'probability': (
        'Mutually exclusive probability of this damage state, for models '
        'with mutually exclusive damage states. Must be between 0 and 1 '
        'inclusive. Use a probability of 1 for purely sequential damage '
        'states.'
    ),
    'component_specimens': (
        'Number of specimens of this component tested. A specimen is one '
        'physical installation, and can be tested more than once.'
    ),
    'component_observations': (
        'Number of observations of damage recorded for those specimens. One '
        'test can record several, e.g., one for each damage state reached.'
    ),
    'specimen_observations': (
        'Number of observations of damage recorded for this specimen, over all '
        'of its tests.'
    ),
    'model_damage_states': (
        'Number of damage states the fragility model covers. Each has a '
        'fragility curve of its own.'
    ),
    'model_specimens': (
        'Number of specimens whose observations are linked to this fragility '
        'model. 0 means that no experimental data has been linked to it yet.'
    ),
}


_DOI_RE = re.compile(r'^10\.\d{4,9}/\S+$')
_MD_ESCAPE_RE = re.compile(r'([\\\[\]*_`])')


def _md_escape(text: str) -> str:
    """Escape characters that would otherwise be interpreted as markdown."""
    return _MD_ESCAPE_RE.sub(r'\\\1', text)


def _md_link(url: str, text: str | None = None) -> str:
    """Build a safe markdown link. Parens in the target are URL-encoded
    so they don't terminate the link, and the display text is escaped."""
    if text is None:
        text = url
    target = url.replace('(', '%28').replace(')', '%29').replace(' ', '%20')
    return f'[{_md_escape(text)}]({target})'


def doi_url(doi) -> str | None:
    """Return a normalized http(s) URL for a DOI, or None if the value
    doesn't match a recognized DOI or http(s) URL form."""
    if not doi:
        return None
    s = str(doi).strip()
    if _DOI_RE.match(s):
        return f'https://doi.org/{s}'
    if s.startswith(('http://', 'https://')) and ' ' not in s:
        return s
    return None


def doi_link(doi) -> str | None:
    """Return a safe markdown link for a DOI, or None if the value
    doesn't match a recognized DOI or http(s) URL form."""
    url = doi_url(doi)
    return _md_link(url) if url else None


def _format_author(a: dict) -> str:
    family = (a.get('family') or '').strip()
    given = (a.get('given') or '').strip()
    if family and given:
        initials = ''.join(f'{p[0]}.' for p in re.split(r'[\s\-]+', given) if p)
        return f'{family}, {initials}'
    return family or given


def _join_authors(names: list[str]) -> str:
    names = [n for n in names if n]
    if not names:
        return ''
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f'{names[0]} & {names[1]}'
    return ', '.join(names[:-1]) + ', & ' + names[-1]


def build_citation(csl: dict, markdown: bool = True) -> str:
    """Build an APA-ish citation from a CSL-JSON dict, as markdown by
    default or plain text with markdown=False (e.g. for CSV export).
    Returns an empty string if there's nothing useful to render."""
    if not isinstance(csl, dict):
        return ''

    authors = _join_authors([
        _format_author(a) for a in csl.get('author', []) if isinstance(a, dict)
    ])

    year = ''
    dp = (
        csl.get('issued', {}).get('date-parts')
        if isinstance(csl.get('issued'), dict)
        else None
    )
    if dp and isinstance(dp, list) and dp and dp[0]:
        year = str(dp[0][0])

    title = (csl.get('title') or '').strip().replace('\n', ' ')
    venue = (
        csl.get('container-title')
        or csl.get('event-title')
        or csl.get('publisher')
        or csl.get('genre')
        or ''
    ).strip()

    pieces = []
    head = ''
    if authors:
        head = authors
    if year:
        head = f'{head} ({year})' if head else f'({year})'
    if head:
        pieces.append(head + '.')
    if title:
        pieces.append((_md_escape(title) if markdown else title) + '.')
    if venue:
        pieces.append(f'*{_md_escape(venue)}*.' if markdown else f'{venue}.')

    raw_doi = csl.get('DOI') or csl.get('URL') or ''
    doi = doi_link(raw_doi) if markdown else doi_url(raw_doi)
    if doi:
        pieces.append(doi)

    return ' '.join(pieces).strip()


def csv_safe(df: pd.DataFrame) -> pd.DataFrame:
    """Prefix string cells beginning with formula triggers (=, +, -, @,
    tab, CR) with a single quote so Excel won't evaluate them on open."""
    out = df.copy()
    triggers = ('=', '+', '-', '@', '\t', '\r')
    for col in out.select_dtypes(include=['object', 'str']).columns:
        out[col] = out[col].map(
            lambda v: "'" + v if isinstance(v, str) and v and v[0] in triggers else v
        )
    return out
