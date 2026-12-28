"""Save a download without letting a cut-short one replace good data."""
import os
import sys
from pathlib import Path

import pandas as pd

SHORTER_BY = 96  # half-hours (2 days): normal run-to-run difference, e.g. tomorrow's prices not out yet
MAX_MISSING = 0.01  # same 1% limit as O1


def half_hours(times):
    return pd.DatetimeIndex(pd.to_datetime(times, utc=True)).unique()


def safe_save(df, path, time_col, force=False):
    path = Path(path)
    new = half_hours(df[time_col])
    if new.empty:
        sys.exit(f"Not saved: the download is empty. {path} has not been changed.")
    full = pd.date_range(new.min(), new.max(), freq="30min")
    missing = len(full.difference(new))

    problem = None
    if missing > MAX_MISSING * len(full):
        problem = f"{missing} of {len(full)} half-hours are missing"
    elif path.exists():
        old = half_hours(pd.read_csv(path, usecols=[time_col])[time_col])
        if len(new) < len(old) - SHORTER_BY:
            problem = f"it has {len(new)} half-hours and the saved file has {len(old)}"
    if problem and not force:
        sys.exit(f"Not saved: {problem}. {path} has not been changed. Use --force to save it anyway.")

    # Write a temporary file first, so a crash part-way can't damage the real one.
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)
    return missing
