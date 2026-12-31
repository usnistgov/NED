"""The parts of views/record_table.py that need no running app. The table itself is
covered by test_navigation.py."""

import pandas as pd
import pytest

from views.experiments_table import specimen_count
from views.record_table import (
    Field,
    RecordType,
    as_text,
    count_records,
    matches,
    sorted_index,
)

_SPECIMENS = RecordType('specimen', 'specimens', (), '')


@pytest.mark.parametrize(
    ('n', 'total', 'expected'),
    [
        (1, 1, '1 specimen'),
        (3, 3, '3 specimens'),
        (1, 3, '1 of 3 specimens'),
        (0, 3, '0 of 3 specimens'),
        (1200, 2400, '1,200 of 2,400 specimens'),
    ],
)
def test_count_records(n, total, expected):
    assert count_records(_SPECIMENS, n, total) == expected


@pytest.mark.parametrize(
    ('specimen_ids', 'expected'),
    [
        (['Smith-2020|S1'] * 3, ' from 1 specimen'),
        # Papers reuse names, so S1 is counted for each of them.
        (['Smith-2020|S1', 'Smith-2020|S1', 'Lee-2022|S1'], ' from 2 specimens'),
        ([], ' from 0 specimens'),
    ],
)
def test_specimen_count(specimen_ids, expected):
    assert specimen_count(pd.DataFrame({'Specimen ID': specimen_ids})) == expected


def test_as_text_shows_whole_numbers_without_a_decimal_point():
    """A rank is read as a float when some observations have none."""
    df = pd.DataFrame({'DS Rank': [1, None, 2.5], 'Notes': ['a', '', None]})
    text = as_text(df, (Field('DS Rank'), Field('Notes')))
    assert text['DS Rank'].tolist() == ['1', '—', '2.5']
    assert text['Notes'].tolist() == ['a', '—', '—']


@pytest.mark.parametrize(
    ('setting', 'expected'),
    [
        (['Steel'], [True, False, False, False]),
        (['Steel', '—'], [True, False, False, True]),
        ('wood', [False, True, False, False]),
        # Every word, in any order, with "_" and "|" read as spaces.
        ('a wall lee', [False, False, True, False]),
        ('wall_a', [False, False, True, False]),
        ('100% (', [False, False, False, False]),
    ],
)
def test_matches_text(setting, expected):
    values = pd.Series(['Steel', 'Wood frame', 'Lee-2022|Wall_A', '—'])
    assert matches(values, setting).tolist() == expected


@pytest.mark.parametrize(
    ('setting', 'expected'),
    [
        ((0.0, None), [True, True, True, False]),
        ((None, 0.0), [True, False, False, False]),
        ((0.02, 0.5), [False, True, True, False]),
    ],
)
def test_matches_numbers(setting, expected):
    """The bounds count as within, 0 is a bound too, and blanks are left out."""
    values = pd.Series(['0', '0.02', '0.5', '—'])
    assert matches(values, setting).tolist() == expected


@pytest.mark.parametrize(
    ('values', 'expected'),
    [
        (['10', '9', '—', '0.5'], ['0.5', '9', '10']),
        (['S10', 's9', '—', 'S1'], ['S1', 's9', 'S10']),
        (['B 2', '10', '—', 'a'], ['10', 'a', 'B 2']),
    ],
)
def test_sorted_index_puts_blanks_last_either_way(values, expected):
    series = pd.Series(values)
    assert series[sorted_index(series)].tolist() == [*expected, '—']
    assert series[sorted_index(series, ascending=False)].tolist() == [
        *reversed(expected),
        '—',
    ]


def test_sorted_index_keeps_the_order_of_equal_values():
    series = pd.Series(['b', 'a', 'b', 'a'])
    assert sorted_index(series) == [1, 3, 0, 2]
    assert sorted_index(series, ascending=False) == [0, 2, 1, 3]
