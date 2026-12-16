import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import folium
import pandas as pd
import requests
import streamlit as st
import xgboost as xgb
from streamlit_folium import st_folium

from fitur import ambil_prakiraan, bentuk_fitur
from prediktor import AMBANG, FITUR, _booster, hitung_peluang

st.set_page_config(page_title="WeatherWise AI", layout="wide")

EMAIL = "GANTI-DENGAN-EMAILMU"
TINGGI_MIN = 0.15


WILAYAH = {
    "jakarta_pusat":   (-6.1750, 106.8270),
    "jakarta_utara":   (-6.1600, 106.9000),
    "jakarta_barat":   (-6.1680, 106.7590),
    "jakarta_selatan": (-6.2615, 106.8106),
    "jakarta_timur":   (-6.2250, 106.9004),
}
KEGIATAN = {
    **dict.fromkeys(["Konser / festival outdoor", "Upacara / olahraga di lapangan terbuka",
                     "Pesta atau pernikahan di area terbuka", "Bersepeda / lari jarak jauh",
                     "Perjalanan jauh naik motor"], "sangat_rentan"),
    **dict.fromkeys(["Berangkat kerja / kuliah harian", "Piknik / olahraga di taman",
                     "Jalan-jalan keliling kota", "Wisata ke tempat terbuka",
                     "Perjalanan mobil / angkutan umum jarak jauh"], "rentan"),
    **dict.fromkeys(["Acara di dalam gedung", "Belanja di mal", "Nonton bioskop / makan di restoran",
                     "Kegiatan di rumah"], "cukup_tahan"),
}
# Hari hujan lebat per 100 hari, dari data validasi
BENAR = {"sangat_rentan": {"Rendah": 2, "Sedang": 7, "Tinggi": 48},
         "rentan": {"Rendah": 2, "Sedang": 10, "Tinggi": 48},
         "cukup_tahan": {"Rendah": 3, "Sedang": 12, "Tinggi": 48}}
# Dari 100 hari hujan lebat, berapa yang diberi level Sedang/Tinggi (data validasi)
TERTANGKAP = {"sangat_rentan": 90, "rentan": 80, "cukup_tahan": 70}
WARNA = {"Rendah": "#2e8b6f", "Sedang": "#d99a1b", "Tinggi": "#c0392b"}
IKON = {"Rendah": "🟢", "Sedang": "🟡", "Tinggi": "🔴"}
SARAN = {"Rendah": "Kegiatan bisa berjalan seperti rencana. Tetap cek lagi di hari-H.",
         "Sedang": "Siapkan payung atau jas hujan dan tempat berteduh.",
         "Tinggi": "Pertimbangkan menunda atau pindah ke dalam ruangan."}
HARI = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]

st.markdown("""<style>
.stApp{background:#f8fafc}
.block-container{max-width:1150px}
[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border-radius:12px}
.lencana{display:inline-block;padding:2px 12px;border-radius:99px;color:#fff;font-weight:600}
</style>""", unsafe_allow_html=True)

def nama(w):
    return w.replace("_", " ").title()


def tgl(d):
    return f"{HARI[d.weekday()]}, {d:%d/%m}"


def level(skor, kelompok):
    if skor < AMBANG[kelompok]:
        return "Rendah"
    return "Sedang" if skor < TINGGI_MIN else "Tinggi"


@st.cache_data(ttl=1800, show_spinner="Mengambil prakiraan...")
def prakiraan(w, hari_ini):
    df, _ = ambil_prakiraan(*WILAYAH[w])
    hasil = {}
    for k in range(4):
        d = hari_ini + timedelta(days=k)
        hujan = float(df.loc[df["time"].dt.date == d, "precipitation_sum"].iloc[0])
        hasil[d] = (hitung_peluang(bentuk_fitur(df, d)), hujan)
    return hasil


NAMA_FAKTOR = {
    "relative_humidity_2m_mean": ("Kelembapan", "%"), "dew_point_2m_mean": ("Titik embun", "°C"),
    "surface_pressure_mean": ("Tekanan udara", "hPa"), "cloud_cover_mean": ("Tutupan awan", "%"),
    "cape_mean": ("Energi pembentuk awan hujan (CAPE)", "J/kg"),
    "wind_speed_10m_max": ("Angin maksimum", "km/jam"), "wind_gusts_10m_max": ("Hembusan angin", "km/jam"),
    "hujan_lag3": ("Hujan 3 hari sebelumnya", "mm"), "hujan_lag4": ("Hujan 4 hari sebelumnya", "mm"),
    "hujan_lag5": ("Hujan 5 hari sebelumnya", "mm"),
    "hujan_roll3_lag3": ("Rata-rata hujan 3–5 hari sebelumnya", "mm"),
    "jam_hujan_lag3": ("Lama hujan 3 hari sebelumnya", "jam"),
}


def faktor_pendorong(f, n=5):
    """Kontribusi tiap masukan terhadap skor, dihitung oleh XGBoost."""
    x = xgb.DMatrix(pd.DataFrame([f])[FITUR])
    pengaruh = dict(zip(FITUR, _booster.predict(x, pred_contribs=True)[0][:-1]))
    musim = pengaruh.pop("bulan_sin", 0) + pengaruh.pop("bulan_cos", 0)
    baris = [(NAMA_FAKTOR.get(k, (k, ""))[0], f"{f[k]:.1f} {NAMA_FAKTOR.get(k, (k, ''))[1]}", v)
             for k, v in pengaruh.items()]
    baris.append(("Musim (bulan)", "-", musim))
    baris.sort(key=lambda b: abs(b[2]), reverse=True)
    return [{"Faktor": a, "Nilai": b, "Pengaruh": "Menaikkan risiko" if v > 0 else "Menurunkan risiko"}
            for a, b, v in baris[:n]]


def jarak_km(a, b):
    return 111 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0])))


@st.cache_data(ttl=86400, show_spinner="Mencari lokasi...")
def cari_lokasi(teks):
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": f"{teks}, Jakarta", "format": "json", "limit": 5},
                     headers={"User-Agent": f"WeatherWiseAI ({EMAIL})"}, timeout=20)
    r.raise_for_status()
    return [(x["display_name"], float(x["lat"]), float(x["lon"])) for x in r.json()]


hari_ini = datetime.now(ZoneInfo("Asia/Jakarta")).date()
st.sidebar.title("WeatherWise AI")
st.session_state.setdefault("menu", "Beranda")
for label, ikon in [("Beranda", ":material/home:"), ("Planner", ":material/event:"),
                    ("Model & Evaluasi", ":material/analytics:"), ("Panduan & Sumber", ":material/menu_book:")]:
    st.sidebar.button(label, icon=ikon, use_container_width=True,
                      type="primary" if st.session_state.menu == label else "secondary",
                      on_click=st.session_state.update, kwargs={"menu": label})
menu = st.session_state.menu
st.markdown(f"## {menu}")

BMKG = "Cek peringatan resmi di [BMKG](https://www.bmkg.go.id). Website ini tidak menampilkan peringatan BMKG secara otomatis."

if menu == "Beranda":
    with st.container(border=True):
        st.markdown("### Rencanakan kegiatanmu tanpa takut hujan lebat")
        st.write("Lihat risiko hujan lebat di Jakarta sebelum menentukan jadwal.")
        st.button("Coba Planner", type="primary", on_click=st.session_state.update, kwargs={"menu": "Planner"})
    st.info(BMKG)
    st.markdown("#### Masalah yang diselesaikan")
    for col, (judul, isi, sumber) in zip(st.columns(3), [
            ("Cuaca ekstrem sering terjadi", "4.691 kejadian bencana hidrometeorologi di Indonesia sepanjang 2025 (nasional, berbagai jenis bencana).", "BNPB"),
            ("Hujan Jakarta sangat musiman", "Curah hujan Januari sekitar 6,6 kali September di Stasiun Kemayoran.", "BMKG"),
            ("Informasi belum per kegiatan", "Prakiraan resmi bersifat umum per wilayah. Planner membantu menerjemahkannya per jenis kegiatan, bukan menggantikannya.", "")]):
        with col.container(border=True):
            st.markdown(f"**{judul}**")
            st.write(isi)
            if sumber:
                st.caption(f"Sumber: {sumber}")
    st.markdown("#### Cara kerja")
    st.write("Cari tempat, pilih kegiatan dan tanggal. Lalu lihat tingkat risiko. Terakhir, bandingkan tanggal lain.")
    st.markdown("#### Tiga kelompok kegiatan")
    for col, (kode, judul) in zip(st.columns(3), [("sangat_rentan", "Sangat rentan"), ("rentan", "Rentan"), ("cukup_tahan", "Cukup tahan")]):
        with col.container(border=True):
            st.markdown(f"**{judul}**")
            st.write(", ".join(k for k, g in KEGIATAN.items() if g == kode))
    st.markdown("#### Keterkaitan dengan SDG 13")
    st.write("Perubahan iklim dikaitkan dengan meningkatnya intensitas cuaca ekstrem, sehingga alat adaptasi harian menjadi relevan.")
    for col, (judul, isi) in zip(st.columns(3), [
            ("Adaptasi risiko cuaca lokal (13.1)", "Membantu warga menyesuaikan jadwal berdasarkan risiko hujan lebat di wilayahnya."),
            ("Keselamatan dan kelancaran kegiatan (13.1)", "Membantu memilih tanggal lain dan mengarahkan ke peringatan resmi BMKG."),
            ("Literasi risiko berbasis data (13.3)", "Menerjemahkan data cuaca menjadi tingkat risiko yang mudah dipahami.")]):
        with col.container(border=True):
            st.markdown(f"**{judul}**")
            st.write(isi)

if menu == "Planner":
    with st.container(border=True):
        a, b, c, d = st.columns([3, 3, 2, 1], vertical_alignment="bottom")
        teks = a.text_input("Tempat tujuan", placeholder="contoh: Grand Indonesia")
        kegiatan = b.selectbox("Kegiatan", list(KEGIATAN))
        tanggal = c.selectbox("Tanggal", [hari_ini + timedelta(days=k) for k in range(4)], format_func=tgl)
        d.button("Cek risiko", type="primary")

    titik = None
    if teks.strip():
        try:
            hasil_cari = cari_lokasi(teks.strip())
        except requests.RequestException:
            hasil_cari = []
            st.warning("Pencarian lokasi gagal. Coba lagi sebentar.")
        if hasil_cari:
            hasil_cari = [h for h in hasil_cari if any(nama(x) in h[0] for x in WILAYAH)]
        if hasil_cari:
            pilihan = st.selectbox("Hasil pencarian", hasil_cari, format_func=lambda x: x[0])
            titik = pilihan[1:]
    w = next((x for x in WILAYAH if nama(x) in pilihan[0]), None) if titik else None

    peta_col, hasil_col = st.columns([3, 2])
    data = None
    if w:
        try:
            data = prakiraan(w, hari_ini)
        except Exception as e:
            hasil_col.error(f"Prakiraan belum bisa diambil. Coba lagi. Rincian: {e}")

    peta = folium.Map(location=titik if w else [-6.21, 106.845], zoom_start=12 if w else 11,
                      tiles="OpenStreetMap")
    kelompok = KEGIATAN[kegiatan]
    if data:
        lv = level(data[tanggal][0], kelompok)
        folium.Circle(WILAYAH[w], radius=3750, color=WARNA[lv], fill=True, fill_opacity=0.3).add_to(peta)
        folium.Marker(titik, tooltip=teks).add_to(peta)
    with peta_col:
        st_folium(peta, height=460, use_container_width=True, returned_objects=[], key="peta")

    with hasil_col.container(border=True):
        if not data:
            st.write("Ketik tempat tujuan di Jakarta daratan untuk melihat risikonya." if not teks.strip()
                     else "Belum ada hasil. Coba nama tempat lain di Jakarta daratan.")
        else:
            st.markdown(f"### {nama(w)} <span class='lencana' style='background:{WARNA[lv]}'>{lv}</span>",
                        unsafe_allow_html=True)
            st.metric("Skor risiko", f"{data[tanggal][0] * 100:.0f} / 100")
            st.caption(f"Bukan persen peluang. Untuk kegiatan ini: Sedang mulai {AMBANG[kelompok] * 100:.1f}, "
                       f"Tinggi mulai {TINGGI_MIN * 100:.0f}.")
            _ = (st.warning if lv != "Rendah" else st.info)(BMKG)
            st.write(f"Untuk {kegiatan.lower()} di {nama(w)} pada {tgl(tanggal)}, risiko hujan lebat {lv.lower()}. {SARAN[lv]}")
            st.metric("Prakiraan curah hujan (Open-Meteo)", f"{data[tanggal][1]:.1f} mm")
            if lv == "Sedang" and kelompok == "sangat_rentan":
                st.info("Sedang di sini berarti tetap berjaga. Peluang hujan lebatnya belum lebih tinggi dari hari biasa.")
            st.markdown("**Seberapa akurat?**")
            st.write(f"Dari 100 hari berlevel {lv}, sekitar **{BENAR[kelompok][lv]}** benar-benar "
                     "hujan lebat (20 mm atau lebih sehari).")
            st.write(f"Dari 100 hari hujan lebat, sekitar **{TERTANGKAP[kelompok]}** berhasil "
                     "diperingatkan (Sedang atau Tinggi) untuk kegiatan ini.")
            st.caption("Diukur pada data Juli 2024 sampai Juni 2025. Akurasi untuk prakiraan "
                       "beberapa hari ke depan belum diukur dan bisa lebih rendah.")
            st.caption("Curah hujan adalah perkiraan dan bisa berbeda dari kenyataan.")
            st.caption("Berlaku untuk area sekitar, bukan titik persis.")

    if data:
        f = bentuk_fitur(ambil_prakiraan(*WILAYAH[w])[0], tanggal)
        st.markdown("#### Faktor pendorong")
        st.table(faktor_pendorong(f))
        st.caption("Lima masukan yang paling memengaruhi skor model untuk tanggal ini. Ini cara model menghitung, "
                   "bukan bukti sebab-akibat cuaca.")

    if data:
        st.markdown("#### Bandingkan tanggal")
        for col, (hari, (skor, hujan)) in zip(st.columns(4), data.items()):
            x = level(skor, kelompok)
            with col.container(border=True):
                st.markdown(f"**{tgl(hari)}**  \n{IKON[x]} {x}  \n{hujan:.1f} mm")
        terbaik = min(data, key=lambda h: data[h][0])
        urut = list(WARNA)
        if urut.index(level(data[terbaik][0], kelompok)) < urut.index(lv):
            st.success(f"Alternatif yang lebih aman: {tgl(terbaik)}.")
        else:
            st.info("Tidak ada tanggal dengan level yang lebih rendah dalam 4 hari ini.")

    if data and lv != "Rendah":
        st.markdown("#### Ide kegiatan lain di tanggal ini")
        urut = list(WARNA)
        lebih_aman = [k for k, g in KEGIATAN.items()
                      if urut.index(level(data[tanggal][0], g)) < urut.index(lv)]
        dalam = [k for k, g in KEGIATAN.items() if g == "cukup_tahan" and k != kegiatan]
        ide = [k for k in dalam if k in lebih_aman] or lebih_aman or dalam
        for k in ide[:3]:
            st.write(f"- {k} ({level(data[tanggal][0], KEGIATAN[k])})")
        if not lebih_aman:
            st.caption("Levelnya tidak lebih rendah, tetapi kegiatan ini lebih mudah terlindung dari hujan. "
                       "Perhatikan perjalanan ke sana.")

if menu == "Model & Evaluasi":
    st.markdown("### Seberapa bisa dipercaya?")
    st.write("Dari 100 hari pada tiap level, berapa yang benar-benar hujan lebat (minimal 20 mm).")
    label = {"sangat_rentan": "Sangat rentan", "rentan": "Rentan", "cukup_tahan": "Cukup tahan"}
    st.table([{"Kelompok kegiatan": label[k], **v} for k, v in BENAR.items()])
    st.caption("Diuji pada data Juli 2024 sampai Juni 2025 (satu musim hujan). Batas level Tinggi dipilih "
               "dari data yang sama, jadi hasil nyata bisa sedikit lebih rendah.")
    st.markdown("### Cara model dibuat")
    st.write("Model XGBoost menjawab satu pertanyaan: apakah suatu hari di suatu wilayah akan hujan lebat "
             "(minimal 20 mm)? Masukannya 14 fitur: kondisi atmosfer hari itu, hujan 3 sampai 5 hari "
             "sebelumnya, dan bulan.")
    st.table([{"Bagian": "Latih", "Periode": "Mar 2021 sampai Jun 2024"},
              {"Bagian": "Validasi", "Periode": "Jul 2024 sampai Jun 2025"},
              {"Bagian": "Uji akhir", "Periode": "Jul 2025 sampai Des 2026"}])
    st.markdown("### Perbandingan model")
    st.write("PR-AUC: makin tinggi, makin baik model menemukan hari hujan lebat yang jarang terjadi.")
    st.table([
        {"Model": "XGBoost", "Precision": "0,54", "Recall": "0,37", "F1": "0,44", "PR-AUC uji": "0,478", "PR-AUC validasi silang": "0,29 ± 0,12"},
        {"Model": "Random Forest", "Precision": "0,49", "Recall": "0,42", "F1": "0,45", "PR-AUC uji": "0,455", "PR-AUC validasi silang": "0,24 ± 0,11"},
        {"Model": "LSTM (14 hari)", "Precision": "0,39", "Recall": "0,41", "F1": "0,37", "PR-AUC uji": "0,356", "PR-AUC validasi silang": "0,21 ± 0,10"},
    ])
    st.caption("XGBoost dipilih karena rata-ratanya tertinggi dan paling cepat dilatih. Selisihnya dengan "
               "Random Forest kecil, masih dalam rentang variasi antar periode.")
    st.markdown("### Ambang per kelompok")
    st.table([{"Kelompok": label[k], "Mulai Sedang (skor)": f"{AMBANG[k] * 100:.1f}",
               "Hujan lebat yang diperingatkan": f"sekitar {TERTANGKAP[k]}%"} for k in label])
    st.write(f"Level Tinggi dipakai bila skor minimal {TINGGI_MIN * 100:.0f}, sama untuk semua kelompok.")
    st.markdown("### Keterbatasan")
    st.markdown("- Data hujan berasal dari Open-Meteo, bukan alat ukur di lapangan.\n"
                "- Hasil berlaku per wilayah, bukan per titik.\n"
                "- Skor model bukan peluang yang terkalibrasi.\n"
                "- Akurasi untuk 1 sampai 3 hari ke depan belum diukur terpisah.")

if menu == "Panduan & Sumber":
    st.markdown("### Cara pakai")
    st.markdown("1. Ketik tempat tujuan.\n2. Pilih alamat yang benar.\n3. Pilih kegiatan dan tanggal.\n4. Baca tingkat risiko dan bandingkan tanggal.")
    st.markdown("### Arti level")
    for x, isi in SARAN.items():
        st.write(f"{IKON[x]} **{x}**: {isi}")
    st.markdown("### Batasan sistem")
    st.write("Alat bantu perencanaan, bukan peringatan resmi. Hanya lima kota Jakarta daratan, hari ini sampai 3 hari ke depan.")
    st.markdown("### Etika dan privasi")
    st.write("Website tidak menyimpan data pribadi. Teks lokasi yang kamu cari dikirim ke layanan OpenStreetMap (Nominatim).")
    st.markdown("### Sumber")
    st.write("[Open-Meteo](https://open-meteo.com) (CC BY 4.0), BMKG, BNPB, peta © kontributor OpenStreetMap.")
    st.markdown("### Tentang")
    st.write("WeatherWise AI, proyek mata kuliah AI oleh Kelompok 9, mendukung SDG 13 (Target 13.1 dan 13.3).")

st.divider()
st.caption("Data cuaca: Open-Meteo (CC BY 4.0). Alat bantu perencanaan, bukan peringatan resmi BMKG. Kelompok 9.")