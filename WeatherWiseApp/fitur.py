import math
import pandas as pd
import requests

URL_PRAKIRAAN = "https://api.open-meteo.com/v1/forecast"

ATM = ["relative_humidity_2m_mean", "dew_point_2m_mean", "surface_pressure_mean",
       "cloud_cover_mean", "cape_mean", "wind_speed_10m_max", "wind_gusts_10m_max"]
DAILY = ["precipitation_sum", "precipitation_hours"] + ATM


def ambil_prakiraan(lat, lon):
    """Data harian: 7 hari ke belakang sampai 3 hari ke depan."""
    r = requests.get(URL_PRAKIRAAN, params={
        "latitude": lat, "longitude": lon,
        "daily": ",".join(DAILY),
        "past_days": 7, "forecast_days": 4,
        "timezone": "Asia/Jakarta",
    }, timeout=30)
    r.raise_for_status()
    j = r.json()
    df = pd.DataFrame(j["daily"])
    df["time"] = pd.to_datetime(df["time"])
    return df, (j["latitude"], j["longitude"])


def bentuk_fitur(df, tanggal):
    """df: kolom 'time' + variabel harian. Mengembalikan dict fitur untuk 'tanggal'."""
    d = df.set_index("time")
    t = pd.Timestamp(tanggal)
    hari = lambda k: t - pd.Timedelta(days=k)

    f = {c: float(d.loc[t, c]) for c in ATM}
    f["hujan_lag3"] = float(d.loc[hari(3), "precipitation_sum"])
    f["hujan_lag4"] = float(d.loc[hari(4), "precipitation_sum"])
    f["hujan_lag5"] = float(d.loc[hari(5), "precipitation_sum"])
    f["hujan_roll3_lag3"] = (f["hujan_lag3"] + f["hujan_lag4"] + f["hujan_lag5"]) / 3
    f["jam_hujan_lag3"] = float(d.loc[hari(3), "precipitation_hours"])
    f["bulan_sin"] = math.sin(2 * math.pi * t.month / 12)
    f["bulan_cos"] = math.cos(2 * math.pi * t.month / 12)
    return f