"""
Load the dummy reports into the app, one by one in time order, through the SAME duplicate check a
citizen submission uses (so the map, incidents and PHI queue have data to show).

  python -m app.importDummy                 # data\\dummy\\reports.csv under DF_ROOT
  python -m app.importDummy --limit 300     # first 300 by time only
  python -m app.importDummy --csv path\\to\\reports.csv

Reports already imported (same report_id) are skipped, so it can be re-run.
This is demo data for the prototype, not an evaluation (the evaluation is experiments\\finalTest.py).
"""
import argparse
import time
from types import SimpleNamespace

import pandas as pd
from sqlalchemy import select

from app.db import SessionLocal
from app.engineService import SL_TZ
from app.models import Report
from app.routes.public import saveReport
from app.settings import settings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(settings.dfRoot / "data" / "dummy" / "reports.csv"))
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    df = pd.read_csv(args.csv, encoding="utf-8-sig")
    df["reported_at"] = pd.to_datetime(df["reported_at"])
    df = df.sort_values(["reported_at", "report_id"])
    if args.limit:
        df = df.head(args.limit)
    with SessionLocal() as db:
        done = set(db.scalars(select(Report.externalId).where(Report.source == "dummy")))
    n, t0, counts = 0, time.perf_counter(), {}
    for row in df.itertuples(index=False):
        if row.report_id in done or pd.isna(row.latitude) or pd.isna(row.longitude):
            continue
        acc = getattr(row, "accuracy_m", None)
        body = SimpleNamespace(description=str(row.description), lat=float(row.latitude), lon=float(row.longitude),
                               accuracyM=None if acc is None or pd.isna(acc) else float(acc),
                               category=None, siteType=None, area=None)
        with SessionLocal() as db:
            r, _ = saveReport(db, body, reportedAt=row.reported_at.to_pydatetime().replace(tzinfo=SL_TZ),
                              source="dummy", externalId=row.report_id)
            db.commit()
            counts[r.decision] = counts.get(r.decision, 0) + 1
        n += 1
        if n % 100 == 0:
            print(f"  {n} reports ...")
    print(f"Imported {n} reports in {time.perf_counter() - t0:.1f} s: "
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    main()
