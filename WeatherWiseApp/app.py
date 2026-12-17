import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import folium
import requests
import streamlit as st
from streamlit_folium import st_folium

from fitur import ambil_prakiraan, bentuk_fitur
from prediktor import AMBANG, hitung_peluang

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
TERTANGKAP = {"sangat_rentan": 92.8, "rentan": 78.3, "cukup_tahan": 68.4}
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

if menu == "Beranda":
    with st.container(border=True):
        st.markdown("### Cek risiko hujan lebat sebelum berkegiatan di Jakarta")
        st.write("Buka menu Planner, ketik tempat tujuan, lalu pilih kegiatan dan tanggal.")
    for col, (judul, isi) in zip(st.columns(3), [
            ("1. Pilih tempat", "Lima kota administrasi Jakarta daratan."),
            ("2. Pilih kegiatan dan hari", "Hari ini sampai 3 hari ke depan."),
            ("3. Lihat risikonya", "Rendah, Sedang, atau Tinggi, beserta hari alternatif.")]):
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
            st.write(SARAN[lv])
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
    st.markdown("### Ambang per kelompok")
    st.table([{"Kelompok": label[k], "Ambang skor": f"{AMBANG[k]:.1%}",
               "Hujan lebat yang diperingatkan": f"sekitar {TERTANGKAP[k]}%"} for k in label])
    st.write(f"Level Tinggi dipakai bila skor minimal {TINGGI_MIN:.0%}, sama untuk semua kelompok.")
    st.markdown("### Keterbatasan")
    st.markdown("- Data hujan berasal dari Open-Meteo, bukan alat ukur di lapangan.\n"
                "- Hasil berlaku per wilayah, bukan per titik.\n"
                "- Skor model bukan peluang yang terkalibrasi.\n"
                "- Akurasi untuk 1 sampai 3 hari ke depan belum diukur terpisah.")

if menu == "Panduan & Sumber":
    st.markdown("### Arti level")
    for x, isi in SARAN.items():
        st.write(f"{IKON[x]} **{x}**: {isi}")
    st.markdown("### Sumber data")
    st.write("Data cuaca: [Open-Meteo](https://open-meteo.com) (CC BY 4.0). Peta dan pencarian lokasi: "
             "© kontributor OpenStreetMap.")
    st.write("Untuk peringatan resmi, cek [BMKG](https://www.bmkg.go.id).")
