"""Public Central Water Commission Neamatighat feed. Times on the station page are IST."""

import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests
from django.http import JsonResponse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET

BASE = "https://ffs.india-water.gov.in/iam/api/"
STATION = "019-UBDDIB"
IST = timezone(timedelta(hours=5, minutes=30))


def read(path, dto, order=None, station=STATION):
    params = {}
    if order:
        path += "/specification/sorted-page"
        params = {
            "page-number": 0,
            "page-size": 48,
            "specification": json.dumps(
                {
                    "expression": {
                        "fieldName": "id.stationCode",
                        "operator": "eq",
                        "value": station,
                    }
                }
            ),
            "sort-criteria": json.dumps(
                {"sortOrderDtos": [{"field": "id." + order, "sortDirection": "DESC"}]}
            ),
        }
    try:
        response = requests.get(
            BASE + path,
            headers={"class-name": dto + "Dto"},
            params=params,
            timeout=(5, 24 if station != STATION else 9),
        )
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        return None


def valid(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def stamp(value):
    time = datetime.fromisoformat(value)
    return time.astimezone(IST) if time.tzinfo else time.replace(tzinfo=IST)


def latest(rows, now, forecast=False, station=STATION):
    candidates = []
    for row in rows if isinstance(rows, list) else []:
        try:
            key = row["id"]
            if key["stationCode"] != station or key["datatypeCode"] != "HHS":
                continue
            if forecast:
                if row.get("pendingOfApproval") is not False:
                    continue
                issued = stamp(key["issuedDate"])
                target = stamp(key["forecastedDate"])
                if not (
                    now - timedelta(hours=24)
                    <= issued
                    <= now
                    < target
                    <= issued + timedelta(hours=48)
                ):
                    continue
                level = row["realValue"]
            else:
                issued = target = stamp(key["dataTime"])
                if target > now:
                    continue
                level = row["dataValue"]
            if valid(level):
                candidates.append((issued, target, level))
        except (ValueError, KeyError, TypeError):
            continue
    if candidates:
        issued, target, level = max(candidates)
        return {
            "time": target.isoformat(),
            "issued": issued.isoformat(),
            "level": level,
        }


@require_GET
@cache_page(300)
def gauge(request):
    with ThreadPoolExecutor(max_workers=3) as pool:
        obs = pool.submit(read, "new-entry-data", "NewEntryData", "dataTime")
        pred = pool.submit(
            read,
            "new-forecasted-entry-data",
            "NewForecastedEntryData",
            "forecastedDate",
        )
        limits = read("flood-forecast-static/" + STATION, "FloodForecastStatic")
    now = datetime.now(IST)
    result = {
        "station": STATION,
        "observation": latest(obs.result(), now),
        "forecast": latest(pred.result(), now, True),
        "checked": now.isoformat(),
    }
    if isinstance(limits, dict) and limits.get("stationCode") == STATION:
        warning, danger = limits.get("warningLevel"), limits.get("dangerLevel")
        if (
            valid(warning)
            and valid(danger)
            and warning < danger
            and not (limits.get("dlEndDate") or limits.get("wlEndDate"))
        ):
            result.update(warning=warning, danger=danger)
    return JsonResponse(result)
