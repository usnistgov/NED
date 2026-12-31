import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import streamlit as st

# ui/ modules import each other with flat names (`from db import ...`,
# `import auth`), so ui/ itself — not ui/tests — needs to be on sys.path for
# those imports to resolve, same as when `streamlit run app.py` is launched
# from inside ui/.
_UI_DIR = Path(__file__).resolve().parent.parent
if str(_UI_DIR) not in sys.path:
    sys.path.insert(0, str(_UI_DIR))

# The Django project that owns the schema, and the records the UI tests run on.
_NED_DIR = _UI_DIR.parent
_TEST_DATA_DIR = Path(__file__).resolve().parent / 'data'


def _manage(db_path: Path, *args: str) -> None:
    """Run a manage.py command on the database at db_path.

    A separate process, so that Django and its settings are never loaded into
    the one the UI tests run in.
    """
    result = subprocess.run(
        [sys.executable, 'manage.py', *args],
        cwd=_NED_DIR,
        env={**os.environ, 'NED_DATABASE_PATH': str(db_path)},
        capture_output=True,
        encoding='utf-8',
        errors='replace',
        check=False,
    )
    if result.returncode:
        pytest.fail(
            f'manage.py {args[0]} failed while building the test database:\n'
            f'{result.stdout}\n{result.stderr}',
            pytrace=False,
        )


@pytest.fixture(scope='session')
def _template_db_path(tmp_path_factory) -> Path:
    """The test database, built once per session by migrate and ingest.

    The tables are therefore the ones the app queries in production, and every
    record in ui/tests/data/ has passed the same validation as resources/data/.

    The records are few, and cover the shapes that ui/db.py's queries and
    post-processing rely on:

    - two major groups, and two groups within one of them, so that
      get_major_groups and get_groups have something to filter;
    - B2011, a component wired through to a fragility curve: experiment
      Smith-2020|S1|1|01 informs fragility model Smith-2020|M1 (both bridge
      tables). A second experiment on it, Smith-2020|S3|1|01, is not linked to
      the model, so there is an "available but unused" one to query for;
    - B2012, a component with 1 specimen, 2 tests of it and 3 observations, so
      that a count of the wrong record gives a different number;
    - D4011, a component with 2 specimens, 3 observations and 2 fragility
      models. The components query LEFT JOINs observations and models in one
      statement, so SQLite forms their cross-product (6 rows) and only
      COUNT(DISTINCT ...) turns it back. A component with 1 of each cannot show
      this, since 1 x 1 = 1. One model is linked to 2 observations of the same
      specimen, and the other to none;
    - B3011, a component with no experiments and no fragility models;
    - a reference with a URL in place of a DOI (Jones-2021).

    The derived ids are not stored in the files: an experiment's is
    '{program}|{specimen}|{test}|{observation}', from the four labels.
    """
    path = tmp_path_factory.mktemp('test_db') / 'template.sqlite3'
    _manage(path, 'migrate')
    _manage(path, 'ingest', '--data_dir', str(_TEST_DATA_DIR))
    return path


@pytest.fixture
def fixture_db_path(tmp_path, _template_db_path) -> str:
    """The path of a test database that belongs to one test.

    A copy of the session's template, so a test can write to it."""
    return str(shutil.copy(_template_db_path, tmp_path / 'test.sqlite3'))


@pytest.fixture
def db_module(fixture_db_path, monkeypatch):
    """The ui/db.py module, pointed at the test DB.

    db.py's query functions are wrapped in @st.cache_data, which caches by
    function+args only (not by _DB_PATH), so without clearing the cache here
    a query made in an earlier test against a different test DB would
    leak into this one. st.cache_data.clear() clears every @st.cache_data
    function process-wide, not just db.py's, but that's fine in a test
    process with no other cached state.
    """
    import db as db_module_

    monkeypatch.setattr(db_module_, '_DB_PATH', fixture_db_path)
    st.cache_data.clear()
    yield db_module_
    st.cache_data.clear()
