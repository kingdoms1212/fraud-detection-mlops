"""Make a reproducible IEEE-CIS snapshot with simulated delayed labels."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pandas as pd

from fraud_core.config import DAY, LABEL_MATURITY_DAYS
from fraud_core.preprocessing.silver import build
from pipelines.retraining.gold import write_team_gold
from pipelines.retraining.snapshot import sha256


def build_team_demo(source, output, *, days, as_of_day, previous_cutoff, file_format='csv'):
    with ZipFile(source) as archive:
        with archive.open('train_transaction.csv') as raw_transactions:
            transactions = pd.read_csv(raw_transactions, low_memory=False)
        with archive.open('train_identity.csv') as identity:
            identities = pd.read_csv(identity, low_memory=False)
    # Infer types across the full file as in the team benchmark before slicing a window.
    transactions = transactions.loc[(transactions.TransactionDT // DAY).between(days[0], days[-1])]
    identities = identities.loc[identities.TransactionID.isin(transactions.TransactionID)]
    silver = build(transactions, identities)
    return write_team_gold(silver, output, days=days, as_of_day=as_of_day, previous_cutoff=previous_cutoff,
                           maturity_days=LABEL_MATURITY_DAYS, source_hash=sha256(source), file_format=file_format)


def build_demo(source, output):
    names = ['TransactionAmt', 'C1', 'C2', 'C5', 'C6', 'dist1']
    with ZipFile(source) as archive, archive.open('train_transaction.csv') as transactions:
        frame = pd.read_csv(transactions, usecols=['TransactionID', 'TransactionDT', 'isFraud', *names])
    day = frame.pop('TransactionDT') // 86_400
    demo = frame.assign(day=day, label_available_day=day + 120, label_status='confirmed', is_new=day.gt(30).astype(int))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='demo-', dir=output.parent) as directory:
        staging = Path(directory)
        for name, left, right in (('train', 1, 45), ('calibration', 46, 53), ('validation', 54, 63)):
            demo[demo.day.between(left, right)].to_csv(staging / f'{name}.csv', index=False)
        (staging / 'feature_list.json').write_text(json.dumps(names), encoding='utf-8')
        audit = {'source': 'IEEE-CIS train_transaction.csv', 'source_zip_sha256': sha256(source),
                 'simulated_label_delay_days': 120, 'age_unit': 'TransactionDT // 86400',
                 'new_training_transactions_after_day': 30, 'joined_to_mysql': False}
        (staging / 'snapshot_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
        staging.rename(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--team-gold', action='store_true', help='Use the shared FeatureBuilder (Gold) features')
    parser.add_argument('--days', nargs=4, type=int, metavar=('START', 'TRAIN_END', 'CHOOSE_END', 'EVAL_END'))
    parser.add_argument('--as-of-day', type=int)
    parser.add_argument('--previous-label-cutoff', type=int)
    parser.add_argument('--format', choices=('csv', 'parquet'), default='csv')
    args = parser.parse_args()
    if not args.team_gold:
        if args.format != 'csv' or any(value is not None for value in (args.days, args.as_of_day, args.previous_label_cutoff)):
            parser.error('Team cutoff and split flags require --team-gold')
        build_demo(args.zip, args.output)
    else:
        if any(value is None for value in (args.days, args.as_of_day, args.previous_label_cutoff)):
            parser.error('Team Gold requires explicit --days, --as-of-day and --previous-label-cutoff')
        audit = build_team_demo(args.zip, args.output, days=args.days, as_of_day=args.as_of_day,
                                previous_cutoff=args.previous_label_cutoff, file_format=args.format)
        print(json.dumps(audit, indent=2))
