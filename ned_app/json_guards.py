"""
JSON-level guards on a data directory (resources/data/ by default).

Derived ids are not stored in the JSON, and every child file stores its
parent's derived id, so these checks catch an id that can't be built, a
case-only duplicate and a dangling parent before ingest does. They also hold
the one rule that spans rows, which ingest runs too: every test of a specimen
with several tests has a test_order. Separate guards report unused rows and EDP values too large
for their unit.
"""

import json
import os

from django.core.exceptions import ValidationError

from ned_app.models import derive_reference_id
from ned_app.validators import validate_label


def _facility_id(record):
    """A facility's label is its id, so unlike the joined ids it must be text."""
    if not isinstance(record['label'], str):
        raise TypeError(f'label {record["label"]!r} is not text')
    return record['label']


# How each file's derived id is rebuilt from a record, as ingest derives it
# for its lookup.
DERIVE_ID = {
    'reference': lambda r: derive_reference_id(
        r.get('reference_label', '') or '', r['csl_data']
    ),
    'facility': _facility_id,
    'program': lambda r: r.get('label') or r['reference'],
    'specimen': lambda r: f'{r["program"]}|{r["label"]}',
    'test': lambda r: f'{r["specimen"]}|{r["label"]}',
    'observation': lambda r: f'{r["test"]}|{r["label"]}',
}

# (file, foreign-key key, parent file, nullable)
PARENT_CHECKS = [
    ('program', 'reference', 'reference', False),
    ('specimen', 'program', 'program', False),
    ('specimen', 'facility', 'facility', False),
    ('specimen', 'reference', 'reference', True),
    ('specimen', 'component', 'component', False),
    ('test', 'specimen', 'specimen', False),
    ('observation', 'test', 'test', False),
    # Ingest's lookups are case-sensitive, so a bridge row must match an
    # observation_id exactly.
    ('observation_fragility_model_bridge', 'observation', 'observation', False),
]


def derived_id_problems(records, derive):
    """
    Check that every record's derived id can be derived and is unique.

    Uniqueness ignores case, as the Lower(...) constraints do.

    Args:
        records (list[dict]): Records from one JSON file.
        derive (callable): Builds a record's derived id.

    Returns:
        list[str]: One line per problem; empty when the records are clean.
    """
    seen = {}
    problems = []
    for index, record in enumerate(records):
        try:
            derived = derive(record)
        except (KeyError, IndexError, TypeError) as exc:
            problems.append(f'record {index}: id cannot be derived ({exc!r})')
            continue
        if derived.lower() in seen:
            problems.append(
                f'{derived}: duplicates {seen[derived.lower()]} (ignoring case)'
            )
        else:
            seen[derived.lower()] = derived
    return problems


def label_problems(records, allow_blank=False):
    """
    Check that every label passes validate_label.

    Args:
        records (list[dict]): Records from one JSON file.
        allow_blank (bool): Skip blank labels (a program's label is optional).

    Returns:
        list[str]: One line per problem; empty when the records are clean.
    """
    problems = []
    for index, record in enumerate(records):
        label = record.get('label', '')
        if allow_blank and not label:
            continue
        if not isinstance(label, str):
            problems.append(f'record {index}: label {label!r} is not text')
            continue
        try:
            validate_label(label)
        except ValidationError as exc:
            problems.append(f'record {index}: label {label!r}: {exc.messages[0]}')
    return problems


def parent_problems(records, field, parent_ids, nullable=False):
    """
    Check that every record's parent string matches a parent id exactly.

    Foreign-key lookups are exact, so a parent that differs only in case does
    not resolve, even though uniqueness ignores case.

    Args:
        records (list[dict]): Records from one JSON file.
        field (str): The foreign-key key in each record.
        parent_ids (set[str]): Every id in the parent file.
        nullable (bool): Allow a null parent (an optional foreign key).

    Returns:
        list[str]: One line per problem; empty when the records are clean.
    """
    problems = []
    for index, record in enumerate(records):
        value = record.get(field)
        if value is None and nullable:
            continue
        if value not in parent_ids:
            problems.append(f'record {index}: {field} {value!r} does not resolve')
    return problems


def missing_order_problems(records):
    """
    Check that every test of a specimen with several tests has a test_order.

    The order decides whether earlier damage was present. A specimen tested
    once may leave it blank (the paper may not number its tests, and NED may
    hold only some of them), but several tests of one specimen happened in
    some order. Duplicate orders are left to the unique constraint.

    Args:
        records (list[dict]): Records from test.json.

    Returns:
        list[str]: One line per specimen with a missing order; empty when the
            records are clean.
    """
    tests = {}
    for record in records:
        specimen = record.get('specimen')
        # parent_problems reports a test without a specimen.
        if specimen is not None:
            tests.setdefault(specimen, []).append(record)
    problems = []
    for specimen, group in tests.items():
        missing = [r.get('label') for r in group if r.get('test_order') is None]
        if len(group) > 1 and missing:
            labels = ', '.join(repr(label) for label in missing)
            problems.append(
                f'{specimen}: has {len(group)} tests, so each needs a '
                f'test_order; missing on {labels}'
            )
    return problems


def derivable_ids(records, derive):
    """
    Return the ids derivable from the records, skipping any that can't be.

    Args:
        records (list[dict]): Records from one JSON file.
        derive (callable): Builds a record's derived id.

    Returns:
        set[str]: The derived ids.
    """
    ids = set()
    for record in records:
        try:
            ids.add(derive(record))
        except (KeyError, IndexError, TypeError):
            continue
    return ids


def _load(path, name):
    file_path = os.path.join(path, f'{name}.json')
    # A missing file holds no records, as for ingest and the importers.
    if not os.path.exists(file_path):
        return []
    with open(file_path, 'r', encoding='utf-8') as f:
        # Ignore the _comment key, and skip a record that is only a comment
        # (a note), as ingest does.
        records = [
            {k: v for k, v in r.items() if k != '_comment'} for r in json.load(f)
        ]
    return [r for r in records if r]


def check_data_dir(path):
    """
    Run the derived-id, label, parent and test-order checks on a data directory.

    Covers the reference ids and the facility, program, specimen, test and
    observation files, the observation bridge's observation ids, and the
    test_order of every specimen with several tests.

    Args:
        path (str): The directory holding the JSON files.

    Returns:
        list[str]: One line per problem, prefixed with its file; empty when
            the directory is clean.
    """
    names = {check[0] for check in PARENT_CHECKS} | set(DERIVE_ID) | {'component'}
    records = {name: _load(path, name) for name in names}
    ids = {
        name: derivable_ids(records[name], derive)
        for name, derive in DERIVE_ID.items()
    }
    ids['component'] = {r['component_id'] for r in records['component']}

    problems = []
    for name, derive in DERIVE_ID.items():
        problems += [
            f'{name}.json: {p}' for p in derived_id_problems(records[name], derive)
        ]
    # Specimen, test and observation labels are required; a program's label
    # is optional.
    for name in ('facility', 'specimen', 'test', 'observation'):
        problems += [f'{name}.json: {p}' for p in label_problems(records[name])]
    problems += [
        f'program.json: {p}'
        for p in label_problems(records['program'], allow_blank=True)
    ]
    for name, field, parent, nullable in PARENT_CHECKS:
        problems += [
            f'{name}.json: {p}'
            for p in parent_problems(records[name], field, ids[parent], nullable)
        ]
    problems += [f'test.json: {p}' for p in missing_order_problems(records['test'])]
    return problems


# (file, child file, the child's foreign-key key)
CHILD_CHECKS = [
    ('facility', 'specimen', 'facility'),
    ('program', 'specimen', 'program'),
    ('specimen', 'test', 'specimen'),
]


def orphan_problems(path):
    """
    Report facilities and programs with no specimen, and specimens with no test.

    Kept out of check_data_dir, which also runs on data sets that hold unused
    rows on purpose (the rename_identity tests, import_observation --dry_run).
    A reference with no program is allowed (a fragility-only reference).

    Args:
        path (str): The directory holding the JSON files.

    Returns:
        list[str]: One line per orphan, prefixed with its file; empty when
            the directory has none.
    """
    names = {name for check in CHILD_CHECKS for name in check[:2]}
    records = {name: _load(path, name) for name in names}
    problems = []
    for name, child, field in CHILD_CHECKS:
        # Matched exactly, as parent_problems resolves parents.
        used = {r.get(field) for r in records[child]}
        for index, record in enumerate(records[name]):
            try:
                derived = DERIVE_ID[name](record)
            except (KeyError, IndexError, TypeError):
                # derived_id_problems reports it.
                continue
            if derived not in used:
                problems.append(
                    f'{name}.json: record {index}: {derived} has no {child}'
                )
    return problems


# Largest plausible value per EDP unit; the largest genuine Ratio is 0.16
# (FEMA P-58 B2023.051-053). To exceed a bound, verify the value against its
# source, then raise the bound with a comment naming the record.
EDP_UPPER_BOUNDS = {'Ratio': 0.20}


def edp_bound_problems(path):
    """
    Report fragility medians and observation EDP values above their unit's bound.

    A curve takes its unit from its fragility model's edp_unit. An observation
    is checked on edp_value against edp_unit and on alt_edp_value against
    alt_edp_unit. Kept out of check_data_dir, as orphan_problems is: it judges
    the values, not the structure.

    Args:
        path (str): The directory holding the JSON files.

    Returns:
        list[str]: One line per value above its bound, prefixed with its file;
            empty when every value is within bounds.
    """
    units = {}
    for record in _load(path, 'fragility_model'):
        try:
            units[f'{record["reference"]}|{record["model_id"]}'] = record['edp_unit']
        except KeyError:
            # Ingest rejects a model without these keys.
            continue

    problems = []
    for index, curve in enumerate(_load(path, 'fragility_curve')):
        model = curve.get('fragility_model')
        unit = units.get(model)
        bound = EDP_UPPER_BOUNDS.get(unit)
        median = curve.get('median')
        if bound is not None and median is not None and median > bound:
            problems.append(
                f'fragility_curve.json: record {index}: {model} DS'
                f'{curve.get("ds_rank")} median {median} is above the {unit} '
                f'bound {bound}'
            )

    for index, observation in enumerate(_load(path, 'observation')):
        try:
            name = f'record {index}: {DERIVE_ID["observation"](observation)}'
        except (KeyError, IndexError, TypeError):
            # derived_id_problems reports it.
            name = f'record {index}'
        for unit_key, value_key in (
            ('edp_unit', 'edp_value'),
            ('alt_edp_unit', 'alt_edp_value'),
        ):
            unit = observation.get(unit_key)
            bound = EDP_UPPER_BOUNDS.get(unit)
            value = observation.get(value_key)
            if bound is not None and value is not None and value > bound:
                problems.append(
                    f'observation.json: {name}: {value_key} {value} is above '
                    f'the {unit} bound {bound}'
                )
    return problems
