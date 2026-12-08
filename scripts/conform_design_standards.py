"""Write every specimen's governing design standard in one form.

The values wrote editions four ways (a trailing year, a year in
parentheses, a year after a comma, or the designation's own suffix), split
or joined designations with stray spaces, joined several standards with
commas, "and" or a slash, and padded some with words that are not part of
the designation. The form they now follow:

    * the designation as its publisher writes it, with no other words;
    * if the designation carries no edition suffix, the edition year in
      parentheses after it, when the source gives one;
    * several standards separated by a semicolon and a space.

``CHANGES`` maps each value that does not follow the form to the value that
does. Values already in the form are left alone. The script edits
``specimen.json`` directly, with no database, and writes it in canonical
format. It is idempotent: rerunning it on its own output changes nothing.

It refuses, writing nothing, when some but not all of the values in
``CHANGES`` occur on no specimen, so a stale mapping cannot pass unnoticed.

Usage (from the repository root):

    python scripts/conform_design_standards.py --dry_run   # report only
    python scripts/conform_design_standards.py             # write resources/data/

Afterwards, regenerate the fixture from a fresh build and run the standard
checks (README, round-trip protocol).
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

NED = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(NED))

from ned_app.management.import_utils import load_json, write_json_files

CHANGES = {
    # Edition year in parentheses.
    'International Building Code 2000': 'International Building Code (2000)',
    'International Building Code 2003': 'International Building Code (2003)',
    'International Building Code 2006': 'International Building Code (2006)',
    'ASTM E580, 2014': 'ASTM E580 (2014)',
    # Spacing inside one designation.
    'NFPA - 13 (2010)': 'NFPA 13 (2010)',
    'NFPA-13 (2010)': 'NFPA 13 (2010)',
    # Words that are not part of the designation.
    'New Zealand standard NZS4284': 'NZS 4284',
    'Chinese Q/GDW11132-2013': 'Q/GDW 11132-2013',
    'ASME A17.1 provisions': 'ASME A17.1',
    # Several standards, separated by a semicolon.
    'ASCE 7-10, ACI 318-08, PCI MNL 120-04 and ANSI/AISC 360-05': (
        'ASCE 7-10; ACI 318-08; PCI MNL 120-04; ANSI/AISC 360-05'
    ),
}

FIELD = 'governing_design_standard'


def refuse(problems):
    """Stop without writing anything if there are problems."""
    if problems:
        sys.exit('Nothing written:\n  ' + '\n  '.join(problems))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data_dir', default=str(NED / 'resources' / 'data'))
    parser.add_argument(
        '--dry_run', action='store_true', help='report the changes, write nothing'
    )
    args = parser.parse_args()

    specimens = load_json('specimen.json', args.data_dir)
    count = Counter(s[FIELD] for s in specimens)
    if not any(count[old] for old in CHANGES):
        print('Nothing to change.')
        return
    refuse([f'{old!r}: on no specimen' for old in CHANGES if not count[old]])

    for old, new in CHANGES.items():
        print(f'{count[old]:4}  {old!r}\n   -> {new!r}')
    for s in specimens:
        s[FIELD] = CHANGES.get(s[FIELD], s[FIELD])
    print(f'{sum(count[old] for old in CHANGES)} specimens changed.')

    if args.dry_run:
        print('Dry run: nothing written.')
        return
    write_json_files({'specimen.json': specimens}, data_dir=args.data_dir)
    print(f'Wrote specimen.json in {args.data_dir}.')


if __name__ == '__main__':
    main()
