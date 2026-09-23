import os
import logging
from datetime import datetime, timedelta

import requests

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
)
log = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────
DTC_API_URL = 'https://gps.dtc.co.th:8099/getRealtimeData'
BACKEND_URL = 'https://backend-tdm.onrender.com/gpsdata'

GPS_MAP = {
    'c01000850100000153': '71-0161',
    'c01000850100000169': '71-0163',
    'c01000850100000173': '72-9506',
    'c01000850100000171': '72-9507',
    'c01000850100000172': '72-9508',
    'c01000850100000174': '72-9870',
    'c01000850100000175': '72-9871',
    'c01000850100000177': '72-9872',
    'c01000850100000176': '72-9873',
    'c01000850100000165': '70-9865',
    'c01000850100000163': '71-0164',
    'c01000850100000159': '71-0165',
    'c01000850100000155': '71-0261',
    'c01000850100000150': '71-0264',
    'c01000850100000146': '71-0321',
    'c01000850100000145': '71-0322',
    'c01000850100000122': '71-0323',
    'c01000850100000130': '71-0325',
    'c01000850100000170': '71-0327',
    'c01000850100000151': '71-0425',
    'c01000850100000158': '71-0426',
    'c01000850100000144': '71-0428',
    'c01000850100000125': '71-1192',
}
PLATE_TYPE = 'H'
GPS_VENDOR = 'dtc'
TIME_OFFSET_HOURS = 0  # DTC sends UTC → convert to Bangkok time
TIMEOUT = 15


def load_env_file(path: str = '.env') -> None:
    """โหลด .env แบบง่าย ๆ สำหรับรัน local (Jenkins ใช้ env จริง)"""
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip())


def _to_bkk(dt_str) -> str:
    for fmt in ('%Y-%m-%d %H:%M:%S', '%d/%m/%Y %H:%M:%S', '%Y-%m-%dT%H:%M:%S'):
        try:
            dt = datetime.strptime(str(dt_str), fmt)
            return (dt + timedelta(hours=TIME_OFFSET_HOURS)).strftime('%Y-%m-%d %H:%M:%S')
        except (ValueError, TypeError):
            continue
    return str(dt_str)


def _speed_kmh(v):
    """speed → int km/h; ค่าว่าง/อ่านไม่ได้ → None (ไม่ทำให้ทั้งรอบพัง)"""
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def build_payload(records: list, gps_map: dict) -> list:
    payload = []
    seen = set()
    for r in records:
        gps_id = str(r.get('gps_id', ''))
        plate = gps_map.get(gps_id)
        if plate is None:
            log.warning(f'gps_id={gps_id} not in GPS_MAP — skipping')
            continue
        seen.add(gps_id)

        lat = r.get('lat')
        lon = r.get('lon')
        speed = float(r.get('gps_speed') or 0)

        payload.append({
            'gps_id'        : gps_id,
            'plate_master'  : plate,
            'plate_type'    : PLATE_TYPE,
            'gps_vendor'    : GPS_VENDOR,
            'current_latlng': f'{lat},{lon}' if lat is not None and lon is not None else '',
            'gps_updated_at': _to_bkk(r.get('time')),
            'status'        : 'หยุด' if speed == 0 else 'วิ่ง',
            'speed'         : _speed_kmh(r.get('gps_speed')),       # km/h
        })

    missing = set(gps_map.keys()) - seen
    if missing:
        log.warning(f'gps_id(s) missing from DTC response: {sorted(missing)}')

    return payload


def fetch_gps_batch(token: str, gps_ids: list) -> list:
    resp = requests.post(
        DTC_API_URL,
        json={'api_token_key': token, 'gps_list': gps_ids},
        headers={'Content-Type': 'application/json'},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    body = resp.json()

    if body.get('error') or str(body.get('status')) != '200':
        raise RuntimeError(f"DTC getRealtimeData failed: {body.get('message')!r} (raw={body!r})")

    data = body.get('data')
    if not isinstance(data, list):
        raise RuntimeError(f'Unexpected DTC response shape: {str(body)[:300]}')

    log.info(f'DTC getRealtimeData OK — {len(data)} records returned')
    return data


def post_to_backend(payload: list) -> None:
    resp = requests.post(
        BACKEND_URL,
        json=payload,
        headers={'Content-Type': 'application/json'},
        timeout=30,
    )
    resp.raise_for_status()
    result = resp.json() if resp.text else []
    updated = len([r for r in result if r.get('gps_updated_at')])
    log.info(f'POST {resp.status_code} — sent={len(payload)}, updated={updated}')


def main():
    log.info(f'=== DTC GPS sync started — {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} ===')

    load_env_file()
    token = os.environ.get('GPS_API_TOKEN', '')
    if not token:
        raise SystemExit('Missing GPS_API_TOKEN env var')

    records = fetch_gps_batch(token, list(GPS_MAP.keys()))
    payload = build_payload(records, GPS_MAP)

    if not payload:
        raise SystemExit('No GPS data mapped — aborting POST')

    post_to_backend(payload)
    log.info('=== Done ===')


if __name__ == '__main__':
    main()
