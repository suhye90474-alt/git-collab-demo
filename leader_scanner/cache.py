"""조회 결과를 파일로 저장해 같은 날짜를 다시 조회하지 않게 한다 (KRX 의 IP 제한을 피하기 위해).

과거 날짜의 결과만 저장한다. 오늘 날짜는 장 마감(16시) 이후에만 저장한다.
"""
import hashlib
import os
import pickle
from datetime import datetime

import pandas as pd


class CachedProvider:
    def __init__(self, inner, cache_dir: str, tag: str = "krx"):
        self.inner = inner
        self.dir = os.path.join(cache_dir, tag)
        os.makedirs(self.dir, exist_ok=True)
        self._names = {}

    # ---- 저장 규칙
    @staticmethod
    def _cacheable(date) -> bool:
        d = pd.to_datetime(date).normalize()
        now = datetime.now()
        today = pd.Timestamp(now).normalize()
        return d < today or (d == today and now.hour >= 16)

    def _get(self, key: tuple, end_date, fetch):
        path = os.path.join(self.dir, hashlib.md5(repr(key).encode()).hexdigest() + ".pkl")
        if os.path.exists(path):
            try:
                with open(path, "rb") as f:
                    return pickle.load(f)
            except Exception:
                pass
        value = fetch()
        if self._cacheable(end_date):
            with open(path, "wb") as f:
                pickle.dump(value, f)
        return value

    def clear(self) -> int:
        n = 0
        for name in os.listdir(self.dir):
            if name.endswith(".pkl"):
                os.remove(os.path.join(self.dir, name))
                n += 1
        return n

    # ---- 조회 함수 (krx_direct.KrxDirect 와 같은 이름)
    def get_index_ohlcv_by_date(self, start, end, code):
        return self._get(("idx", start, end, code), end,
                         lambda: self.inner.get_index_ohlcv_by_date(start, end, code))

    def get_market_ohlcv_by_ticker(self, date, market):
        def fetch():
            df = self.inner.get_market_ohlcv_by_ticker(date, market)
            return df, {t: self.inner.get_market_ticker_name(t) for t in df.index}
        df, names = self._get(("snap", date, market), date, fetch)
        self._names.update(names)
        return df

    def get_market_ticker_name(self, ticker):
        return self._names.get(ticker) or self.inner.get_market_ticker_name(ticker)

    def get_market_ohlcv_by_date(self, start, end, ticker):
        return self._get(("hist", start, end, ticker), end,
                         lambda: self.inner.get_market_ohlcv_by_date(start, end, ticker))

    def get_market_sector_classifications(self, date, market):
        return self._get(("sector", date, market), date,
                         lambda: self.inner.get_market_sector_classifications(date, market))
