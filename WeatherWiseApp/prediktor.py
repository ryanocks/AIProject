import json
import pandas as pd
import xgboost as xgb

_meta = json.load(open("model/meta.json"))
FITUR = _meta["fitur"]
AMBANG = _meta["ambang"]
_W = _meta["scale_pos_weight"]

_booster = xgb.Booster()
_booster.load_model("model/model_xgb.json")


def hitung_peluang(fitur: dict) -> float:
    x = pd.DataFrame([fitur])[FITUR]
    p = float(_booster.predict(xgb.DMatrix(x))[0])
    return p / (p + _W * (1 - p))


def melewati_ambang(peluang: float, kelompok: str) -> bool:
    return peluang >= AMBANG[kelompok.lower().replace(" ", "_")]