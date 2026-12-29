"""분석 엔진: 조회(provider) -> 종목 표/시장 상태/섹터 요약. 화면(app.py)과 분리.

provider 는 krx_direct.KrxDirect, demo_data.DemoStock, cache.CachedProvider 중 하나.
"""
from dataclasses import dataclass, field

import pandas as pd

import strategy
from scan import (INDEX_CODE, SURGE_LEVELS, assign_groups, classify_day, evaluate, fetch_sectors,
                  group_summary, load_themes, mark_leaders, recent_surge_candle, score, sort_results,
                  trading_days)

HIST_CALENDAR_DAYS = 170     # 종목 이력: 박스(최대 120거래일)와 20일선 계산에 충분한 길이


@dataclass
class Params:
    date: str                       # YYYYMMDD
    min_value: float = 500.0        # 최소 거래대금(억원)
    top: int = 30
    days: int = 5                   # 상대강도 비교 거래일 수
    crash_thr: float = -2.0         # 지수 급락일 기준(%)
    crash_within: int = 20
    surge_days: int = 20
    auto: bool = True               # 장대양봉 기준 자동 완화
    vol_mult: float = 3.0
    body_pct: float = 10.0
    min_hits: int = 3
    limit_up_pct: float = 29.0


@dataclass
class Result:
    params: Params
    base: str
    ref: str
    markets: dict = field(default_factory=dict)     # {시장: {"idx": df, "state": dict, "day_ret", "n_ret", "crashes"}}
    df: pd.DataFrame = None
    groups: pd.DataFrame = None
    hist: dict = field(default_factory=dict)        # {티커: 일봉 df}
    surge_level: tuple = (0, 0)
    funnel: dict = field(default_factory=dict)


def _s(d) -> str:
    return pd.Timestamp(d).strftime("%Y%m%d")


def analyze(provider, p: Params, progress=None) -> Result:
    days = trading_days(provider, p.date, p.days + 25)
    if len(days) < p.days + 1:
        raise ValueError("거래일 데이터를 가져오지 못했습니다. 날짜와 접속 상태를 확인하세요.")
    base, ref = days[-1], days[-1 - p.days]
    res = Result(params=p, base=base, ref=ref)
    base_ts = pd.Timestamp(base)
    start_idx = _s(base_ts - pd.Timedelta(days=HIST_CALENDAR_DAYS))

    frames = []
    for market, icode in INDEX_CODE.items():
        idx = provider.get_index_ohlcv_by_date(start_idx, base, icode)
        close = idx["종가"]
        day_ret = float((close.iloc[-1] / close.iloc[-2] - 1) * 100)
        n_ret = float((close.iloc[-1] / close.iloc[-1 - p.days] - 1) * 100)
        res.markets[market] = {
            "idx": idx, "state": strategy.market_state(idx), "day_ret": day_ret, "n_ret": n_ret,
            "crashes": strategy.crash_days(idx, p.crash_thr, within=p.crash_within)}
        today = provider.get_market_ohlcv_by_ticker(base, market)
        ref_close = provider.get_market_ohlcv_by_ticker(ref, market)["종가"]
        df = evaluate(today, ref_close, n_ret, p.min_value, day_ret)
        df["당일유형"] = [classify_day(day_ret, r, h) for r, h in zip(df["등락률"], df["고가변동률"])]
        df["시장"] = market
        frames.append(df)

    frames = [f for f in frames if len(f)]
    if not frames:
        res.df, res.groups = pd.DataFrame(), pd.DataFrame()
        return res
    df = pd.concat(frames).sort_values("거래대금(억)", ascending=False).head(p.top)
    df["종목명"] = [provider.get_market_ticker_name(t) for t in df.index]
    df["상한가"] = df["등락률"] >= p.limit_up_pct

    start_h = _s(base_ts - pd.Timedelta(days=HIST_CALENDAR_DAYS))
    for i, t in enumerate(df.index):
        res.hist[t] = provider.get_market_ohlcv_by_date(start_h, base, t)
        if progress:
            progress((i + 1) / len(df), f"{df.loc[t, '종목명']} ({i + 1}/{len(df)})")

    # 지수 급락일 기준 지표
    low_hold, crash_rel, first_surge, crash_used = [], [], [], []
    for t in df.index:
        m = res.markets[df.loc[t, "시장"]]
        h = res.hist[t]
        crashes = m["crashes"]
        cd = strategy.main_crash(m["idx"], crashes)
        crash_used.append(cd.strftime("%Y-%m-%d") if cd is not None else "")
        low_hold.append(strategy.low_holds(h, cd) if len(h) else None)
        if cd is not None and len(h) and cd in h.index and cd in m["idx"].index:
            s_ret = (h["종가"].pct_change() * 100).loc[cd]
            i_ret = (m["idx"]["종가"].pct_change() * 100).loc[cd]
            crash_rel.append(float(s_ret - i_ret))
        else:
            crash_rel.append(float("nan"))
        fs = strategy.first_surge_after(h, cd, body_pct=min(p.body_pct, 7.0)) if len(h) else None
        first_surge.append(fs.strftime("%Y-%m-%d") if fs is not None else "")
    df["급락일"] = crash_used
    df["급락일이후저점유지"] = low_hold
    df["급락일상대(%p)"] = crash_rel
    df["변곡점(첫장대양봉)"] = first_surge

    # 장대양봉 기준(자동 완화) -> 충족수
    levels = SURGE_LEVELS if p.auto else [(p.vol_mult, p.body_pct)]
    chosen = None
    for vol_mult, body_pct in levels:
        surge = pd.Series({t: recent_surge_candle(h, p.surge_days, vol_mult, body_pct) if len(h) else False
                           for t, h in res.hist.items()})
        scored = score(df, surge)
        chosen = (vol_mult, body_pct, scored)
        if int((scored["충족수"] == 3).sum()) >= p.min_hits:
            break
    vol_mult, body_pct, df = chosen
    res.surge_level = (vol_mult, body_pct)
    res.funnel = {"후보": len(df), "②상대강도": int(df["②상대강도"].sum()),
                  "③탄력성": int(df["③탄력성"].sum()), "3조건": int((df["충족수"] == 3).sum())}

    sectors = fetch_sectors(provider, base).reindex(df.index)
    df["그룹"] = assign_groups(df["종목명"], sectors, load_themes())
    df = sort_results(mark_leaders(df))
    res.df = df
    res.groups = _groups(df, p.limit_up_pct)
    return res


def _groups(df: pd.DataFrame, limit_up_pct: float) -> pd.DataFrame:
    summ = group_summary(df)
    if summ.empty:
        return summ
    strong = df[(df["등락률"] >= 5) | df["상한가"]].groupby("그룹").size()
    summ["동반강세수"] = summ["그룹"].map(strong).fillna(0).astype(int)
    return summ
