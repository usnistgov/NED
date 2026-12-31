"""Smoke tests for the native st.navigation router in app.py.

These run against the small test database that ``conftest.py`` builds
(the ``fixture_db_path`` fixture), so they need no ``db.sqlite3`` and run
as part of the standard suite and in CI:

    python -m pytest ui/tests -q

``streamlit.testing.v1.AppTest`` has two hard limitations that shape what's
covered here rather than what's ideal:

- It has no browser history model at all, so it cannot simulate real
  Back/Forward button presses. That must be verified manually or with a
  browser-driven tool (e.g. Playwright) against a running app instead — see
  the handoff for how that was done for this change.
- It can't simulate clicking an ``st.page_link`` (it isn't a
  simulate-able widget the way ``st.button`` is), and switching pages
  reliably a second time within one ``AppTest`` instance was unreliable in
  practice. Each test below therefore drives at most one navigation, and the
  page_link-based View/Back controls are checked structurally (their target
  page) rather than by simulating a click.
- For the same reason it can't cover ``utils.follow_browser_url``, which
  keeps the app in step with the address bar on Back and Forward.
- The top nav bar is Streamlit's own chrome rather than widgets, so it can
  be neither clicked nor enumerated; only the routing behind it (which page
  is the default) is covered here.

The test database is deliberately tiny: one fragility model wired to one
component through the component bridge, and experiments on that same
component. The assertions below therefore check *which* records a page
resolved to and that the page rendered, never how many rows a table drew —
the ``_pick_*`` helpers query for the relationships rather than hardcoding
ids, so growing the seed data doesn't rot these tests.
"""

import html
import re
import sqlite3
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

_UI_DIR = Path(__file__).resolve().parent.parent
_APP_PATH = _UI_DIR / 'app.py'

# AppTest's default 3s script timeout is generous locally but tight on a cold
# CI runner, where the first run pays for importing plotly and Streamlit's
# script-runner machinery.
_RUN_TIMEOUT = 30


@pytest.fixture
def app_db(fixture_db_path, monkeypatch):
    """Point app.py's database access at the conftest test DB.

    ``ui/db.py`` resolves ``_DB_PATH`` once at import time and ``AppTest``
    execs app.py inside this same process, so the already-imported ``db``
    module is what the app ends up querying — patch the module attribute,
    and ``DB_PATH`` as well to cover the case where ``db`` hasn't been
    imported yet. Cached results are cleared on both sides for the same
    reason ``conftest.db_module`` clears them: @st.cache_data keys on
    function+args only, not on ``_DB_PATH``, so a query answered against an
    earlier test's database would otherwise leak into this one.

    Also runs from ``ui/``, because the About NED and sign-in views load
    their logo by the relative path ``assets/logo.png`` — the same working
    directory ``streamlit run app.py`` is launched from. Without this the
    app raises MediaFileStorageError when the suite is invoked from the repo
    root, as CI does.
    """
    monkeypatch.chdir(_UI_DIR)
    monkeypatch.setenv('DB_PATH', fixture_db_path)
    monkeypatch.setenv('AUTH_ENABLED', 'false')

    import db

    monkeypatch.setattr(db, '_DB_PATH', fixture_db_path)
    st.cache_data.clear()
    yield fixture_db_path
    st.cache_data.clear()


def _pick_fragility_model_with_component(db_path: str) -> tuple[str, str]:
    """A (fragility_model_id, component_id) pair from the test database,
    rather than hardcoded ids, so the test doesn't rot as the seed data
    changes. The records in ``ui/tests/data/`` include such a pair, so a
    missing one is broken test data, not a reason to skip."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute("""
            SELECT fm.fragility_model_id, c.id
            FROM ned_app_componentfragilitymodelbridge b
            JOIN ned_app_fragilitymodel fm
                ON fm.fragility_model_id = b.fragility_model_id
            JOIN ned_app_component c ON c.component_id = b.component_id
            ORDER BY fm.fragility_model_id
            LIMIT 1
        """).fetchone()
    finally:
        conn.close()
    assert row is not None, (
        'test database has no fragility model linked to a component'
    )
    return row


def _pick_experiment_with_component() -> tuple[str, str]:
    """An (observation_id, component id) pair from the test database.

    The component is a specimen field, so this reads it through
    ``db._connect()`` and the flat observation view, as the app does. Needs
    the ``app_db`` fixture, which points ``db`` at the test database."""
    import db

    conn = db._connect()
    try:
        row = conn.execute("""
            SELECT e.observation_id, c.id
            FROM ned_app_observation_flat e
            JOIN ned_app_component c ON c.component_id = e.component_id
            ORDER BY e.observation_id
            LIMIT 1
        """).fetchone()
    finally:
        conn.close()
    assert row is not None, 'test database has no experiment linked to a component'
    return row


def _run(**query_params) -> AppTest:
    """Run the app once at the root URL with the given query params."""
    at = AppTest.from_file(str(_APP_PATH))
    for name, value in query_params.items():
        at.query_params[name] = value
    at.run(timeout=_RUN_TIMEOUT)
    assert not at.exception
    return at


def _listed(at: AppTest) -> list[str]:
    """The ids of the components in the component list."""
    prefix = 'components_open_'
    return [
        b.key.removeprefix(prefix)
        for b in at.button
        if b.key and b.key.startswith(prefix)
    ]


def _record_buttons(at: AppTest) -> dict[str, str]:
    """The buttons that choose which records are shown, by label: 'shown',
    'off' for a kind the component has none of, or ''."""
    return {
        b.label: 'off'
        if b.disabled
        else 'shown'
        if b.proto.type == 'primary'
        else ''
        for b in at.button
        if b.key and b.key.startswith('components_show_')
    }


def _downloads(at: AppTest) -> list[str]:
    """The labels of the CSV downloads. Each table has one of its own, so
    these say which tables are shown."""
    return [d.label for d in at.get('download_button')]


def test_default_page_is_the_component_database(app_db):
    """The top nav bar is Streamlit's own chrome rather than widgets, so
    AppTest can neither click it nor enumerate it (``AppTest.switch_page``
    only drives file-based ``pages/*.py``). What is checkable is the routing
    decision behind it: the component database is registered as the default
    page, so a bare URL — and a click on the header logo, which Streamlit
    always routes to the default page — lands there."""
    at = _run()
    assert any(
        '<h1>Nonstructural Element Database</h1>' in m.value for m in at.markdown
    )
    assert any('Pick a component above' in i.value for i in at.info)
    assert _record_buttons(at) == {}


def test_picking_a_component_shows_its_specimens_on_the_same_page(app_db):
    """The pick goes into the URL, so that it can be shared and Back works."""
    at = _run()
    at.button(key='components_open_B2012').click().run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.query_params == {'component': ['B2012'], 'show': ['specimens']}
    assert any(
        '<h1>Nonstructural Element Database</h1>' in m.value for m in at.markdown
    )
    assert any(m.value.startswith('### B2012') for m in at.markdown)
    assert _downloads(at) == ['Download Specimens as CSV']


@pytest.mark.parametrize(
    ('show', 'label', 'download'),
    [
        ('specimens', 'Specimens', 'Download Specimens as CSV'),
        ('observations', 'Observations', 'Download Experiments as CSV'),
        ('fragility-models', 'Fragility Models', 'Download Fragilities as CSV'),
    ],
)
def test_buttons_choose_which_table_is_shown(app_db, show, label, download):
    # Start from another view, so that the click always has to change it.
    start = 'specimens' if show != 'specimens' else 'observations'
    at = _run(component='D4011', show=start)
    at.button(key=f'components_show_{show}').click().run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.query_params == {'component': ['D4011'], 'show': [show]}
    assert _record_buttons(at) == {
        name: 'shown' if name == label else ''
        for name in ('Specimens', 'Observations', 'Fragility Models')
    }
    assert _downloads(at) == [download]


@pytest.mark.parametrize(
    ('show', 'expected', 'first_cell'),
    [
        (
            'observations',
            [
                'Reference | Specimen ID',
                'Component Detail',
                'Component Description',
                'EDP Metric',
                'EDP Value',
                'DS Class',
                'Notes',
            ],
            'Lee-2022|<wbr>S1',
        ),
        (
            'fragility-models',
            [
                'Fragility Model ID',
                'Component Detail',
                'Component Description',
                '#\xa0Damage States',
                '#\xa0Specimens',
            ],
            'Lee-2022|M1',
        ),
    ],
)
def test_table_columns(app_db, show, expected, first_cell):
    at = _run(component='D4011', show=show)
    headers = [
        html.unescape(re.sub(r'<[^>]+>', '', m.value)).rstrip('ⓘ')
        for m in at.markdown
        if 'text-transform:uppercase' in m.value
    ]
    # The component list's own headers come first.
    assert headers[7:] == expected
    assert any(f'>{first_cell}</span>' in m.value for m in at.markdown)


def test_chosen_records_stay_for_the_next_component(app_db):
    """Unless it has none of that kind: B2012 has no fragility models."""
    at = _run(component='D4011', show='fragility-models')
    at.button(key='components_open_B2011').click().run(timeout=_RUN_TIMEOUT)
    assert _record_buttons(at)['Fragility Models'] == 'shown'

    at.button(key='components_open_B2012').click().run(timeout=_RUN_TIMEOUT)
    assert not at.exception
    assert _record_buttons(at) == {
        'Specimens': 'shown',
        'Observations': '',
        'Fragility Models': 'off',
    }


def test_component_without_records_says_so(app_db):
    at = _run(component='B3011')
    assert set(_record_buttons(at).values()) == {'off'}
    assert any('no records' in i.value for i in at.info)
    assert _downloads(at) == []


def test_list_has_every_component(app_db):
    """Also B3011, which has no records at all."""
    at = _run()
    assert _listed(at) == ['B2011', 'B2012', 'B3011', 'D4011']
    assert any('Showing 4 of 4 components' in c.value for c in at.caption)


def test_filtering_the_list_keeps_the_open_component(app_db):
    """A search that leaves the open component out of the list must neither
    close it nor open another one in its place."""
    at = _run(component='B2012')
    at.text_input(key='components_search').set_value('sprinkler')
    at.run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert _listed(at) == ['D4011']
    assert at.query_params['component'] == ['B2012']
    assert any(m.value.startswith('### B2012') for m in at.markdown)
    assert any('leave this component out' in c.value for c in at.caption)


def test_filters_follow_the_url_when_it_changes(app_db):
    """Back and Forward change the URL while the page stays open. The filters
    have to follow it, not write their old values over it."""
    at = _run(component='B2012', search='sprinkler')
    assert at.text_input(key='components_search').value == 'sprinkler'

    del at.query_params['search']
    at.run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.text_input(key='components_search').value == ''
    assert 'search' not in at.query_params
    assert _listed(at) == ['B2011', 'B2012', 'B3011', 'D4011']


def test_unknown_component_is_reported(app_db):
    at = _run(component='nope')
    assert [w.value for w in at.warning] == ["Component 'nope' not found."]


def test_table_filters_survive_a_look_at_another_table(app_db):
    at = _run(component='B2012', show='observations')
    at.selectbox(key='B2012_ds_filter').set_value('Consequential')
    at.run(timeout=_RUN_TIMEOUT)
    at.button(key='components_show_specimens').click().run(timeout=_RUN_TIMEOUT)
    at.button(key='components_show_observations').click().run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.selectbox(key='B2012_ds_filter').value == 'Consequential'
    assert '**1 observation from 1 specimen**' in [m.value for m in at.markdown]


def test_page_number_belongs_to_one_component(app_db, monkeypatch):
    """Components open on the same page, so a page number chosen for one must
    not carry over to the next."""
    from views import pagination

    monkeypatch.setattr(pagination, 'PAGE_SIZE', 1)
    at = _run(component='B2012', show='observations')
    at.number_input(key='B2012_exp_page').set_value(3).run(timeout=_RUN_TIMEOUT)
    assert any('Showing observations 3–3 of 3' in c.value for c in at.caption)

    at.button(key='components_open_D4011').click().run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.number_input(key='D4011_exp_page').value == 1


@pytest.mark.parametrize(
    ('left', 'expected'),
    [
        ({}, {'show': 'observations', 'component': 'B2012'}),
        (
            {
                'components_filters': {'search': 'wall'},
                'components_show': 'fragility-models',
            },
            {'search': 'wall', 'show': 'fragility-models', 'component': 'B2012'},
        ),
    ],
)
def test_link_back_opens_the_component_as_the_user_left_it(
    monkeypatch, left, expected
):
    from views import components

    monkeypatch.setattr(components.st, 'session_state', left)
    assert components.link_back_params('B2012', show='observations') == expected


def test_fragility_model_only_deep_link_backfills_component(app_db):
    """A `?fragility_model=` URL with no `component` must still resolve a
    real, non-empty component id before the link back draws."""
    fragility_model_id, expected_component = _pick_fragility_model_with_component(
        app_db
    )
    at = AppTest.from_file(str(_APP_PATH))
    at.query_params['fragility_model'] = fragility_model_id
    at.run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.session_state['selected_component_id'] == expected_component
    assert at.query_params.get('component') == [expected_component]
    assert any('Fragility Model View' in m.value for m in at.markdown)


def test_experiment_only_deep_link_backfills_component(app_db):
    """Same backfill, via the experiment -> component bridge instead of the
    fragility-model one."""
    experiment_id, expected_component = _pick_experiment_with_component()
    at = AppTest.from_file(str(_APP_PATH))
    at.query_params['experiment'] = experiment_id
    at.run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.session_state['selected_component_id'] == expected_component
    assert at.query_params.get('component') == [expected_component]
    assert any('Experiment View' in m.value for m in at.markdown)


def test_component_deep_link_opens_it_on_the_default_page(app_db):
    """A `?component=` URL with no page path needs no redirect: the default
    page opens that component itself."""
    _, component_id = _pick_experiment_with_component()
    at = _run(component=component_id)
    assert any(
        '<h1>Nonstructural Element Database</h1>' in m.value for m in at.markdown
    )
    assert any(m.value.startswith(f'### {component_id}') for m in at.markdown)


@pytest.mark.parametrize(
    ('ds_class', 'expected'),
    [
        ('All DS Classes', '**3 observations from 1 specimen**'),
        ('Consequential', '**1 observation from 1 specimen**'),
    ],
)
def test_component_page_says_how_many_specimens_were_tested(
    app_db, ds_class, expected
):
    """B2012's three observations are of one specimen, tested twice. The count
    is of the rows the filters leave, not of every row."""
    at = _run(component='B2012', show='observations')
    at.selectbox(key='B2012_ds_filter').set_value(ds_class).run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert expected in [m.value for m in at.markdown]


def test_legacy_redirect_fires_once_per_session(app_db):
    """A bare `?fragility_model=`/`?experiment=` URL with no page path
    resolves to the default page, which should forward to the matching detail
    page exactly once per session — not on every rerun that happens to land
    back on the default page with a leftover deep-link param still in the
    URL."""
    fragility_model_id, _ = _pick_fragility_model_with_component(app_db)
    at = AppTest.from_file(str(_APP_PATH))
    at.query_params['fragility_model'] = fragility_model_id
    at.run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert at.session_state['_legacy_redirect_done']
    assert any('Fragility Model View' in m.value for m in at.markdown)

    # A later rerun in the same AppTest session (same session_state) with a
    # *different* deep-link param present must not redirect again -- it
    # should stay on the (AppTest always re-renders the default) page
    # instead of jumping to the new target.
    #
    # This has to be a *real* experiment id: the experiment view bails out
    # at its "not found" warning before drawing its header, so a bogus id
    # would make the assertion below hold whether or not the guard works.
    experiment_id, _ = _pick_experiment_with_component()
    at.query_params.clear()
    at.query_params['experiment'] = experiment_id
    at.run(timeout=_RUN_TIMEOUT)

    assert not at.exception
    assert not any('Experiment View' in m.value for m in at.markdown)
    assert not any('Fragility Model View' in m.value for m in at.markdown)
