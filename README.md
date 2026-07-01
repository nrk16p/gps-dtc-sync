# gps-dtc-sync

ดึง GPS จาก **DTC API** (gps.dtc.co.th) แล้วส่งเข้า backend TDM ทุก 10 นาที — โครงเดียวกับ `hino-gps-sync` / `vehtec-gps-sync`

## Flow

1. `POST https://gps.dtc.co.th:8099/getRealtimeData` พร้อม `api_token_key` และ `gps_list` (24 gps_id ที่ fix ไว้ใน `GPS_MAP` ใน main.py)
2. Map แต่ละ record กลับเป็นทะเบียนรถผ่าน `GPS_MAP` (gps_id → plate) — ไม่ใช้ `truck_name` จาก DTC เพราะ format ทะเบียนไม่ตรงกับฝูงรถจริง
3. แปลงเวลาจาก UTC เป็นเวลาไทย (+7 ชั่วโมง)
4. POST เข้า `https://backend-tdm-qa.onrender.com/gpsdata` (`gps_vendor: "dtc"`, `plate_type: "H"`)

## Run local

```bash
cp .env.example .env   # ใส่ GPS_API_TOKEN จริง
python3 -m venv venv && venv/bin/pip install -r requirements-dev.txt
venv/bin/pytest
venv/bin/python main.py
```

## Jenkins

1. สร้าง credential แบบ **Secret text** ใน Jenkins, id = `gps-api-token`, value = api_token_key จริง
2. สร้าง Pipeline job ชี้มาที่ repo นี้ (ใช้ Jenkinsfile ในตัว) — cron ทุก 10 นาทีตั้งไว้แล้ว

## หมายเหตุ

- `GPS_MAP` เป็น mapping คงที่ระหว่าง gps_id ↔ ทะเบียนรถ 24 คัน ถ้าเพิ่ม/ลดรถให้แก้ตรงนี้
- เวลาที่ DTC ส่งมาเป็น UTC (ยืนยันแล้ว) → บวก 7 ชั่วโมงเสมอ (`TIME_OFFSET_HOURS = 7`)
- status ('หยุด'/'วิ่ง') คำนวณจาก `gps_speed == 0` ไม่ใช้ `status_name_th`/`status_name_en` จาก DTC เพื่อให้ตรงกับ format เดียวกับ hino/vehtec
