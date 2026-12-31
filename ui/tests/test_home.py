import re
import sqlite3
from pathlib import Path

import views.home


def test_about_page_names_every_table(fixture_db_path):
    """The About page describes the database by hand, so a table added or
    renamed by a migration has to be added or renamed there too."""
    conn = sqlite3.connect(fixture_db_path)
    try:
        rows = conn.execute(
            'SELECT name FROM sqlite_master '
            "WHERE type = 'table' AND name LIKE 'ned_app_%'"
        ).fetchall()
    finally:
        conn.close()
    tables = {name.removeprefix('ned_app_') for (name,) in rows}

    # Tables are named in bold (core tables) or as code (bridge tables).
    page = Path(views.home.__file__).read_text(encoding='utf-8')
    named = {
        (bold or code).lower()
        for bold, code in re.findall(r'\| \*\*(\w+)\*\* \||`(\w+Bridge)`', page)
    }
    assert named == tables
