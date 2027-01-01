"""Screener saham IDX: Heikin Ashi 3 bulan. Jalankan: streamlit run screener_ha_idx.py"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

DEFAULT = ("AALI ACES ADMR ADRO AKRA AMMN AMRT ANTM ARTO ASII BBCA BBNI BBRI BBTN BMRI BRIS BRPT "
           "BUKA CPIN CTRA ERAA ESSA EXCL GOTO HRUM ICBP INCO INDF INKP ISAT ITMG JPFA JSMR KLBF "
           "MAPI MBMA MDKA MEDC MIKA PGAS PGEO PTBA SIDO SMGR SMRA TLKM TOWR UNTR UNVR WIFI")

def heikin_ashi(q: pd.DataFrame) -> pd.DataFrame:
    close = (q.Open + q.High + q.Low + q.Close) / 4
    opens = [(q.Open.iloc[0] + q.Close.iloc[0]) / 2]
    for i in range(1, len(q)):
        opens.append((opens[-1] + close.iloc[i - 1]) / 2)
    ha = pd.DataFrame({"Open": opens, "Close": close}, index=q.index)
    ha["High"] = pd.concat([q.High, ha.Open, ha.Close], axis=1).max(axis=1)
    ha["Low"] = pd.concat([q.Low, ha.Open, ha.Close], axis=1).min(axis=1)
    return ha

def kuartalan(bulanan: pd.DataFrame, berjalan: bool) -> pd.DataFrame:
    q = bulanan.dropna(subset=["Close"]).resample("QS").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    if not berjalan:  # buang kuartal yang belum selesai
        sekarang = pd.Timestamp.now(tz="Asia/Jakarta").tz_localize(None).to_period("Q").start_time
        q = q[q.index.tz_localize(None) < sekarang]
    return q

def sinyal(ha: pd.DataFrame):
    hijau = (ha.Close > ha.Open).tolist()
    n = 0
    for g in reversed(hijau):
        if not g:
            break
        n += 1
    label = {0: "Tidak ada", 1: "Pantau (1 hijau)", 2: "ENTRY"}.get(n, "Sudah hijau lanjutan")
    return label, n

@st.cache_data(ttl=3600, show_spinner="Mengambil data harga...")
def unduh(kode: tuple):
    return yf.download([k + ".JK" for k in kode], period="10y", interval="1mo",
                       auto_adjust=True, group_by="ticker", progress=False)

st.set_page_config(page_title="Screener HA 3 Bulan", layout="wide")
st.title("Screener Heikin Ashi 3 bulan, saham IDX")

with st.sidebar:
    teks = st.text_area("Kode saham (pisahkan spasi atau koma)", DEFAULT, height=200)
    file = st.file_uploader("Atau unggah CSV (kolom pertama = kode)", type="csv")
    berjalan = st.checkbox("Sertakan kuartal berjalan (sinyal bisa berubah)")
    min_nilai = st.number_input("Min. rata-rata transaksi harian (Rp miliar)", 0.0, value=5.0)
    jalankan = st.button("Jalankan screening", type="primary")

if jalankan:
    mentah = pd.read_csv(file).iloc[:, 0].astype(str) if file else teks.replace(",", " ").split()
    kode = tuple(dict.fromkeys(k.upper().strip().removesuffix(".JK") for k in mentah))
    data = unduh(kode)
    hasil, grafik, gagal = [], {}, []
    for k in kode:
        try:
            bulanan = data[k + ".JK"].dropna(subset=["Close"])
            q = kuartalan(bulanan, berjalan)
            if len(q) < 4:
                raise ValueError("data kurang")
        except (KeyError, ValueError):
            gagal.append(k)
            continue
        ha = heikin_ashi(q)
        label, n = sinyal(ha)
        tiga = bulanan.tail(4).iloc[:-1]  # 3 bulan penuh terakhir (perkiraan)
        nilai = (tiga.Close * tiga.Volume).mean() / 21 / 1e9
        hasil.append({"Kode": k, "Sinyal": label, "Candle hijau beruntun": n,
                      "Kuartal terakhir": str(q.index[-1].to_period("Q")),
                      "Harga terakhir": round(bulanan.Close.iloc[-1]),
                      "Transaksi/hari (Rp M)": round(nilai, 1)})
        grafik[k] = ha
    st.session_state.hasil = (pd.DataFrame(hasil), grafik, gagal)

if "hasil" not in st.session_state:
    st.info("Atur daftar saham di sidebar, lalu tekan Jalankan screening.")
    st.stop()

df, grafik, gagal = st.session_state.hasil
if gagal:
    st.warning("Data tidak tersedia atau kurang dari 4 kuartal: " + ", ".join(gagal))
if df.empty:
    st.error("Tidak ada data. Periksa kode saham dan koneksi internet, lalu coba lagi.")
    st.stop()

df = df[df["Transaksi/hari (Rp M)"] >= min_nilai].sort_values(
    ["Candle hijau beruntun", "Transaksi/hari (Rp M)"], ascending=False)
pilih = st.multiselect("Tampilkan sinyal", ["ENTRY", "Pantau (1 hijau)", "Sudah hijau lanjutan", "Tidak ada"], ["ENTRY"])
tampil = df[df.Sinyal.isin(pilih)]
st.metric("Saham dengan sinyal entry", int((df.Sinyal == "ENTRY").sum()))
st.dataframe(tampil, hide_index=True, width="stretch")
st.download_button("Unduh hasil (CSV)", tampil.to_csv(index=False), "screening_ha.csv")

if not df.empty:
    k = st.selectbox("Grafik Heikin Ashi", (tampil if not tampil.empty else df).Kode)
    h = grafik[k].tail(20)
    fig = go.Figure(go.Candlestick(x=[str(p) for p in h.index.to_period("Q")], open=h.Open,
                                   high=h.High, low=h.Low, close=h.Close))
    fig.update_layout(xaxis_rangeslider_visible=False, height=450)
    st.plotly_chart(fig, width="stretch")
