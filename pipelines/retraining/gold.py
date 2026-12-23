"""Turn cleaned Silver rows into a Gold training snapshot with the shared FeatureBuilder."""

import json
from pathlib import Path
import pickle
from tempfile import TemporaryDirectory

import pandas as pd

from fraud_core.preprocessing.features import FeatureBuilder
from pipelines.retraining.snapshot import NON_MODEL_COLUMNS


def write_team_gold(silver, output, *, days, as_of_day, previous_cutoff, maturity_days, source_hash,
                    file_format='csv', availability_days=None, partition_days=None):
    start, train_end, calibration_end, evaluation_end = days
    if not (0 <= start <= train_end < calibration_end < evaluation_end and -1 <= previous_cutoff <= as_of_day):
        raise ValueError('Expected ordered split boundaries and a previous cutoff no later than as-of day')
    transaction_days = silver.day if partition_days is None else partition_days
    available = transaction_days + maturity_days if availability_days is None else availability_days
    in_scope = transaction_days.between(start, evaluation_end)
    if not in_scope.any():
        raise ValueError('No transactions in the requested days')
    if silver.TransactionID.isna().any() or silver.TransactionID.duplicated().any():
        raise ValueError('Source must have unique non-empty TransactionID values')
    mature = silver.label_status.eq('confirmed') & silver.isFraud.isin([0, 1]) & available.le(as_of_day)
    training = mature & transaction_days.between(start, train_end)
    # FeatureBuilder uses day internally to derive an identity key, then drops it from Gold.
    excluded = list(NON_MODEL_COLUMNS - {'day'})
    serving_excluded = list(NON_MODEL_COLUMNS - {'TransactionID', 'TransactionDT', 'day'})
    builder = FeatureBuilder().fit(silver.loc[training].drop(columns=excluded, errors='ignore')) if training.any() else None
    names = list(builder.feature_names) if builder else []
    if NON_MODEL_COLUMNS.intersection(names):
        raise ValueError('FeatureBuilder exposed a label or management field as a Gold feature')

    audit = {'profile': 'team_gold', 'source_zip_sha256': source_hash, 'as_of_day': as_of_day,
             'previous_label_cutoff_day': previous_cutoff, 'simulated_label_delay_days': maturity_days,
             'feature_count': len(names), 'snapshot_format': file_format, 'splits': {}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='team-gold-', dir=output.parent) as directory:
        staging = Path(directory)
        for name, left, right in (('train', start, train_end), ('calibration', train_end + 1, calibration_end),
                                  ('validation', calibration_end + 1, evaluation_end)):
            scope = transaction_days.between(left, right)
            rows = silver.loc[scope & mature]
            gold = builder.transform(rows.drop(columns=excluded, errors='ignore')) if builder and len(rows) else pd.DataFrame(
                index=rows.index, columns=names)
            if list(gold.columns) != names:
                raise ValueError(f'{name} Gold feature order differs from the fitted feature contract')
            snapshot = gold.assign(TransactionID=rows.TransactionID, day=transaction_days.loc[rows.index], isFraud=rows.isFraud,
                                   label_status=rows.label_status, label_available_day=available.loc[rows.index],
                                   is_new=available.loc[rows.index].gt(previous_cutoff).astype(int))
            if file_format == 'parquet':
                snapshot.to_parquet(staging / f'{name}.parquet', index=False)
            else:
                snapshot.to_csv(staging / f'{name}.csv', index=False)
            audit['splits'][name] = {'days': [left, right], 'transactions': int(scope.sum()), 'eligible': len(rows),
                                     'excluded_not_confirmed_at_cutoff': int((scope & ~mature).sum())}
            if name == 'validation' and file_format == 'parquet':
                serving = rows.drop(columns=serving_excluded, errors='ignore')
                serving.to_parquet(staging / 'validation_silver.parquet', index=False)
                schema = {column: str(dtype) for column, dtype in serving.dtypes.items()}
                (staging / 'input_schema.json').write_text(json.dumps(schema), encoding='utf-8')
        if builder:
            with (staging / 'feature_builder.pkl').open('wb') as artifact:
                pickle.dump(builder, artifact)
        (staging / 'feature_list.json').write_text(json.dumps(names), encoding='utf-8')
        (staging / 'snapshot_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
        staging.rename(output)
    return audit
