"""Fit a private 24-hour candidate to confirmed wet and dry observations."""

import json
from datetime import timedelta
from pathlib import Path
import numpy as np
import requests
from django.conf import settings
from .models import FloodReport, FieldModel
from .gauge import stamp, IST, BASE, STATION, valid


def prior_stage(observed):
    cutoff = (observed - timedelta(hours=24)).astimezone(IST)
    start = cutoff - timedelta(hours=2)
    path = Path(settings.BASE_DIR).parent / "scratch" / "radar" / f"{cutoff.year}.json"
    if path.exists():
        rows = json.loads(path.read_text())
        matches = [
            (stamp(key), value)
            for key, value in rows.items()
            if valid(value) and start <= stamp(key) <= cutoff
        ]
        if matches:
            return max(matches)

    def term(field, op, value):
        return {
            "expression": {"fieldName": "id." + field, "operator": op, "value": value}
        }

    query = term("stationCode", "eq", STATION)
    for item in [
        term("datatypeCode", "eq", "HHS"),
        term(
            "dataTime", "gte", start.replace(tzinfo=None).isoformat(timespec="seconds")
        ),
        term(
            "dataTime", "lte", cutoff.replace(tzinfo=None).isoformat(timespec="seconds")
        ),
    ]:
        query = {"where": query, "and": item}
    try:
        r = requests.get(
            BASE + "new-entry-data/specification/sorted-page",
            headers={"class-name": "NewEntryDataDto"},
            params={
                "page-number": 0,
                "page-size": 12,
                "specification": json.dumps(query),
                "sort-criteria": json.dumps(
                    {
                        "sortOrderDtos": [
                            {"field": "id.dataTime", "sortDirection": "DESC"}
                        ]
                    }
                ),
            },
            timeout=6,
        )
        r.raise_for_status()
        for row in r.json():
            key = row["id"]
            when = stamp(key["dataTime"])
            if (
                key["stationCode"] == STATION
                and key["datatypeCode"] == "HHS"
                and start <= when <= cutoff
                and valid(row["dataValue"])
            ):
                return when, row["dataValue"]
    except (requests.RequestException, TypeError, KeyError, ValueError):
        pass
    return None, None


def rebuild():
    # Called in the same transaction as the review. No photos or text enter training.
    reports = (
        FloodReport.objects.filter(status="verified")
        .order_by("observed_at", "id")
        .values(
            "observed_at",
            "latitude",
            "longitude",
            "accuracy_m",
            "depth_cm",
            "gauge_level",
            "gauge_time",
        )
    )
    groups = {}
    metrics = {"verified": 0, "missing_stage": 0, "poor_accuracy": 0}
    for r in reports:
        metrics["verified"] += 1
        if (r["accuracy_m"] or 0) > 50:
            metrics["poor_accuracy"] += 1
            continue
        time = r["observed_at"]
        if not r["gauge_time"] or not timedelta(hours=24) <= time - r[
            "gauge_time"
        ] <= timedelta(hours=26):
            metrics["missing_stage"] += 1
            continue
        day = time.astimezone(IST).date()
        cell = (day, round(r["latitude"], 3), round(r["longitude"], 3))
        groups.setdefault(cell, []).append(r)
    samples = []
    for (day, lat, lon), rows in groups.items():
        wet = {r["depth_cm"] > 0 for r in rows}
        if len(wet) == 1:
            samples.append((day, lat, lon, rows[0]["gauge_level"], int(wet.pop())))
    metrics["usable_site_days"] = len(samples)
    days = sorted({s[0] for s in samples})

    def save(state, params=None):
        FieldModel.objects.update_or_create(
            pk=1, defaults=dict(state=state, metrics=metrics, parameters=params or {})
        )

    if len(days) < 5:
        return save("Waiting for five distinct verified observation dates")
    split = days[int(len(days) * 0.8)]
    train = np.array([s[0] < split - timedelta(days=1) for s in samples])
    test = np.array([s[0] >= split for s in samples])
    y = np.array([s[-1] for s in samples])
    metrics.update(
        train=int(train.sum()), validation=int(test.sum()), holdout_start=str(split)
    )
    if len(np.unique(y[train])) < 2 or len(np.unique(y[test])) < 2:
        return save("Waiting for wet and dry observations in both time periods")
    # Only training dates determine scaling, coefficients and prevalence.
    x = np.array([s[1:4] for s in samples], dtype=float)
    center = x[train].mean(axis=0)
    scale = x[train].std(axis=0)
    scale[scale < 1e-6] = 1
    features = np.column_stack([np.ones(len(x)), ((x - center) / scale).clip(-5, 5)])
    weights = np.zeros(4)

    def probability(f):
        return 1 / (1 + np.exp(-np.clip(f @ weights, -30, 30)))

    for _ in range(300):
        error = y[train] - probability(features[train])
        weights += 0.2 * (
            features[train].T @ error / train.sum()
            - 0.04 * weights * np.array([0, 1, 1, 1])
        )
    p = probability(features[test])
    actual = y[test]
    metrics.update(
        brier=float(np.mean((p - actual) ** 2)),
        baseline=float(np.mean((y[train].mean() - actual) ** 2)),
        hits=int(((p >= 0.5) & (actual == 1)).sum()),
        missed=int(((p < 0.5) & (actual == 1)).sum()),
        false_alerts=int(((p >= 0.5) & (actual == 0)).sum()),
        dry_correct=int(((p < 0.5) & (actual == 0)).sum()),
    )
    save(
        "Research candidate evaluated · staff only",
        dict(
            features=["latitude", "longitude", "Neamatighat stage 24–26 hours earlier"],
            center=center.tolist(),
            scale=scale.tolist(),
            weights=weights.tolist(),
        ),
    )
