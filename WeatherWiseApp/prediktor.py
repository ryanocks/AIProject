
import json
import os
import pandas as pd
import xgboost as xgb

# Menentukan lokasi folder aplikasi
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "model")

# Membaca metadata model
with open(os.path.join(MODEL_DIR, "meta.json"), "r") as f:
    _meta = json.load(f)

FITUR = _meta["fitur"]
AMBANG = _meta["ambang"]
_W = _meta["scale_pos_weight"]

# Memuat model XGBoost
_booster = xgb.Booster()
_booster.load_model(os.path.join(MODEL_DIR, "model_xgb.json"))


def hitung_peluang(fitur: dict) -> float:
    x = pd.DataFrame([fitur])[FITUR]
    p = float(_booster.predict(xgb.DMatrix(x))[0])
    return p / (p + _W * (1 - p))


def melewati_ambang(peluang: float, kelompok: str) -> bool:
    return peluang >= AMBANG[kelompok.lower().replace(" ", "_")]
