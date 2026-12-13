"""국가교통정보센터 속도와 이 PC의 취약 구간을 필요할 때만 조회한다."""
import csv
from datetime import datetime
from functools import lru_cache
from http.client import HTTPSConnection, HTTPException
import json
import math
import os
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlencode

from generate import ROOT

_LOCK = Lock()
_cache = {}
_last = -math.inf


def distance(a, b):
    # 국내 단거리 구간의 양 끝점 간 근사 직선거리(km)
    return 111.2 * math.hypot(a[1] - b[1], (a[0] - b[0]) * math.cos(math.radians((a[1] + b[1]) / 2)))


def domestic(x, y):
    return 124 <= x <= 132 and 33 <= y <= 39


def ice_rows(rows):
    valid = []
    for r in rows:
        if len(r) != 13 or not r[3].strip() or not r[4].strip():
            continue
        try:
            length, lat, lon, lat2, lon2 = map(float, r[5:10])
        except ValueError:
            continue
        a, b = (lon, lat), (lon2, lat2)
        if not (domestic(*a) and domestic(*b) and 0 < length < 1000 and a != b):
            continue
        # 신고 길이의 15%와 100m를 더해도 직선거리보다 짧으면 보류한다.
        if distance(a, b) <= 1.15 * length + 0.1:
            valid.append((r[3].strip(), r[4].strip(), a, b))
    return valid


def fog_rows(rows):
    items = []
    for r in rows:
        if len(r) != 3 or not r[0].strip() or not r[2].strip():
            continue
        pair = re.fullmatch(r"(\d{1,4})~(\d{1,4})", r[1])
        if pair and int(pair[1]) < int(pair[2]):
            items.append(dict(road=r[0], marker=r[1], section=r[2]))
    return items


@lru_cache(maxsize=2)
def read_csv(topic):
    fog = topic == "fog"
    path = ROOT / ("안개취약.csv" if fog else "행정안전부_상습 결빙구간.csv")
    if path.resolve() != path or path.stat().st_size > 4_000_000:
        raise OSError
    with path.open(encoding="cp949", newline="") as src:
        rows = csv.reader(src)
        header = next(rows, [])
        if fog and header == ["노선", "이정", "구간"]:
            return fog_rows(rows)
        if not fog and header[3:10] == ["대표지역", "도로(노선)명", "총길이(km)",
                                       "기점 위도(WGS84(4326))", "기점 경도(WGS84(4326))",
                                       "종점 위도(WGS84(4326))", "종점 경도(WGS84(4326))"]:
            return ice_rows(rows)
    raise OSError


def summarize(data):
    if str(data["header"]["resultCode"]) != "0":
        raise OSError
    values = []
    for r in data["body"]["items"] or []:
        try:
            speed = float(r["speed"])
            stamp = datetime.strptime(str(r["createdDate"]), "%Y%m%d%H%M%S")
            link = str(r["linkId"])
            road = str(r["roadName"] or "").strip()
        except (ValueError, KeyError, TypeError):
            continue
        if 0 <= speed <= 250 and road and re.fullmatch(r"\d{1,18}", link):
            values.append(dict(road=road[:60], link=link, speed=speed, time=stamp.strftime("%Y-%m-%d %H:%M")))
    values.sort(key=lambda r: (r["time"], -r["speed"]), reverse=True)
    return dict(count=len(values), items=values[:6])


def fetch(x, y):
    key = os.environ.get("GEO_ITS_KEY", "")
    if not re.fullmatch(r"[a-fA-F0-9]{32}", key):
        raise OSError
    params = dict(apiKey=key, type="all", drcType="all", getType="json",
                  minX=f"{x-.01:.2f}", maxX=f"{x+.01:.2f}", minY=f"{y-.01:.2f}", maxY=f"{y+.01:.2f}")
    conn = HTTPSConnection("openapi.its.go.kr", 9443, timeout=8)
    try:
        conn.request("GET", "/trafficInfo?" + urlencode(params))
        res = conn.getresponse()
        if res.status != 200:
            raise OSError
        body = res.read(2_000_001)
        if len(body) > 2_000_000:
            raise OSError
        return summarize(json.loads(body))
    except (HTTPException, OSError, TypeError, KeyError, ValueError, RecursionError):
        raise OSError("ITS 조회 실패") from None
    finally:
        conn.close()


def flows(x, y):
    global _last
    with _LOCK:
        now = monotonic()
        for k in [p for p, (t, _) in _cache.items() if now - t >= 300]:
            del _cache[k]
        if (x, y) in _cache:
            return _cache[x, y][1]
        if now - _last < 10:
            raise BlockingIOError
        _last = now
        result = fetch(x, y)
        _cache[x, y] = now, result
        return result


def context(body):
    if body == {"topic": "fog"}:
        rows = read_csv("fog")
        return dict(count=len(rows), items=rows[:30])
    if not isinstance(body, dict) or set(body) != {"topic", "center"} or body["topic"] not in ("flow", "ice"):
        raise ValueError
    c = body["center"]
    if not isinstance(c, list) or len(c) != 2 or not all(
            type(v) in (int, float) and 30 <= v <= 132 and round(v, 2) == v for v in c) or not domestic(*c):
        raise ValueError
    if body["topic"] == "flow":
        return flows(*c)
    nearby = []
    for region, road, a, b in read_csv("ice"):
        km, end, point = min((distance(c, a), "기점", a), (distance(c, b), "종점", b))
        if km <= 10:
            nearby.append(dict(region=region, road=road, km=round(km, 2), end=end, point=point))
    nearby.sort(key=lambda r: r["km"])
    return dict(count=len(nearby), items=nearby[:6])
