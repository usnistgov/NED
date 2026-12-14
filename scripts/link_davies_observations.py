"""Link the Davies-2011 drift observations to the fragility models fitted from them.

Davies et al. (2011, MCEER-11-0005) fit each drift fragility group to a
named set of specimens (Table 3-5, Table 4-2), but none of the stored
Davies-2011 observations was linked to any Davies-2011 fragility model.
``GROUPS`` gives each model's fitted specimens:

    * the in-plane dynamic specimens 11-16 are in no group, because the
      report's first fitting caveat drops in-plane dynamic tests from every
      drift fragility (29-30 are not stored);
    * group 3 includes the partial-height specimens 48-50, as Table 3-5
      assigns them and as the published group 3 values require;
    * group 0 is Table 4-2's "1-36" without the in-plane dynamic tests.

Each stored observation is one cell of Table 4-3, whose 15 damage
observations the report assigns to DS1, DS2 or DS3 (``DS_OF``). An
observation is linked to a model only when that model has a curve for its
DS, so 2a (no DS3 curve, caveat 4) and group 4 (DS1 only, caveat 7) get
only the observations they could be fitted from. The model's DS ranks are
read from ``fragility_curve.json``.

The out-of-plane specimens 37-47 belong to ``Davies-2011|0_accel`` and are
already linked to it, so they are not touched here.

The script edits ``observation_fragility_model_bridge.json`` directly, with
no database, appending the new rows model by model, in specimen order, and
writes it in canonical format. It is idempotent: rerunning it on its own
output changes nothing. It refuses, writing nothing, if a model or a
fitted specimen is missing, or if a fitted specimen has an observation
whose damage description is not in ``DS_OF`` or whose EDP is not a drift.

Usage (from the repository root):

    python scripts/link_davies_observations.py --dry_run   # report only
    python scripts/link_davies_observations.py             # write resources/data/

Afterwards, regenerate the fixture from a fresh build and run the standard
checks (README).
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

NED = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(NED))

from ned_app.management.import_utils import load_json, write_json_files

REFERENCE = 'Davies-2011'
BRIDGE = 'observation_fragility_model_bridge.json'
EDP = 'Story Drift Ratio'


def specimens(*ranges):
    """The specimen numbers in the given inclusive (first, last) ranges."""
    return {n for first, last in ranges for n in range(first, last + 1)}


GROUPS = {
    '1a': specimens((1, 3), (31, 32)),
    '1b': specimens((4, 10)),
    '1c': specimens((1, 10), (31, 32)),
    '2a': specimens((20, 22)),
    '2b': specimens((23, 28)),
    '2c': specimens((20, 28)),
    '3': specimens((17, 19), (48, 50)),
    '4': specimens((33, 36)),
    '0': specimens((1, 10), (17, 28), (31, 36)),
}

# Table 4-3: the damage state the report assigns to each damage observation.
DS_OF = {
    'Cracks along longitudinal wall corner beads': 1,
    'Cracks along tape/pulled tape/crushing wall vertical edges': 1,
    'Gypsumboard screw popout/rocking at top track': 1,
    'Gypsumboard screw popout/rocking at bottom track': 1,
    'Damage in gypsumboard transverse wall': 2,
    'Crushing partition wall corners': 2,
    'Boundary stud detachment from gypsum/bending': 2,
    'Damage along gypsumboards edges': 2,
    'Brace buckling/top track bending': 2,
    'Failure of seismic braces connectors': 2,
    'Failure stud connectors at wall intersection': 2,
    'Damage transverse wall track fasteners/bending flanges': 3,
    'Longitudinal wall track fastening failure': 3,
    'Failure connection between walls': 3,
    'Field screw popout/rocking (hinge forming in field stud)': 3,
}

SPECIMEN_NUMBER = re.compile(r'_Specimen_(\d+)$')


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

    curves = load_json('fragility_curve.json', args.data_dir)
    observations = load_json('observation.json', args.data_dir)
    bridge = load_json(BRIDGE, args.data_dir)

    ranks = {
        model_id: {
            c['ds_rank']
            for c in curves
            if c['fragility_model'] == f'{REFERENCE}|{model_id}'
        }
        for model_id in GROUPS
    }
    problems = [
        f'{REFERENCE}|{model_id} has no fragility curves'
        for model_id, published in ranks.items()
        if not published
    ]

    # Every observation of every stored Davies specimen, by specimen number.
    by_specimen = {}
    for o in observations:
        reference, specimen, test = o['test'].split('|')
        match = SPECIMEN_NUMBER.search(specimen)
        if reference == REFERENCE and match:
            obs_id = f'{o["test"]}|{o["label"]}'
            by_specimen.setdefault(int(match.group(1)), []).append((obs_id, o))

    fitted = set().union(*GROUPS.values())
    problems += [
        f'specimen {n} has no observations' for n in sorted(fitted - set(by_specimen))
    ]
    for n in sorted(fitted & set(by_specimen)):
        for obs_id, o in by_specimen[n]:
            if o['ds_description'] not in DS_OF:
                problems.append(
                    f'{obs_id}: damage description not in DS_OF: {o["ds_description"]!r}'
                )
            if o['edp_metric'] != EDP:
                problems.append(f'{obs_id}: EDP is {o["edp_metric"]!r}, not {EDP!r}')
    refuse(problems)

    linked = {(r['observation'], r['fragility_model']) for r in bridge}
    new_rows = []
    counts = Counter()
    for model_id, members in GROUPS.items():
        model = f'{REFERENCE}|{model_id}'
        for n in sorted(members):
            for obs_id, o in by_specimen[n]:
                if DS_OF[o['ds_description']] not in ranks[model_id]:
                    continue
                if (obs_id, model) in linked:
                    continue
                new_rows.append({'fragility_model': model, 'observation': obs_id})
                counts[model] += 1

    if not new_rows:
        print('Nothing to change.')
        return
    for model_id in GROUPS:
        model = f'{REFERENCE}|{model_id}'
        print(f'{counts[model]:4}  {model}  (DS {sorted(ranks[model_id])})')
    print(f'{len(new_rows)} bridge rows added.')

    if args.dry_run:
        print('Dry run: nothing written.')
        return
    write_json_files({BRIDGE: bridge + new_rows}, data_dir=args.data_dir)
    print(f'Wrote {BRIDGE} in {args.data_dir}.')


if __name__ == '__main__':
    main()
