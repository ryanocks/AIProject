from app import WILAYAH
from fitur import ambil_prakiraan

for nama, (lat, lon) in WILAYAH.items():
    print(nama, ambil_prakiraan(lat, lon)[1])