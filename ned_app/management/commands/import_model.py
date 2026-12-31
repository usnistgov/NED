from django.core.management.base import BaseCommand, CommandError

from ned_app.management.import_utils import (
    build_pk_set,
    coerce_value,
    find_unknown_columns,
    load_json,
    looks_semicolon_delimited,
    read_csv,
    write_json,
)
from ned_app.serialization.serializer import (
    ObservationFragilityModelBridgeSerializer,
    ReferenceSerializer,
)

_MODEL_CONFIG = {
    'Reference': {
        'json_file': 'reference.json',
        # No dedupe: reference_id is derived (not a stored field), and the
        # importer is a pure converter. Duplicate and collision detection live at
        # ingest and in the data-integrity tests.
        'serializer': ReferenceSerializer,
    },
    # Observations are imported with import_observation, which splits one
    # flat CSV across the hierarchy's files.
    'ObservationFragilityModelBridge': {
        'json_file': 'observation_fragility_model_bridge.json',
        'pk_fields': ['observation', 'fragility_model'],
        'serializer': ObservationFragilityModelBridgeSerializer,
    },
}

# Models that another command imports.
_OTHER_IMPORTERS = {
    **dict.fromkeys(
        ('Facility', 'Program', 'Specimen', 'Test', 'Observation'),
        'import_observation',
    ),
    **dict.fromkeys(
        ('FragilityModel', 'FragilityCurve', 'ComponentFragilityModelBridge'),
        'import_fragility',
    ),
}

_CSL_COLUMNS = {
    'csl_type',
    'csl_title',
    'csl_year',
    'csl_authors',
    'csl_doi',
    'csl_url',
    'csl_journal',
    'csl_volume',
    'csl_issue',
    'csl_page',
    'csl_publisher',
}

_CSL_OPTIONAL_MAP = {
    'csl_doi': 'DOI',
    'csl_url': 'URL',
    'csl_journal': 'container-title',
    'csl_volume': 'volume',
    'csl_issue': 'issue',
    'csl_page': 'page',
    'csl_publisher': 'publisher',
}


def _parse_authors(authors_str):
    """
    Parse a semicolon-delimited author string into CSL author objects.

    Args:
        authors_str (str): Authors separated by ';', each optionally
            'Family, Given'.

    Returns:
        list[dict]: CSL-JSON author entries.
    """
    authors = []
    for part in authors_str.split(';'):
        part = part.strip()
        if not part:
            continue
        if ',' in part:
            family, _, given = part.partition(',')
            authors.append({'family': family.strip(), 'given': given.strip()})
        else:
            authors.append({'literal': part})
    return authors


def _build_csl_data(row):
    """
    Reconstruct nested CSL-JSON from the flattened csl_* CSV columns.

    Args:
        row (dict): A CSV row.

    Returns:
        dict: CSL-JSON citation data.
    """
    year_raw = row.get('csl_year', '').strip()
    try:
        year = int(year_raw)
    except ValueError:
        year = year_raw
    csl_data = {
        'type': row.get('csl_type', '').strip(),
        'title': row.get('csl_title', '').strip(),
        'issued': {'date-parts': [[year]]},
        'author': _parse_authors(row.get('csl_authors', '')),
    }
    for csv_col, csl_key in _CSL_OPTIONAL_MAP.items():
        val = row.get(csv_col, '').strip()
        if val:
            csl_data[csl_key] = val
    return csl_data


def _row_to_record(row, model_name):
    """
    Convert a CSV row into a canonical JSON record.

    For Reference, the flattened csl_* columns are reconstructed into nested
    csl_data and the remaining columns are type-coerced. For all other models,
    every column is type-coerced.

    Args:
        row (dict): A CSV row.
        model_name (str): The model being imported.

    Returns:
        dict: A record ready to append to the canonical JSON file.
    """
    if model_name == 'Reference':
        record = {}
        for key, val in row.items():
            if not key or key in _CSL_COLUMNS or key == 'reference_id':
                continue
            if isinstance(val, str):
                val = val.strip()
            record[key] = coerce_value(key, val)
        # export_data writes the label only when it is set, so a stored blank
        # would fail the round-trip test.
        if not record.get('reference_label'):
            record.pop('reference_label', None)
        record['csl_data'] = _build_csl_data(row)
        return record

    record = {}
    for key, val in row.items():
        if not key:
            continue
        if isinstance(val, str):
            val = val.strip()
        record[key] = coerce_value(key, val)
    return record


def _expected_columns(model_name, serializer_class):
    """
    Build the set of CSV columns accepted for a model.

    Derived from the serializer's fields (the single source of truth) so it
    cannot drift from the model. Reference is special-cased because its nested
    csl_data is supplied via flattened csl_* columns.

    Args:
        model_name (str): The model being imported.
        serializer_class: The DRF serializer for the model.

    Returns:
        set[str]: Accepted column names.
    """
    fields = set(serializer_class().fields)
    if model_name == 'Reference':
        fields -= {'csl_data', 'title', 'author', 'year', 'reference_id'}
        fields |= _CSL_COLUMNS
    return fields


class Command(BaseCommand):
    help = (
        'Import new records from a CSV file and append them to the '
        'canonical JSON source data in resources/data/. The data is not '
        'validated here; run `python manage.py ingest` and the test suite '
        'afterwards to validate the new records.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--list-models',
            action='store_true',
            help='List all models that support CSV import.',
        )
        parser.add_argument(
            '--model',
            type=str,
            required=False,
            help=(
                'Model name to import (e.g., Reference). '
                'Use --list-models to see all importable models.'
            ),
        )
        parser.add_argument(
            '--input_file',
            type=str,
            required=False,
            help='Path to the CSV file to import.',
        )
        parser.add_argument(
            '--dry_run',
            action='store_true',
            help=(
                'Report what would be appended without writing any changes '
                'to the JSON files.'
            ),
        )

    def handle(self, *args, **options):
        if options['list_models']:
            self.stdout.write(self.style.SUCCESS('Models that support CSV import:'))
            for name in sorted(_MODEL_CONFIG):
                self.stdout.write(f'  • {name}')
            return

        model_name = options['model']
        input_file = options['input_file']
        dry_run = options['dry_run']

        if not model_name or not input_file:
            raise CommandError(
                '--model and --input_file are required. '
                'Use --list-models to see available models.'
            )

        if model_name in _OTHER_IMPORTERS:
            raise CommandError(
                f"Model '{model_name}' is not imported here. Use "
                f'`python manage.py {_OTHER_IMPORTERS[model_name]}` instead.'
            )
        if model_name not in _MODEL_CONFIG:
            raise CommandError(
                f"Model '{model_name}' does not support CSV import. "
                'Use --list-models to see all importable models.'
            )

        config = _MODEL_CONFIG[model_name]

        pk_fields = config.get('pk_fields')

        existing_records = load_json(config['json_file'])
        existing_pk_set = (
            build_pk_set(existing_records, pk_fields) if pk_fields else set()
        )

        try:
            columns, rows = read_csv(input_file)
        except FileNotFoundError:
            raise CommandError(f"CSV file not found: '{input_file}'")

        if looks_semicolon_delimited(columns):
            raise CommandError(
                'This CSV appears to be semicolon-delimited. Re-save it as a '
                'comma-delimited CSV (in Excel: "CSV UTF-8 (Comma delimited)") '
                'and try again.'
            )

        if not rows:
            self.stdout.write('No data rows found in CSV file.')
            return

        unknown = find_unknown_columns(
            columns, _expected_columns(model_name, config['serializer'])
        )
        if unknown:
            self.stdout.write(
                self.style.WARNING(
                    f'Warning: unrecognized column(s) in CSV header: {unknown}.\n'
                    'These columns will be ignored. Check for typos against the '
                    'template.'
                )
            )

        new_records = []
        skipped_existing = []  # key already present in the JSON file
        skipped_within = []  # key repeated within this CSV
        seen_in_csv = set()

        for row_num, row in enumerate(rows, start=2):
            record = _row_to_record(row, model_name)
            if not pk_fields:
                # No dedupe key: the importer just converts and appends.
                new_records.append(record)
                continue

            pk_tuple = tuple(str(record.get(f, '') or '') for f in pk_fields)

            if pk_tuple in existing_pk_set:
                skipped_existing.append((row_num, pk_tuple))
                continue
            if pk_tuple in seen_in_csv:
                skipped_within.append((row_num, pk_tuple))
                continue

            seen_in_csv.add(pk_tuple)
            new_records.append(record)

        # Report skipped rows so a dropped record is never silently discarded.
        # (Only models with a stored dedupe key reach here — the bridge;
        # References have no dedupe key and are always appended.)
        if skipped_existing:
            self.stdout.write(
                self.style.WARNING(
                    f'\nSkipped {len(skipped_existing)} duplicate(s) already '
                    f'present in {config["json_file"]}:'
                )
            )
            for row_num, pk in skipped_existing:
                self.stdout.write(f'  Row {row_num}: {" | ".join(pk)}')

        if skipped_within:
            self.stdout.write(
                self.style.WARNING(
                    f'\nSkipped {len(skipped_within)} duplicate(s) within this '
                    'CSV (matches an earlier row):'
                )
            )
            for row_num, pk in skipped_within:
                self.stdout.write(f'  Row {row_num}: {" | ".join(pk)}')

        if not new_records:
            self.stdout.write('No new records to add (all rows were duplicates).')
            return

        if dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f'\n[DRY RUN] {len(new_records)} record(s) would be '
                    f'appended to {config["json_file"]}. No changes written.'
                )
            )
            return

        existing_records.extend(new_records)
        write_json(config['json_file'], existing_records)
        self.stdout.write(
            self.style.SUCCESS(
                f'\nAppended {len(new_records)} record(s) '
                f'to {config["json_file"]}.\n'
                'Run `python manage.py ingest` and the test suite to validate '
                'the new records.'
            )
        )
