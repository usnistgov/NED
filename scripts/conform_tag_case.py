"""Write the component subcategorization tags in one capitalization style.

The comp_detail, material and size_class tags of specimens and fragility
models mixed capitalization styles, so one tag could appear in two or more
spellings that differ only by case, spacing or punctuation (``Fully
tempered`` and ``Fully Tempered``, ``Perimeter-fixed`` and ``Perimeter
fixed``, ``secured`` and ``Secured``). The style they now follow:

    * a tag with several levels, from general to specific, separates them
      with a space, a hyphen and a space (``Full height - Fixed``);
    * the first word of every level starts with a capital letter;
    * every other word is lowercase, except acronyms (SDC, IGUs, CPVC),
      designations (ASTM A53) and unit or symbol abbreviations (kVA, Ip).

``CHANGES`` maps, for each data file and field, every value that does not
follow the style to the value that does. It also merges three variants
that differ by more than case: ``Perimeter fixed`` (the hyphenated form is
the common one), ``Laminated and annealed`` (the same two facts as
``Annealed and laminated``, in the other order), and one design objective
that differs from its siblings by a final period. Spelling is not
changed. Values already in the style are left alone.

The script edits ``specimen.json`` and ``fragility_model.json`` directly,
with no database, and writes them in canonical format. Neither field is
part of a derived id, so nothing else changes. It is idempotent: rerunning
it on its own output changes nothing. It refuses, writing nothing, when
some but not all of the mapped values occur nowhere, so a stale mapping
cannot pass unnoticed.

Usage (from the repository root):

    python scripts/conform_tag_case.py --dry_run   # report only
    python scripts/conform_tag_case.py             # write resources/data/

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

IGU = 'Insulated glazing units (IGUs) (double-, triple-pane)'

CHANGES = {
    ('specimen.json', 'comp_detail'): {
        'Braced - grooved joints': 'Braced - Grooved joints',
        'Braced - pressure joints': 'Braced - Pressure joints',
        'Dry-glazed stick built - Insulated Glazing Units (IGUs) (Double-, triple-pane)': (
            f'Dry-glazed stick built - {IGU}'
        ),
        'Insulated Glazing Units (IGUs) (Double-, triple-pane)': IGU,
        'Structural sealant glazing (SSG) - Insulated Glazing Units (IGUs) (Double-, triple-pane)': (
            f'Structural sealant glazing (SSG) - {IGU}'
        ),
        'Floor mounted - Rigid or Spring Vibration Isolated': (
            'Floor mounted - Rigid or spring vibration isolated'
        ),
        'Horizontal Sliding/Swaying - Horizontal slots in structure': (
            'Horizontal sliding/swaying - Horizontal slots in structure'
        ),
        'Horizontal Sliding/Swaying - Threaded rod': (
            'Horizontal sliding/swaying - Threaded rod'
        ),
        'Horizontal Sliding/Swaying - U-shaped flexural plate (UFP)': (
            'Horizontal sliding/swaying - U-shaped flexural plate (UFP)'
        ),
        'Horizontal sliding or ductile connection - Flexing ductile plate - sealant between joints': (
            'Horizontal sliding or ductile connection - Flexing ductile plate - Sealant between joints'
        ),
        'Horizontal sliding or ductile connection - Flexing threaded tie-rod - sealant between joints': (
            'Horizontal sliding or ductile connection - Flexing threaded tie-rod - Sealant between joints'
        ),
        'Horizontal sliding or ductile connection - Sliding connection - sealant between joints': (
            'Horizontal sliding or ductile connection - Sliding connection - Sealant between joints'
        ),
        'Mechanical Draft': 'Mechanical draft',
        'Partially Fixed - 3/8" clearance - SDC D/E/F': (
            'Partially fixed - 3/8" clearance - SDC D/E/F'
        ),
        'Partially fixed - braced': 'Partially fixed - Braced',
        'Perimeter fixed': 'Perimeter-fixed',
        'Perimeter fixed - hostpital detail': 'Perimeter-fixed - Hostpital detail',
        'Perimeter fixed - laterally braced - hospital detail': (
            'Perimeter-fixed - Laterally braced - Hospital detail'
        ),
        'Perimeter-fixed - not seismically detailed': (
            'Perimeter-fixed - Not seismically detailed'
        ),
        'Regular (Scissors) - Drift compatible': 'Regular (scissors) - Drift compatible',
        'Regular (Scissors) - Simply supported': 'Regular (scissors) - Simply supported',
        'Regular (Straight-run)': 'Regular (straight-run)',
        'Rocking - Pin connections with Tee-shaped energy dissapaters': (
            'Rocking - Pin connections with tee-shaped energy dissapaters'
        ),
        'Rocking - Vertical slots in panels - no sealant': (
            'Rocking - Vertical slots in panels - No sealant'
        ),
        'Rocking - Vertical slots in panels - sealant between joints': (
            'Rocking - Vertical slots in panels - Sealant between joints'
        ),
        'Rocking - Vertical slots in structure - no sealant': (
            'Rocking - Vertical slots in structure - No sealant'
        ),
        'Roll-up/Slide-up - Fire-rated': 'Roll-up/slide-up - Fire-rated',
        'Roll-up/Slide-up - Not fire-rated': 'Roll-up/slide-up - Not fire-rated',
    },
    ('specimen.json', 'material'): {
        'Annealed and Laminated': 'Annealed and laminated',
        'CFS with Stucco': 'CFS with stucco',
        'Flexible Corrugated stainless steel tubing piping': (
            'Flexible corrugated stainless steel tubing piping'
        ),
        'Fully Tempered': 'Fully tempered',
        'Heat-strengthened and Laminated': 'Heat-strengthened and laminated',
        'Reinforced Concrete': 'Reinforced concrete',
        'schedule 40 ASTM A53Grade B black steel pipe': (
            'Schedule 40 ASTM A53Grade B black steel pipe'
        ),
    },
    ('specimen.json', 'design_objective'): {
        'PIDR = 2.5% for building.': 'PIDR = 2.5% for building',
    },
    ('fragility_model.json', 'comp_detail'): {
        'Full height - fixed': 'Full height - Fixed',
        'Full height - slip track': 'Full height - Slip track',
        'Hydraulic elevator - post 1976': 'Hydraulic elevator - Post 1976',
        'Hydraulic elevator - pre 1976': 'Hydraulic elevator - Pre 1976',
        'Traction elevator - post 1976': 'Traction elevator - Post 1976',
        'Traction elevator - pre 1976': 'Traction elevator - Pre 1976',
        'Partial height - laterally braced': 'Partial height - Laterally braced',
        'RCIV Bracing': 'RCIV bracing',
        'SDC D/E/F Bracing': 'SDC D/E/F bracing',
        'SDC D/E/F hospital - bell and spigot couplings': (
            'SDC D/E/F hospital - Bell and spigot couplings'
        ),
        'SDC D/E/F hosptial - flexibile couplings': (
            'SDC D/E/F hosptial - Flexibile couplings'
        ),
        'Stick-built - insulating glass unit': 'Stick-built - Insulating glass unit',
        'Stick-built - monolithic': 'Stick-built - Monolithic',
        'Unreinforced - unbraced': 'Unreinforced - Unbraced',
        'secured': 'Secured',
        'unsecured': 'Unsecured',
        'SDC A/B - in ceilings - No independent safety wire': (
            'SDC A/B - In ceilings - No independent safety wire'
        ),
        'SDC A/B - independently supported - no vibration isolators': (
            'SDC A/B - Independently supported - No vibration isolators'
        ),
        'SDC A/B - independently supported and vibration isolators': (
            'SDC A/B - Independently supported and vibration isolators'
        ),
        'SDC A/B - no ceiling': ('SDC A/B - No ceiling'),
        'SDC A/B - no ceilings - No independent safety wire': (
            'SDC A/B - No ceilings - No independent safety wire'
        ),
        'SDC A/B - unbraced - hard ceiling': ('SDC A/B - Unbraced - Hard ceiling'),
        'SDC A/B - unbraced - soft ceiling': ('SDC A/B - Unbraced - Soft ceiling'),
        'SDC C - in ceilings - No independent safety wire': (
            'SDC C - In ceilings - No independent safety wire'
        ),
        'SDC C - independently supported - no vibration isolators': (
            'SDC C - Independently supported - No vibration isolators'
        ),
        'SDC C - independently supported and vibration isolators': (
            'SDC C - Independently supported and vibration isolators'
        ),
        'SDC C - no ceiling': ('SDC C - No ceiling'),
        'SDC C - no ceilings - No independent safety wire': (
            'SDC C - No ceilings - No independent safety wire'
        ),
        'SDC C - unbraced - hard ceiling': ('SDC C - Unbraced - Hard ceiling'),
        'SDC C - unbraced - soft ceiling': ('SDC C - Unbraced - Soft ceiling'),
        'SDC D/E/F - braced - hard ceiling': ('SDC D/E/F - Braced - Hard ceiling'),
        'SDC D/E/F - braced - soft ceiling': ('SDC D/E/F - Braced - Soft ceiling'),
        'SDC D/E/F - independently supported - no vibration isolators': (
            'SDC D/E/F - Independently supported - No vibration isolators'
        ),
        'SDC D/E/F - independently supported and vibration isolators': (
            'SDC D/E/F - Independently supported and vibration isolators'
        ),
        'SDC D/E/F - no ceiling': ('SDC D/E/F - No ceiling'),
        'SDC D/E/F - no ceilings - No independent safety wire': (
            'SDC D/E/F - No ceilings - No independent safety wire'
        ),
        'SDC D/E/F - unbraced - soft ceiling': (
            'SDC D/E/F - Unbraced - Soft ceiling'
        ),
        'SDC D/E/F hospital - braced - hard ceiling': (
            'SDC D/E/F hospital - Braced - Hard ceiling'
        ),
        'SDC D/E/F hospital - braced - soft ceiling': (
            'SDC D/E/F hospital - Braced - Soft ceiling'
        ),
        'SDC D/E/F hospital - independently supported - no vibration isolators': (
            'SDC D/E/F hospital - Independently supported - No vibration isolators'
        ),
        'SDC D/E/F hospital - independently supported and vibration isolators': (
            'SDC D/E/F hospital - Independently supported and vibration isolators'
        ),
        'SDC D/E/F hospital - no ceiling': ('SDC D/E/F hospital - No ceiling'),
        'SDC D/E/F hospital - no ceilings - No independent safety wire': (
            'SDC D/E/F hospital - No ceilings - No independent safety wire'
        ),
        'SDC D/E/F hospital - unbraced - soft ceiling': (
            'SDC D/E/F hospital - Unbraced - Soft ceiling'
        ),
    },
    ('fragility_model.json', 'material'): {
        'Black Iron': 'Black iron',
        'Laminated and annealed': 'Annealed and laminated',
        'bracing': 'Bracing',
        'piping': 'Piping',
    },
    ('fragility_model.json', 'size_class'): {
        '< 100 kVa': '< 100 kVA',
        '100 to 350 kVa': '100 to 350 kVA',
        '350 to 750 kVa': '350 to 750 kVA',
        '750 to 1200 kVa': '750 to 1200 kVA',
        '1200 to 2000 kVa': '1200 to 2000 kVA',
        '100 to <350 Amp': '100 to <350 amp',
        '350 to <750 Amp': '350 to <750 amp',
        '750 to <1200 Amp': '750 to <1200 amp',
        '1200 to 2000 Amp': '1200 to 2000 amp',
        '< 100 Ton': '< 100 ton',
        '100 to <350 Ton': '100 to <350 ton',
        '350 to <750 Ton': '350 to <750 ton',
        '750 to <1000 Ton': '750 to <1000 ton',
        '750 to <1500 Ton': '750 to <1500 ton',
    },
}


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

    files = {name: load_json(name, args.data_dir) for name, _ in CHANGES}
    counts = {
        (name, field): Counter(r[field] for r in files[name])
        for name, field in CHANGES
    }
    missing = [
        f'{name} {field}: {old!r} occurs nowhere'
        for (name, field), mapping in CHANGES.items()
        for old in mapping
        if not counts[name, field][old]
    ]
    total = sum(len(mapping) for mapping in CHANGES.values())
    if len(missing) == total:
        print('Nothing to change.')
        return
    refuse(missing)

    changed = 0
    for (name, field), mapping in CHANGES.items():
        print(f'== {name} {field}')
        for old, new in mapping.items():
            print(f'{counts[name, field][old]:4}  {old!r}\n   -> {new!r}')
            changed += counts[name, field][old]
        for r in files[name]:
            r[field] = mapping.get(r[field], r[field])
    print(f'{changed} values changed.')

    if args.dry_run:
        print('Dry run: nothing written.')
        return
    write_json_files(files, data_dir=args.data_dir)
    print(f'Wrote {", ".join(files)} in {args.data_dir}.')


if __name__ == '__main__':
    main()
