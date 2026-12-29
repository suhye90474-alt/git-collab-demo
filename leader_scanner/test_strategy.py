import numpy as np
import pandas as pd

import strategy


def _idx(closes, highs=None, lows=None):
    d = pd.bdate_range("2026-01-01", periods=len(closes))
    c = pd.Series(closes, index=d, dtype=float)
    return pd.DataFrame({"시가": c, "고가": highs if highs is not None else c * 1.002,
                         "저가": lows if lows is not None else c * 0.998, "종가": c, "거래량": 1000.0}, index=d)


def test_market_state_green_yellow_red():
    base = [100.0] * 80
    green = _idx(base[:-1] + [110])                 # 20일선 위 + 전고점(100.2) 돌파 안착
    assert strategy.market_state(green)["signal"] == "green"
    yellow = _idx(base[:-1] + [100.1], highs=[100.2] * 79 + [101])   # 윗꼬리만 돌파, 종가는 전고점 아래
    s = strategy.market_state(yellow)
    assert s["above_ma"] and s["breakout_try"] and not s["breakout_settled"] and s["signal"] == "yellow"
    red = _idx(base[:-1] + [90])
    assert strategy.market_state(red)["signal"] == "red"
    assert strategy.market_state(_idx([100.0] * 10))["ok"] is False


def test_crash_days_and_main_crash():
    c = [100.0] * 30
    c[20] = 96.0                                     # -4%
    c[25] = 97.5                                     # 전저점은 안 깨지만 -?%
    idx = _idx(c)
    crashes = strategy.crash_days(idx, thr=-2.0, within=20)
    assert idx.index[20] in crashes
    assert strategy.main_crash(idx, crashes) == idx.index[20]    # 가장 큰 하락일
    assert strategy.main_crash(idx, []) is None


def test_low_holds_and_first_surge():
    n = 40
    d = pd.bdate_range("2026-01-01", periods=n)
    close = np.full(n, 100.0)
    open_ = close.copy()
    vol = np.full(n, 1000.0)
    close[22], open_[22], vol[22] = 115.0, 100.0, 5000.0         # 급락일(20) 뒤 거래량 동반 장대양봉
    close[23:] = 116.0
    open_[23:] = 116.0
    df = pd.DataFrame({"시가": open_, "고가": np.maximum(open_, close) * 1.01,
                       "저가": np.minimum(open_, close) * 0.99, "종가": close, "거래량": vol}, index=d)
    assert strategy.low_holds(df, d[20]) is True
    assert strategy.first_surge_after(df, d[20]) == d[22]
    assert strategy.first_surge_after(df, d[30]) is None
    df.loc[d[30], "저가"] = 50                                    # 저점 이탈
    assert strategy.low_holds(df, d[20]) is False
    assert strategy.low_holds(df, None) is None


def test_box_and_trade_plan():
    d = pd.bdate_range("2026-01-01", periods=30)
    df = pd.DataFrame({"시가": 100.0, "고가": np.r_[np.full(29, 120.0), 120.0], "저가": np.r_[np.full(29, 100.0), 100.0],
                       "종가": 110.0, "거래량": 1.0}, index=d)
    bx = strategy.box(df, 60)
    assert (bx["high"], bx["low"], bx["mid"]) == (120.0, 100.0, 110.0)
    plan = strategy.trade_plan(bx, price=115.0)
    assert plan["entry1"] == 110.0 and abs(plan["entry2"] - 102.0) < 1e-9
    assert plan["stop"] == 100.0 and abs(plan["avg"] - 106.0) < 1e-9
    assert abs(plan["tp1"] - 106.0 * 1.10) < 1e-9 and abs(plan["tp2"] - 106.0 * 1.20) < 1e-9
    assert "추격" in plan["status"]
    assert "손절" in strategy.trade_plan(bx, price=95.0)["status"]
    assert "2차" in strategy.trade_plan(bx, price=101.0)["status"]
    narrow = strategy.trade_plan({"high": 103.0, "low": 100.0, "mid": 101.5, "width_pct": 3.0}, 102.0)
    assert narrow["notes"]
