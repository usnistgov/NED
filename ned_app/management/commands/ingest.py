import json
import os

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ned_app.json_guards import missing_order_problems
from ned_app.models import (
    Component,
    ComponentFragilityModelBridge,
    Facility,
    FragilityCurve,
    FragilityModel,
    Observation,
    ObservationFragilityModelBridge,
    Program,
    Reference,
    Specimen,
    Test,
    derive_reference_id,
)
from ned_app.serialization.file_and_path_utiles import build_json_data_file_path
from ned_app.serialization.serializer import (
    ComponentFragilityModelBridgeSerializer,
    ComponentSerializer,
    FacilitySerializer,
    FragilityCurveSerializer,
    FragilityModelSerializer,
    ObservationFragilityModelBridgeSerializer,
    ObservationSerializer,
    ProgramSerializer,
    ReferenceSerializer,
    SpecimenSerializer,
    TestSerializer,
)


def _flatten_detail(detail, field=None):
    """
    Flatten a DRF ValidationError detail into readable 'field: message' lines.

    Args:
        detail: A DRF error detail — a dict, a list, or a leaf ErrorDetail.
        field (str | None): The field name currently in scope, if any.

    Returns:
        list[str]: One readable line per underlying error.
    """
    lines = []
    if isinstance(detail, dict):
        # NOTE: a nested dict (from a nested serializer) collapses to its
        # innermost key here — the outer field name is dropped. NED's
        # serializers are flat today, so this is fine; revisit this to emit
        # dotted paths (e.g. 'csl_data.issued') if nested serializers appear.
        for key, value in detail.items():
            lines.extend(_flatten_detail(value, field=key))
    elif isinstance(detail, list):
        for item in detail:
            lines.extend(_flatten_detail(item, field=field))
    elif field and field != 'non_field_errors':
        lines.append(f'{field}: {detail}')
    else:
        lines.append(str(detail))
    return lines


def _format_errors(exc):
    """
    Convert a caught ingest exception into human-readable error lines.

    Handles the three shapes ingest can raise: a DRF ValidationError (a dict
    or list of ErrorDetail), a Django ValidationError (a list of messages),
    and any other exception (its string). This keeps raw ErrorDetail reprs out
    of the reported output.

    Args:
        exc (Exception): The exception raised while processing a record.

    Returns:
        list[str]: Readable error messages.
    """
    detail = getattr(exc, 'detail', None)
    if detail is not None:
        return _flatten_detail(detail)
    # NOTE: .messages flattens a Django ValidationError's field names away
    # (a message_dict-style error loses its keys). Django validation errors
    # in ingest today are single, non-field messages, so this is fine; use
    # .message_dict here if field-keyed Django errors ever need labelling.
    messages = getattr(exc, 'messages', None)
    if messages:
        return list(messages)
    return [str(exc)]


class Command(BaseCommand):
    """
    Django management command to ingest data from canonical JSON files.

    This command reads JSON files for all models and creates or updates
    database records using serializers for validation and idempotent processing.
    """

    help = 'Ingests data from JSON files using a generic, configurable processor.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--data_dir',
            help='The JSON data directory (default: resources/data/).',
        )

    def handle(self, *args, **options):
        """
        Execute the ingestion command.

        Processes all configured JSON data files in sequence, creating or updating
        database records as needed.

        Args:
            *args: Positional arguments (unused).
            **options: Command options, including 'data_dir'.
        """
        self.data_dir = options.get('data_dir')
        processing_config = [
            {
                'model': Reference,
                'serializer': ReferenceSerializer,
                'file': 'reference.json',
                'lookup_field': ['reference_id'],
                # reference_id is not stored in the JSON; derive it for the
                # idempotent lookup so re-ingest updates rather than duplicates.
                'lookup_deriver': lambda item: {
                    'reference_id': derive_reference_id(
                        item.get('reference_label', ''), item['csl_data']
                    )
                },
            },
            {
                'model': Component,
                'serializer': ComponentSerializer,
                'file': 'component.json',
                'lookup_field': ['component_id'],
            },
            {
                'model': Facility,
                'serializer': FacilitySerializer,
                'file': 'facility.json',
                'lookup_field': ['label'],
            },
            {
                'model': Program,
                'serializer': ProgramSerializer,
                'file': 'program.json',
                'lookup_field': ['program_id'],
                # Derived ids below are not stored in the JSON either; each is
                # rebuilt from the record's label and its parent's stored id.
                'lookup_deriver': lambda item: {
                    'program_id': item.get('label') or item['reference']
                },
            },
            {
                'model': Specimen,
                'serializer': SpecimenSerializer,
                'file': 'specimen.json',
                'lookup_field': ['specimen_id'],
                'lookup_deriver': lambda item: {
                    'specimen_id': f'{item["program"]}|{item["label"]}'
                },
            },
            {
                'model': Test,
                'serializer': TestSerializer,
                'file': 'test.json',
                'lookup_field': ['test_id'],
                'lookup_deriver': lambda item: {
                    'test_id': f'{item["specimen"]}|{item["label"]}'
                },
                # Needs all of a specimen's tests, so the serializer, which
                # sees one record at a time, can't check it.
                'file_check': missing_order_problems,
            },
            {
                'model': FragilityModel,
                'serializer': FragilityModelSerializer,
                'file': 'fragility_model.json',
                'lookup_field': ['reference', 'model_id'],
            },
            {
                'model': ComponentFragilityModelBridge,
                'serializer': ComponentFragilityModelBridgeSerializer,
                'file': 'component_fragility_model_bridge.json',
                'lookup_field': ['component', 'fragility_model'],
            },
            {
                'model': Observation,
                'serializer': ObservationSerializer,
                'file': 'observation.json',
                'lookup_field': ['observation_id'],
                'lookup_deriver': lambda item: {
                    'observation_id': f'{item["test"]}|{item["label"]}'
                },
            },
            {
                'model': ObservationFragilityModelBridge,
                'serializer': ObservationFragilityModelBridgeSerializer,
                'file': 'observation_fragility_model_bridge.json',
                'lookup_field': ['observation', 'fragility_model'],
            },
            {
                'model': FragilityCurve,
                'serializer': FragilityCurveSerializer,
                'file': 'fragility_curve.json',
                'lookup_field': ['fragility_model', 'ds_rank'],
            },
        ]

        total_failed = 0
        for config in processing_config:
            total_failed += self._process_data_file(
                model_class=config['model'],
                serializer_class=config['serializer'],
                data_file=config['file'],
                lookup_field=config['lookup_field'],
                lookup_deriver=config.get('lookup_deriver'),
                file_check=config.get('file_check'),
            )
        total_failed += self._report_unread_files({
            config['file'] for config in processing_config
        })

        if total_failed:
            raise CommandError(
                f'\nIngestion finished with {total_failed} failure(s). See the '
                f'errors above, fix the source data in '
                f'{self.data_dir or "resources/data/"}, and re-run.'
            )

        self.stdout.write(
            self.style.SUCCESS('\nAll data ingestion tasks completed successfully.')
        )

    def _report_unread_files(self, known_files):
        """
        Report JSON files in the data directory that no step reads.

        Their records would otherwise be missing from the database without
        notice, e.g. an experiment.json kept while resolving a merge conflict.

        Args:
            known_files (set[str]): The file names this command reads.

        Returns:
            int: The number of unread files.
        """
        data_dir = self.data_dir or build_json_data_file_path('')
        if not os.path.isdir(data_dir):
            return 0
        unread = sorted(
            name
            for name in os.listdir(data_dir)
            if name.endswith('.json') and name not in known_files
        )
        for name in unread:
            self.stderr.write(
                f'Error: {name} is not one of the data files, so none of its '
                'records were read. Remove it, or move its records to the file '
                'they belong in.'
            )
        return len(unread)

    def _process_data_file(
        self,
        model_class,
        serializer_class,
        data_file,
        lookup_field,
        lookup_deriver=None,
        file_check=None,
    ):
        """
        Process a JSON data file for a given model.

        Handles file reading, data validation, idempotent create/update operations,
        and result reporting.

        Args:
            model_class: The Django model class to process.
            serializer_class: The serializer class for validation and saving.
            data_file (str): The name of the JSON file to process.
            lookup_field (list): List of field names used to identify existing records.
            lookup_deriver (callable | None): Builds the lookup from a record
                whose id is derived rather than stored.
            file_check (callable | None): Checks a rule that spans the file's
                records; returns one line per problem, each counted as a failure.

        Returns:
            int: The number of failures (unreadable file or invalid records).
                A missing file is not a failure.
        """
        model_name = model_class.__name__
        self.stdout.write(f'--- Processing {model_name} from {data_file} ---')

        if self.data_dir:
            data_filepath = os.path.join(self.data_dir, data_file)
        else:
            data_filepath = build_json_data_file_path(data_file)
        created_count, updated_count, failed_count = 0, 0, 0

        if not os.path.exists(data_filepath):
            self.stdout.write(
                self.style.WARNING(f'File not found, skipping: {data_filepath}')
            )
            return 0

        try:
            with open(data_filepath, 'r') as file:
                data = json.load(file)
        except json.JSONDecodeError as ex:
            self.stderr.write(f'Error: Invalid JSON in {data_filepath}: {ex}')
            return 1

        # A record holding only a _comment is a note, not data.
        data = [item for item in data if set(item) != {'_comment'}]

        known_keys = {*serializer_class.Meta.fields, '_comment'}
        for item in data:
            lookup_params = None
            try:
                if lookup_deriver is not None:
                    # The lookup key is not stored in the JSON; compute it. A
                    # malformed record (e.g. missing csl_data, or a missing
                    # label or parent) can't be keyed — surface a clear
                    # message, not a bare KeyError.
                    try:
                        lookup_params = lookup_deriver(item)
                    except (KeyError, IndexError, TypeError) as exc:
                        raise ValueError(
                            f'could not derive the lookup id from the record: {exc!r}'
                        ) from exc
                    have_lookup = True
                else:
                    lookup_params = {
                        field: item.get(field) for field in lookup_field
                    }
                    have_lookup = all(field in item for field in lookup_field)
                # The serializers ignore a key they don't know, so a misspelled
                # or old one would lose its value without an error.
                unknown = sorted(set(item) - known_keys)
                if unknown:
                    raise ValueError(
                        f'unknown key(s) {", ".join(map(repr, unknown))}: not '
                        f'{model_name} fields (misspelled, renamed or moved to '
                        'another table?)'
                    )
                instance = None

                if have_lookup:
                    try:
                        instance = model_class.objects.get(**lookup_params)
                    except model_class.DoesNotExist:
                        instance = None

                if instance:
                    serializer = serializer_class(instance, data=item)
                else:
                    serializer = serializer_class(data=item)

                serializer.is_valid(raise_exception=True)
                # A transaction per record, so a database error (e.g. a
                # case-only label clash, which DRF doesn't validate for the
                # Lower(...) constraints) undoes this record only. Inside an
                # outer transaction it is a savepoint, without which the first
                # error would block every later query.
                with transaction.atomic():
                    serializer.save()

                if instance:
                    updated_count += 1
                else:
                    created_count += 1

            # Broad catch is intentional: one malformed record must not abort
            # the rest of the batch import.
            except (ValidationError, Exception) as ex:  # noqa: BLE001
                failed_count += 1
                if lookup_params:
                    record_label = ', '.join(
                        f'{f}={v}' for f, v in lookup_params.items()
                    )
                else:
                    record_label = item.get('csl_data', {}).get('title') or 'unknown'
                self.stderr.write(f'Error processing {model_name} [{record_label}]:')
                for line in _format_errors(ex):
                    self.stderr.write(f'    - {line}')

        for problem in file_check(data) if file_check else []:
            failed_count += 1
            self.stderr.write(f'Error in {data_file}: {problem}')

        self.stdout.write(
            self.style.SUCCESS(
                f'{model_name} processing complete: '
                f'{created_count} created, {updated_count} updated, {failed_count} failed.\n'
            )
        )
        return failed_count
