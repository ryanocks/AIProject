import time
import requests
import pandas as pd
from pathlib import Path

URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

WILAYAH = {
    "jakarta_pusat":   (-6.1750, 106.8270),
    "jakarta_utara":   (-6.1600, 106.9000),
    "jakarta_barat":   (-6.1680, 106.7590),
    "jakarta_selatan": (-6.2615, 106.8106),
    "jakarta_timur":   (-6.2250, 106.9004),
}

DAILY_VARS = [
    "precipitation_sum", "precipitation_hours",
    "temperature_2m_mean", "temperature_2m_max", "temperature_2m_min",
    "relative_humidity_2m_mean", "dew_point_2m_mean",
    "surface_pressure_mean", "cloud_cover_mean", "cape_mean",
    "wind_speed_10m_max", "wind_gusts_10m_max",
]

TAHUN = range(2020, 2027)
END_DATE_2026 = "2026-12-06"   # jangan sampai 31 Des, data terbaru punya jeda


def fetch_year(lat, lon, year, retries=3):
    end_date = END_DATE_2026 if year == 2026 else f"{year}-12-31"
    params = {
        "latitude": lat, "longitude": lon,
        "start_date": f"{year}-01-01",
        "end_date": end_date,
        "daily": ",".join(DAILY_VARS),
        "timezone": "Asia/Jakarta",
    }
    for attempt in range(retries):
        try:
            r = requests.get(URL, params=params, timeout=60)
            if r.status_code == 200:
                return r.json()
            print(f"  [{year}] status {r.status_code}: {r.text[:200]}")
        except requests.RequestException as e:
            print(f"  [{year}] error: {e}")
        time.sleep(5 * (attempt + 1))
    return None


gagal = []

for nama, (lat, lon) in WILAYAH.items():
    out_path = RAW_DIR / f"{nama}_forecast.csv"
    if out_path.exists():
        print(f"{nama}: file sudah ada, dilewati (hapus file kalau mau ambil ulang)")
        continue

    print(f"== {nama} ==")
    frames = []
    for year in TAHUN:
        d = fetch_year(lat, lon, year)
        if d is None:
            print(f"  {year}: GAGAL")
            gagal.append((nama, year))
            continue
        df = pd.DataFrame(d["daily"])
        df["wilayah"] = nama
        df["grid_lat"] = d["latitude"]
        df["grid_lon"] = d["longitude"]
        frames.append(df)
        print(f"  {year}: {len(df)} baris")
        time.sleep(1)

    if frames:
        pd.concat(frames, ignore_index=True).to_csv(out_path, index=False)
        print(f"  disimpan -> {out_path}")

print("\nSelesai.")
if gagal:
    print("Yang gagal (jalankan ulang setelah file wilayah itu dihapus):", gagal)
else:
    print("Semua request berhasil.")