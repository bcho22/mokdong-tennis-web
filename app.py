import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

KST = timezone(timedelta(hours=9))
UPSTREAM = os.environ.get("UPSTREAM_URL", "https://web-production-cfc79.up.railway.app")
DB_PATH = os.environ.get("CACHE_DB_PATH", os.path.join(os.path.dirname(__file__), "mokdong_cache.db"))
CACHE_TTL_DAILY = 60
CACHE_TTL_MONTHLY = 180


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cache (
            k TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            fetched_at REAL NOT NULL,
            fetched_label TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def default_date_kst():
    now = datetime.now(KST)
    if now.hour >= 21:
        now = now + timedelta(days=1)
    return now.strftime("%Y%m%d")


def fetch_json(path, params):
    url = f"{UPSTREAM}{path}?{urlencode(params)}"
    req = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; MokdongTennisWeb/1.0)",
            "Accept": "application/json",
        },
    )
    with urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def cached_fetch(key, ttl, path, params, force=False):
    now_ts = time.time()
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT payload, fetched_at, fetched_label FROM cache WHERE k = ?",
            (key,),
        ).fetchone()
        if row and not force and (now_ts - row[1]) < ttl:
            return json.loads(row[0]), row[2], True

        data = fetch_json(path, params)
        label = datetime.now(KST).strftime("%H:%M")
        conn.execute(
            "INSERT OR REPLACE INTO cache (k, payload, fetched_at, fetched_label) VALUES (?, ?, ?, ?)",
            (key, json.dumps(data, ensure_ascii=False), now_ts, label),
        )
        conn.commit()
        return data, label, False
    except Exception as exc:
        if row:
            return json.loads(row[0]), row[2], True
        raise exc
    finally:
        conn.close()


def normalize_date(raw):
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    return digits if len(digits) == 8 else default_date_kst()


def normalize_month(raw):
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    return digits if len(digits) == 6 else datetime.now(KST).strftime("%Y%m")


@app.get("/health")
def health():
    return jsonify(ok=True)


@app.get("/")
def index():
    date_key = default_date_kst()
    iso_date = f"{date_key[:4]}-{date_key[4:6]}-{date_key[6:8]}"
    init_payload = {
        "default_date": iso_date,
        "availability": {},
        "fetched_label": "",
    }
    try:
        data, label, _ = cached_fetch(
            f"daily:{date_key}",
            CACHE_TTL_DAILY,
            "/api/availability",
            {"date": date_key},
            force=False,
        )
        init_payload["availability"] = data
        init_payload["fetched_label"] = label
    except Exception:
        pass
    return render_template("index.html", initial_data=json.dumps(init_payload, ensure_ascii=False))


@app.get("/api/availability")
def availability():
    date_key = normalize_date(request.args.get("date"))
    force = request.args.get("force") == "1"
    try:
        data, fetched_label, from_cache = cached_fetch(
            f"daily:{date_key}",
            CACHE_TTL_DAILY,
            "/api/availability",
            {"date": date_key},
            force=force,
        )
        return jsonify(
            ok=True,
            date=f"{date_key[:4]}-{date_key[4:6]}-{date_key[6:8]}",
            data=data,
            fetched_label=fetched_label,
            from_cache=from_cache,
        )
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 502


@app.get("/api/monthly")
def monthly():
    court = "".join(ch for ch in (request.args.get("court") or "1") if ch.isdigit()) or "1"
    month_key = normalize_month(request.args.get("month"))
    force = request.args.get("force") == "1"
    try:
        data, fetched_label, from_cache = cached_fetch(
            f"monthly:{court}:{month_key}",
            CACHE_TTL_MONTHLY,
            "/api/monthly",
            {"court": court, "month": month_key},
            force=force,
        )
        return jsonify(
            ok=True,
            court=court,
            month=f"{month_key[:4]}-{month_key[4:6]}",
            data=data,
            fetched_label=fetched_label,
            from_cache=from_cache,
        )
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 502


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)
