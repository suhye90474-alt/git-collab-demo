"""김종봉 방식 판단 로직 (순수 함수 모음) - 화면(app.py)과 분리해 테스트할 수 있게 함.

일봉 DataFrame 규약: 일자 오름차순 DatetimeIndex, 컬럼 시가/고가/저가/종가/거래량.
"""
import pandas as pd


def market_state(idx: pd.DataFrame, ma_days: int = 20, high_days: int = 63) -> dict:
    """지수 상승 전환 변곡점: (1) 20일선 위 (2) 직전 3개월(63거래일) 전고점 돌파(윗꼬리 시도 포함).

    신호: green=두 조건 충족 + 종가 안착, yellow=충족했지만 윗꼬리 시도뿐, red=미충족.
    """
    if len(idx) < ma_days + 2:
        return {"ok": False, "message": "지수 데이터가 부족합니다."}
    close, high = idx["종가"], idx["고가"]
    ma = close.rolling(ma_days).mean().iloc[-1]
    prior = high.iloc[-1 - high_days:-1]
    prior_high = float(prior.max())
    last = float(close.iloc[-1])
    above_ma = bool(last > ma)
    tried = bool(high.iloc[-1] >= prior_high)       # 윗꼬리 포함 돌파 시도
    settled = bool(last >= prior_high)               # 종가 안착
    if above_ma and tried and settled:
        signal = "green"
    elif above_ma and tried:
        signal = "yellow"
    else:
        signal = "red"
    return {
        "ok": True, "signal": signal, "close": last, "ma": float(ma), "prior_high": prior_high,
        "above_ma": above_ma, "breakout_try": tried, "breakout_settled": settled,
        "to_ma_pct": (last / ma - 1) * 100, "to_high_pct": (last / prior_high - 1) * 100,
        "high_days": min(high_days, len(prior)),
    }


def crash_days(idx: pd.DataFrame, thr: float = -2.0, low_days: int = 20, within: int = 20) -> list:
    """지수 급락일: 하루 등락률 <= thr(%) 이거나, 종가가 직전 low_days 거래일 최저가를 깬 날(전저점 이탈).

    최근 within 거래일 안의 날짜만 돌려준다.
    """
    close = idx["종가"]
    ret = close.pct_change() * 100
    prior_low = idx["저가"].rolling(low_days).min().shift(1)
    crash = (ret <= thr) | (close < prior_low)
    return list(crash.tail(within)[lambda s: s].index)


def main_crash(idx: pd.DataFrame, crashes: list):
    """급락일 후보 중 하락폭이 가장 큰 날(같으면 최근). 후보가 없으면 None. 이 날을 차트의 세로선 기준으로 쓴다."""
    if not crashes:
        return None
    ret = idx["종가"].pct_change()
    return min(crashes, key=lambda d: (ret.loc[d], -d.value))


def low_holds(stock: pd.DataFrame, crash_date, tol: float = 0.01):
    """지수 급락일 이후 종목이 급락일 저가를 깨지 않았는지 (tol 만큼은 허용). 판단 불가면 None."""
    if crash_date is None or crash_date not in stock.index:
        return None
    ref_low = float(stock.loc[crash_date, "저가"])
    after_low = float(stock.loc[crash_date:, "저가"].min())
    return bool(after_low >= ref_low * (1 - tol))


def first_surge_after(stock: pd.DataFrame, crash_date, body_pct: float = 7.0, vol_mult: float = 2.0,
                      break_days: int = 10):
    """시세 시작점: 급락일 이후 처음 나온 '거래량 동반 장대양봉 + 직전 박스 상단 돌파'. 없으면 None."""
    if crash_date is None or crash_date not in stock.index:
        return None
    ret = stock["종가"].pct_change() * 100
    avg_vol = stock["거래량"].rolling(20, min_periods=5).mean().shift(1)
    prior_high = stock["고가"].rolling(break_days).max().shift(1)
    ok = ((stock["종가"] > stock["시가"]) & (ret >= body_pct) & (stock["거래량"] >= avg_vol * vol_mult)
          & (stock["종가"] > prior_high))
    after = ok.loc[crash_date:].iloc[1:]
    hit = after[after]
    return hit.index[0] if len(hit) else None


def box(stock: pd.DataFrame, days: int = 60) -> dict:
    """박스권 3선: 최근 days 거래일의 고점(저항) / 저점(지지) / 중간선."""
    w = stock.tail(days)
    hi, lo = float(w["고가"].max()), float(w["저가"].min())
    return {"high": hi, "low": lo, "mid": (hi + lo) / 2, "width_pct": (hi / lo - 1) * 100 if lo else 0.0}


def trade_plan(bx: dict, price: float, near_low_pct: float = 2.0, tp1: float = 10.0, tp2: float = 20.0) -> dict:
    """박스 기반 매매 계획.

    분할 매수: 1차=중간선, 2차=하단 지지선 부근(저점 +near_low_pct%) 각 50%.
    손절: 박스 저점 이탈. 익절: 평균단가 +tp1% 에서 절반, +tp2% 에서 나머지 절반.
    """
    e1, e2 = bx["mid"], bx["low"] * (1 + near_low_pct / 100)
    avg = (e1 + e2) / 2
    stop = bx["low"]
    risk = (avg - stop) / avg * 100
    if price < stop:
        status = "박스 저점 이탈 - 손절선 아래입니다. 관망"
    elif price <= e2:
        status = "하단 지지선 부근 - 2차 매수 구간"
    elif price <= e1:
        status = "중간선 아래 - 1차 매수 구간"
    elif price < bx["high"]:
        status = "중간선 위 - 추격하지 말고 눌림 대기"
    else:
        status = "박스 상단 돌파 구간 - 돌파 안착 확인, 추격 주의"
    notes = []
    if bx["width_pct"] < 8:
        notes.append("박스 폭이 좁아(8% 미만) 손익비가 나쁩니다.")
    if risk < 1:
        notes.append("평균단가와 손절선이 거의 같아 의미 있는 손절폭이 아닙니다.")
    return {"entry1": e1, "entry2": e2, "avg": avg, "stop": stop, "risk_pct": risk,
            "tp1": avg * (1 + tp1 / 100), "tp2": avg * (1 + tp2 / 100),
            "rr1": tp1 / risk if risk > 0 else float("inf"), "status": status, "notes": notes,
            "position_pct": (price - bx["low"]) / (bx["high"] - bx["low"]) * 100 if bx["high"] > bx["low"] else 0.0}
