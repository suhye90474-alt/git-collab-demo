"""가짜(데모) 시장 데이터 - KRX 에 접속하지 않고 화면을 확인하기 위한 것. 실제 종목/가격이 아닙니다.

krx_direct.KrxDirect 와 같은 메서드를 가진다. 지수에 급락일이 하나 있고, 그날 버틴 뒤
거래량을 동반한 장대양봉이 나오는 '주도주'가 몇 개 섞여 있다.
"""
import numpy as np
import pandas as pd

SECTORS = ["전기전자", "화학", "의약품", "IT 서비스", "기계·장비", "운송장비·부품"]


class DemoStock:
    def __init__(self, end="2026-12-28", days=200, seed=7):
        rng = np.random.default_rng(seed)
        self.dates = pd.bdate_range(end=end, periods=days)
        n = len(self.dates)
        self.crash_at = n - 12

        def idx_returns(drift, vol):
            r = rng.normal(drift, vol, n)
            r[self.crash_at] = -0.045
            r[self.crash_at + 1:self.crash_at + 6] += 0.006
            return r

        self._idx_ret = {"KOSPI": idx_returns(0.0004, 0.005), "KOSDAQ": idx_returns(0.0003, 0.007)}
        self._index = {}
        for name, start in (("KOSPI", 6000.0), ("KOSDAQ", 800.0)):
            close = start * np.cumprod(1 + self._idx_ret[name])
            open_ = np.r_[close[0], close[:-1]]
            high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.003, n)))
            low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.003, n)))
            self._index[name] = pd.DataFrame({"시가": open_, "고가": high, "저가": low, "종가": close,
                                              "거래량": 1e8, "거래대금": 1e13}, index=self.dates)

        self._names, self._market, self._sector, self._hist = {}, {}, {}, {}
        for i in range(60):
            code = f"{900000 + i:06d}"
            market = "KOSPI" if i < 30 else "KOSDAQ"
            strong = i % 7 == 0 or i == 33
            self._names[code] = f"데모{'주도' if strong else '일반'}{i:02d}"
            self._market[code] = market
            self._sector[code] = SECTORS[i % len(SECTORS)]
            price0 = float(rng.integers(10, 200) * 1000)
            ir = self._idx_ret[market]
            ret = 0.9 * ir + rng.normal(0, 0.012, n)
            base_value = rng.lognormal(np.log(330), 0.6) * 1e8          # 평소 거래대금(원)
            value = np.full(n, base_value) * rng.uniform(0.6, 1.4, n)
            if strong:
                ret[self.crash_at] = 0.02                               # 급락일에 오히려 상승
                ret[self.crash_at + 1] = 0.005
                ret[self.crash_at + 2] = 0.13                           # 거래량 동반 장대양봉
                value[self.crash_at + 2] = base_value * 6
                value[self.crash_at + 3:] *= 2.5
                base_value *= 2
            if i == 33:
                ret[-1] = 0.30                                          # 마지막 날 상한가
                value[-1] *= 4
            close = price0 * np.cumprod(1 + ret)
            open_ = np.r_[close[0], close[:-1]]
            if strong:
                open_[self.crash_at + 2] = close[self.crash_at + 1]
            high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, n)))
            low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, n)))
            self._hist[code] = pd.DataFrame({
                "시가": open_, "고가": high, "저가": low, "종가": close,
                "거래량": value / close, "거래대금": value, "등락률": ret * 100}, index=self.dates)

    def _slice(self, df, a, b):
        return df.loc[pd.to_datetime(a):pd.to_datetime(b)].copy()

    def get_index_ohlcv_by_date(self, start, end, code):
        return self._slice(self._index["KOSPI" if code == "1001" else "KOSDAQ"], start, end)

    def get_market_ohlcv_by_ticker(self, date, market):
        d = pd.to_datetime(date)
        if d not in self.dates:
            raise ValueError(f"데모 데이터에 {date} 가 없습니다.")
        rows = {c: h.loc[d] for c, h in self._hist.items() if self._market[c] == market}
        return pd.DataFrame(rows).T[["시가", "고가", "저가", "종가", "거래량", "거래대금", "등락률"]].astype(float)

    def get_market_ticker_name(self, ticker):
        return self._names.get(ticker, ticker)

    def get_market_ohlcv_by_date(self, start, end, ticker):
        return self._slice(self._hist[ticker], start, end)

    def get_market_sector_classifications(self, date, market):
        codes = [c for c in self._names if self._market[c] == market]
        return pd.DataFrame({"업종명": [self._sector[c] for c in codes]}, index=codes)
