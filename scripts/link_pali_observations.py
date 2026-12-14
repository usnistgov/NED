"""Link the Pali-2018 observations to the fragility models fitted from them.

Pali et al. (2018) group their twelve specimens for the fragility analysis
by specimen type and by the connection of the wall to the surrounding
structure (section 4.2; the horizontal connection in Table 3), but none of
the stored Pali-2018 observations was linked to any Pali-2018 fragility
model. ``GROUPS`` gives each model's specimens:

    * type 1 fixed connections: #1-#5;
    * type 1 sliding connections: #6-#8 (#6 slides at the top and is fixed
      at the sides, and the paper groups it as sliding);
    * type 2 fixed connections: #9-#10;
    * type 2 sliding connections: #11-#12;
    * all specimens, the paper's pooled group 5: #1-#12.

Every damage phenomenon the paper records belongs to one of its three DSs,
and every model publishes all three, so each observation of a member
specimen is linked.

The script edits ``observation_fragility_model_bridge.json`` directly, with
no database, appending the new rows model by model, in specimen order, and
writes it in canonical format. It is idempotent: rerunning it on its own
output changes nothing. It refuses, writing nothing, if a model lacks a
DS1-DS3 curve, if a member specimen has no observations, or if an
observation's EDP is not a drift.

Usage (from the repository root):

    python scripts/link_pali_observations.py --dry_run   # report only
    python scripts/link_pali_observations.py             # write resources/data/

Afterwards, regenerate the fixture from a fresh build and run the standard
checks (README).
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

NED = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(NED))

from ned_app.management.import_utils import load_json, write_json_files

REFERENCE = 'Pali-2018'
BRIDGE = 'observation_fragility_model_bridge.json'
EDP = 'Story Drift Ratio'

GROUPS = {
    'type1_fixed': range(1, 6),
    'type1_sliding': range(6, 9),
    'type2_fixed': range(9, 11),
    'type2_sliding': range(11, 13),
    'all_specimens': range(1, 13),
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

    curves = load_json('fragility_curve.json', args.data_dir)
    observations = load_json('observation.json', args.data_dir)
    bridge = load_json(BRIDGE, args.data_dir)

    problems = []
    for model_id in GROUPS:
        ranks = {
            c['ds_rank']
            for c in curves
            if c['fragility_model'] == f'{REFERENCE}|{model_id}'
        }
        if ranks != {1, 2, 3}:
            problems.append(
                f'{REFERENCE}|{model_id} has DS ranks {sorted(ranks)}, not 1-3'
            )

    # Every observation of every stored Pali specimen, by specimen label.
    by_specimen = {}
    for o in observations:
        reference, specimen, test = o['test'].split('|')
        if reference == REFERENCE:
            obs_id = f'{o["test"]}|{o["label"]}'
            by_specimen.setdefault(specimen, []).append(obs_id)
            if o['edp_metric'] != EDP:
                problems.append(f'{obs_id}: EDP is {o["edp_metric"]!r}, not {EDP!r}')

    members = {model_id: [str(n) for n in group] for model_id, group in GROUPS.items()}
    problems += [
        f'specimen {label} has no observations'
        for label in sorted(set().union(*members.values()) - set(by_specimen), key=int)
    ]
    refuse(problems)

    linked = {(r['observation'], r['fragility_model']) for r in bridge}
    new_rows = []
    counts = Counter()
    for model_id, labels in members.items():
        model = f'{REFERENCE}|{model_id}'
        for label in labels:
            for obs_id in by_specimen[label]:
                if (obs_id, model) not in linked:
                    new_rows.append({'fragility_model': model, 'observation': obs_id})
                    counts[model] += 1

    if not new_rows:
        print('Nothing to change.')
        return
    for model_id in GROUPS:
        print(f'{counts[f"{REFERENCE}|{model_id}"]:4}  {REFERENCE}|{model_id}')
    print(f'{len(new_rows)} bridge rows added.')

    if args.dry_run:
        print('Dry run: nothing written.')
        return
    write_json_files({BRIDGE: bridge + new_rows}, data_dir=args.data_dir)
    print(f'Wrote {BRIDGE} in {args.data_dir}.')


if __name__ == '__main__':
    main()
