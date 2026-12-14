"""Link the FEMA P-58 domestic water piping models to cold water service.

FEMA P-58's D2021 fragility models (``FEMA_P58-2018|D2021.011a`` through
``D2021.024b``) are described as "Cold or Hot Potable" water piping, but
they were linked only to Hot Water Service (``D.20.2.2.A``), so Cold Water
Service (``D.20.2.1.A``) listed no fragility models. Every D2021 model
linked to hot water gets a second bridge row to cold water; the hot water
rows are kept.

The new rows are appended to the end of
``component_fragility_model_bridge.json``, in the order of the hot water
rows. Ingest creates bridge rows in file order, so the new rows take the
next pks and every existing record keeps its pk.

The script edits the bridge file directly, with no database, and writes it
in canonical format. It is idempotent: rerunning it on its own output
changes nothing. It refuses, writing nothing, if it finds no D2021 model
linked to hot water.

Usage (from the repository root):

    python scripts/link_d2021_cold_water.py --dry_run   # report only
    python scripts/link_d2021_cold_water.py             # write resources/data/

Afterwards, regenerate the fixture from a fresh build and run the standard
checks (README).
"""

import argparse
import sys
from pathlib import Path

NED = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(NED))

from ned_app.management.import_utils import load_json, write_json_files

BRIDGE = 'component_fragility_model_bridge.json'
MODEL_PREFIX = 'FEMA_P58-2018|D2021.'
HOT_WATER = 'D.20.2.2.A'
COLD_WATER = 'D.20.2.1.A'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data_dir', default=str(NED / 'resources' / 'data'))
    parser.add_argument(
        '--dry_run', action='store_true', help='report the changes, write nothing'
    )
    args = parser.parse_args()

    rows = load_json(BRIDGE, args.data_dir)
    models = [
        r['fragility_model']
        for r in rows
        if r['component'] == HOT_WATER
        and r['fragility_model'].startswith(MODEL_PREFIX)
    ]
    if not models:
        sys.exit(
            f'Nothing written: no {MODEL_PREFIX}* model is linked to {HOT_WATER}.'
        )

    linked = {(r['component'], r['fragility_model']) for r in rows}
    new_rows = [
        {'component': COLD_WATER, 'fragility_model': m}
        for m in models
        if (COLD_WATER, m) not in linked
    ]
    if not new_rows:
        print('Nothing to change.')
        return

    for r in new_rows:
        print(f'{r["component"]}  {r["fragility_model"]}')
    print(f'{len(new_rows)} bridge rows added.')

    if args.dry_run:
        print('Dry run: nothing written.')
        return
    write_json_files({BRIDGE: rows + new_rows}, data_dir=args.data_dir)
    print(f'Wrote {BRIDGE} in {args.data_dir}.')


if __name__ == '__main__':
    main()
