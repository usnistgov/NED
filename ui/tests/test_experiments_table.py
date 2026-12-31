import pandas as pd
import pytest

from views.experiments_table import observation_summary


@pytest.mark.parametrize(
    ('specimen_ids', 'expected'),
    [
        (['Smith-2020|S1'], '1 observation from 1 specimen'),
        (['Smith-2020|S1'] * 3, '3 observations from 1 specimen'),
        (
            ['Smith-2020|S1', 'Smith-2020|S1', 'Lee-2022|S1'],
            '3 observations from 2 specimens',
        ),
        (
            [f'Smith-2020|S{i}' for i in range(1200)],
            '1,200 observations from 1,200 specimens',
        ),
    ],
)
def test_observation_summary(specimen_ids, expected):
    assert (
        observation_summary(pd.DataFrame({'specimen_id': specimen_ids})) == expected
    )
