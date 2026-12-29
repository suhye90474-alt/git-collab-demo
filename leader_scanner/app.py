"""주도주 스캐너 웹 화면 (Streamlit).  실행:  run_web.bat  또는  python -m streamlit run app.py"""
import os
import sys
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import strategy                       # noqa: E402
from engine import Params, analyze    # noqa: E402

VALUE_OPTIONS = [2, 10, 30, 50, 100, 200, 300, 500, 700, 1000, 1500, 2000, 3000, 5000]
DEMO_DATE = date(2026, 12, 28)

st.set_page_config(page_title="주도주 스캐너", page_icon="📈", layout="wide")


@st.cache_resource
def get_provider(demo: bool):
    if demo:
        from demo_data import DemoStock
        return DemoStock()
    from cache import CachedProvider
    from krx_direct import KrxDirect
    return CachedProvider(KrxDirect(), os.path.join(HERE, ".cache"))


def won(v) -> str:
    return f"{v:,.0f}"


# ------------------------------------------------------------------ 사이드바
with st.sidebar:
    st.header("조건")
    demo = st.toggle("데모 데이터로 보기 (KRX 접속 안 함)", value=False,
                     help="가짜 데이터로 화면만 확인합니다. 실제 종목·가격이 아닙니다.")
    day = st.date_input("분석 날짜", value=DEMO_DATE if demo else date.today(),
                        max_value=DEMO_DATE if demo else date.today())
    min_value = st.select_slider("최소 거래대금 (억원)", options=VALUE_OPTIONS, value=500)
    top = st.slider("검사할 상위 종목 수", 10, 100, 30, 5,
                    help="종목마다 일봉을 조회합니다. 많이 늘리면 KRX 가 접속을 제한할 수 있습니다.")
    days = st.slider("상대강도 비교 기간 (거래일)", 3, 20, 5)
    crash_thr = st.slider("지수 급락일 기준 (일 등락률 %)", -6.0, -1.0, -2.0, 0.5)
    with st.expander("장대양봉 기준"):
        auto = st.checkbox("충족 종목이 적으면 자동 완화", value=True)
        vol_mult = st.slider("거래량 배수 (직전 20일 평균 대비)", 1.0, 5.0, 3.0, 0.5)
        body_pct = st.slider("최소 상승률 (%)", 3.0, 15.0, 10.0, 0.5)
    st.header("매매 계획")
    box_days = st.slider("박스권 기간 (거래일)", 20, 120, 60, 5)
    cash_pct = st.slider("시장 신호 미충족 시 현금 비중 (%)", 0, 80, 30, 5)
    tp1 = st.slider("1차 익절 (+%, 절반 매도)", 5, 30, 10)
    tp2 = st.slider("2차 익절 (+%, 나머지 절반)", 10, 60, 20)
    run = st.button("분석 실행", type="primary", width="stretch")
    if not demo and st.button("저장된 조회 캐시 지우기", width="stretch"):
        n = get_provider(False).clear()
        st.toast(f"캐시 {n}개를 지웠습니다.")

st.title("📈 주도주 스캐너")
if demo:
    st.warning("데모 데이터입니다. 화면 구성을 확인하기 위한 가짜 데이터이며 실제 종목·가격이 아닙니다.")

if run:
    params = Params(date=day.strftime("%Y%m%d"), min_value=float(min_value), top=top, days=days,
                    crash_thr=crash_thr, auto=auto, vol_mult=vol_mult, body_pct=body_pct)
    bar = st.progress(0.0, text="조회 준비 중...")
    try:
        st.session_state["res"] = analyze(get_provider(demo), params,
                                          progress=lambda f, msg: bar.progress(f, text=msg))
        st.session_state["res_demo"] = demo
    except Exception as e:                       # KRX 차단/형식 변경/네트워크 등
        bar.empty()
        st.error(f"데이터를 가져오지 못했습니다: {type(e).__name__}: {e}")
        st.info("짧은 시간에 많이 조회하면 KRX 가 IP 를 하루 동안 막을 수 있습니다. "
                "`pip install -U finance-datareader` 로 최신판을 쓰고, 상위 종목 수를 줄여 보세요.")
        st.stop()
    bar.empty()

res = st.session_state.get("res")
if res is None:
    st.info("왼쪽에서 날짜와 조건을 정하고 **분석 실행**을 누르세요. 처음이면 '데모 데이터로 보기'를 켜서 화면을 먼저 살펴볼 수 있습니다.")
    st.stop()

p = res.params
tab_mkt, tab_scan, tab_sector, tab_detail = st.tabs(
    ["① 시장 상태", "② 종목 스캔", "③ 섹터·대장주", "④ 종목 상세·매매 계획"])


# ------------------------------------------------------------------ ① 시장 상태
def index_chart(m: dict, name: str) -> go.Figure:
    idx, state = m["idx"].tail(120), m["state"]
    ma = m["idx"]["종가"].rolling(20).mean().loc[idx.index]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=idx.index, y=idx["종가"], name="종가", line=dict(width=2)))
    fig.add_trace(go.Scatter(x=idx.index, y=ma, name="20일선", line=dict(width=1.5, dash="dot")))
    if state.get("ok"):
        fig.add_hline(y=state["prior_high"], line_dash="dash", annotation_text=f"직전 {state['high_days']}일 전고점")
    for c in m["crashes"]:
        if c in idx.index:
            fig.add_vline(x=c.timestamp() * 1000, line_color="red", opacity=0.4)
    fig.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10), title=f"{name} (빨간 세로선 = 급락일)")
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    return fig


with tab_mkt:
    st.caption(f"분석일 {res.base}  ·  지수가 20일선 위에 있고, 직전 3개월 전고점을 돌파(윗꼬리 시도 포함)하면 본격 투입 구간으로 봅니다.")
    cols = st.columns(2)
    for col, (name, m) in zip(cols, res.markets.items()):
        with col:
            s = m["state"]
            st.subheader(f"{name}  {s.get('close', 0):,.2f}")
            st.caption(f"당일 {m['day_ret']:+.2f}%  ·  {p.days}일 {m['n_ret']:+.2f}%")
            if not s.get("ok"):
                st.warning(s.get("message", "데이터 부족"))
                continue
            check = lambda ok: "✅" if ok else "❌"
            st.markdown(
                f"- {check(s['above_ma'])} 20일선 위 (20일선 {s['ma']:,.2f}, {s['to_ma_pct']:+.2f}%)\n"
                f"- {check(s['breakout_try'])} 전고점 돌파 시도 (전고점 {s['prior_high']:,.2f}, 종가 대비 {s['to_high_pct']:+.2f}%)\n"
                f"- {check(s['breakout_settled'])} 종가 안착")
            if s["signal"] == "green":
                st.success("투입 변곡점 충족: 주도 섹터 비중을 늘려도 되는 구간입니다.")
            elif s["signal"] == "yellow":
                st.warning(f"돌파를 시도했지만 종가 안착 전입니다. 안착 확인 전까지 현금 {cash_pct}% 이상 유지.")
            else:
                st.error(f"변곡점 조건 미충족: 현금 {cash_pct}% 이상 유지하고 방어적으로 대응합니다.")
            st.plotly_chart(index_chart(m, name), width="stretch")
            if m["crashes"]:
                st.caption("최근 급락일: " + ", ".join(c.strftime("%m-%d") for c in m["crashes"]))

# ------------------------------------------------------------------ ② 종목 스캔
SCAN_COLS = ["그룹", "대장", "시장", "종목명", "등락률", "거래대금(억)", "고가변동률", "Nd수익률", "상대강도",
             "급락일이후저점유지", "급락일상대(%p)", "변곡점(첫장대양봉)", "최근장대양봉", "상한가", "당일유형", "충족수"]


def scan_table(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["대장"] = out["대장"].map({True: "★", False: ""})
    for c in ("급락일이후저점유지", "최근장대양봉", "상한가"):
        out[c] = out[c].map({True: "O", False: "", None: "-"}).fillna("-")
    out = out[SCAN_COLS]
    out[out.select_dtypes("number").columns] = out.select_dtypes("number").round(2)
    return out.rename(columns={"Nd수익률": f"{p.days}일수익률", "상대강도": f"{p.days}일상대강도(%p)"})


with tab_scan:
    if res.df is None or res.df.empty:
        st.warning(f"거래대금 {p.min_value:,.0f}억 이상인 종목이 없습니다. 왼쪽에서 최소 거래대금을 낮춰 보세요.")
    else:
        f = res.funnel
        st.caption(f"장대양봉 기준: 거래량 {res.surge_level[0]:g}배 · 상승 {res.surge_level[1]:g}% 이상"
                   + ("  (충족 종목이 적어 자동 완화)" if res.surge_level != (p.vol_mult, p.body_pct) else "")
                   + f"   |   후보 {f['후보']}개 → ②상대강도 {f['②상대강도']}개, ③탄력성 {f['③탄력성']}개, 3조건 모두 {f['3조건']}개")
        view = st.radio("표시", ["3조건 모두 충족", "충족수 2 이상", "전체"], horizontal=True, index=1)
        need = {"3조건 모두 충족": 3, "충족수 2 이상": 2, "전체": 0}[view]
        shown = res.df[res.df["충족수"] >= need]
        st.dataframe(scan_table(shown), width="stretch", hide_index=False,
                     column_config={"등락률": st.column_config.NumberColumn(format="%.2f%%"),
                                    "거래대금(억)": st.column_config.NumberColumn(format="%,.0f"),
                                    "고가변동률": st.column_config.NumberColumn(format="%.2f%%")})
        st.caption("정렬: 충족수 내림차순 → 등락률 내림차순 · ★ = 그룹 대장(그날 지수보다 강한 종목 중 거래대금 1위)")
        st.download_button("표를 CSV 로 저장", res.df.to_csv(encoding="utf-8-sig").encode("utf-8-sig"),
                           file_name=f"leaders_{res.base}.csv", mime="text/csv")

# ------------------------------------------------------------------ ③ 섹터·대장주
with tab_sector:
    if res.groups is None or res.groups.empty:
        st.info("표시할 섹터가 없습니다.")
    else:
        st.caption("거래대금 상위 종목을 테마(`themes.json`) 또는 KRX 업종으로 묶었습니다. 같은 그룹에서 "
                   "**동반강세수**(등락률 5% 이상 또는 상한가)가 2~3개 이상이면 섹터 시세로 봅니다.")
        st.dataframe(res.groups, width="stretch", hide_index=True,
                     column_config={"대장등락률": st.column_config.NumberColumn(format="%.2f%%"),
                                    "1위등락률": st.column_config.NumberColumn(format="%.2f%%"),
                                    "대장거래대금(억)": st.column_config.NumberColumn(format="%,.0f")})
        g = st.selectbox("그룹 구성 종목 보기", list(res.groups["그룹"]))
        st.dataframe(scan_table(res.df[res.df["그룹"] == g].sort_values("거래대금(억)", ascending=False)),
                     width="stretch")

# ------------------------------------------------------------------ ④ 종목 상세·매매 계획
with tab_detail:
    if res.df is None or res.df.empty:
        st.info("분석된 종목이 없습니다.")
        st.stop()
    labels = {f"{r['종목명']} ({t})  ·  충족 {r['충족수']}": t for t, r in res.df.iterrows()}
    t = labels[st.selectbox("종목", list(labels))]
    row = res.df.loc[t]
    h = res.hist.get(t)
    if h is None or len(h) < 25:
        st.warning("이 종목의 일봉 데이터가 부족합니다.")
        st.stop()
    m = res.markets[row["시장"]]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("종가", won(h["종가"].iloc[-1]), f"{row['등락률']:+.2f}%")
    c2.metric("거래대금", f"{row['거래대금(억)']:,.0f}억")
    c3.metric(f"{p.days}일 상대강도", f"{row['상대강도']:+.2f}%p")
    c4.metric("급락일 이후 저점 유지",
              {True: "유지 ✅", False: "이탈 ❌"}.get(row["급락일이후저점유지"], "-"), row["급락일"] or None, delta_color="off")

    bx = strategy.box(h, box_days)
    with st.expander("박스권 직접 수정"):
        use_manual = st.checkbox("직접 입력 사용", key=f"manual_{t}")
        b1, b2 = st.columns(2)
        hi = b1.number_input("박스 고점(저항)", value=float(round(bx["high"])), key=f"hi_{t}_{box_days}")
        lo = b2.number_input("박스 저점(지지)", value=float(round(bx["low"])), key=f"lo_{t}_{box_days}")
        if use_manual and hi > lo > 0:
            bx = {"high": hi, "low": lo, "mid": (hi + lo) / 2, "width_pct": (hi / lo - 1) * 100}
    price = float(h["종가"].iloc[-1])
    plan = strategy.trade_plan(bx, price, tp1=tp1, tp2=tp2)

    show_days = st.slider("차트 표시 기간 (거래일)", 30, min(len(h), 150), min(len(h), 90), 5)
    w = h.tail(show_days)
    ma20 = h["종가"].rolling(20).mean().loc[w.index]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.68, 0.32], vertical_spacing=0.04,
                        subplot_titles=("일봉 · 박스권 3선", "지수 대비 (시작일=100)"))
    fig.add_trace(go.Candlestick(x=w.index, open=w["시가"], high=w["고가"], low=w["저가"], close=w["종가"],
                                 name="일봉", increasing_line_color="#d62728", decreasing_line_color="#1f77b4"), 1, 1)
    fig.add_trace(go.Scatter(x=w.index, y=ma20, name="20일선", line=dict(width=1.2, dash="dot")), 1, 1)
    for y, nm, colr in ((bx["high"], "고점(저항)", "#d62728"), (bx["mid"], "중간선", "#7f7f7f"),
                        (bx["low"], "저점(지지·손절)", "#1f77b4")):
        fig.add_hline(y=y, line_dash="dash", line_color=colr, annotation_text=f"{nm} {won(y)}", row=1, col=1)
    for c in m["crashes"]:
        if c in w.index:
            fig.add_shape(type="line", x0=c, x1=c, y0=0, y1=1, xref="x", yref="paper",
                          line=dict(color="red", width=1, dash="dot"))
    if row["변곡점(첫장대양봉)"]:
        d = pd.Timestamp(row["변곡점(첫장대양봉)"])
        if d in w.index:
            fig.add_trace(go.Scatter(x=[d], y=[w.loc[d, "저가"] * 0.97], mode="markers+text", text=["변곡점"],
                                     textposition="bottom center", marker=dict(symbol="triangle-up", size=12, color="green"),
                                     name="변곡점"), 1, 1)
    idx_c = m["idx"]["종가"].reindex(w.index).ffill()
    fig.add_trace(go.Scatter(x=w.index, y=w["종가"] / w["종가"].iloc[0] * 100, name="종목"), 2, 1)
    fig.add_trace(go.Scatter(x=w.index, y=idx_c / idx_c.iloc[0] * 100, name=f"{row['시장']} 지수"), 2, 1)
    fig.update_layout(height=640, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=40, b=10),
                      legend=dict(orientation="h", y=1.08))
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    st.plotly_chart(fig, width="stretch")
    st.caption("빨간 점선 = 지수 급락일 · 초록 ▲ = 급락일 이후 첫 거래량 동반 장대양봉(변곡점 후보)")

    st.subheader("매매 계획 (박스권 기준)")
    st.info(f"**현재 위치:** {plan['status']}  (박스 안 위치 {plan['position_pct']:.0f}%, 박스 폭 {bx['width_pct']:.1f}%)")
    for n in plan["notes"]:
        st.warning(n)
    avg = plan["avg"]
    steps = pd.DataFrame([
        ("1차 매수 (중간선)", plan["entry1"]), ("2차 매수 (하단 지지선 +2%)", plan["entry2"]),
        ("평균 단가 (50:50 가정)", avg), ("손절 (박스 저점 이탈)", plan["stop"]),
        (f"1차 익절 +{tp1}% (절반 매도)", plan["tp1"]), (f"2차 익절 +{tp2}% (나머지 절반)", plan["tp2"]),
    ], columns=["구분", "가격"])
    steps["평단 대비"] = [f"{(v / avg - 1) * 100:+.1f}%" for v in steps["가격"]]
    steps["가격"] = steps["가격"].map(won)
    st.dataframe(steps, hide_index=True, width="stretch")
    st.caption(f"손절폭(평단→손절선) {plan['risk_pct']:.1f}% · 손익비(1차 익절/손절폭) {plan['rr1']:.1f}배  ·  "
               "손절은 박스 저점을 종가로 이탈하면 예외 없이 실행합니다. 모든 수치는 참고용이며 투자 책임은 본인에게 있습니다.")
