"""KRX 통계(data.krx.co.kr) 직접 조회 어댑터 - 로그인 불필요, pykrx 불필요.

KRX 는 2026-12-25 부터 통계 조회에 로그인이 필요 없다. 조회 함수와 접속 제한 처리는
FinanceDataReader(0.9.210 이상)의 것을 그대로 쓰고, scan.py 가 쓰는 pykrx 형식의
결과(한글 컬럼)로 바꿔 준다.

KRX 는 자동화된 대량 조회를 감지하면 IP 를 하루 동안 막는다. 조회 횟수를 최소화했다:
  지수 2번 + 전종목 시세 2번(분석일/비교일) + 업종 2번 + 후보 종목 이력(종목당 1번).
"""
import pandas as pd

INDEX_SYMBOL = {"1001": "KS11", "2001": "KQ11"}
MARKET_ID = {"KOSPI": "STK", "KOSDAQ": "KSQ"}


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", ""), errors="coerce")


class KrxDirect:
    def __init__(self):
        try:
            import FinanceDataReader as fdr
            from FinanceDataReader.krx._http import krx_json
        except ImportError:
            raise SystemExit("FinanceDataReader 가 없습니다:  pip install -U finance-datareader")
        self._fdr = fdr
        self._json = krx_json
        self._names = {}
        self._snap = {}

    # ---- 지수
    def get_index_ohlcv_by_date(self, start: str, end: str, code: str) -> pd.DataFrame:
        df = self._fdr.DataReader(INDEX_SYMBOL.get(code, code), start, end)
        return df.rename(columns={"Open": "시가", "High": "고가", "Low": "저가", "Close": "종가",
                                  "Volume": "거래량", "Amount": "거래대금"})

    # ---- 특정일 전종목 시세
    def _all_stocks(self, date: str) -> pd.DataFrame:
        if date not in self._snap:
            data = {"bld": "dbms/MDC/STAT/standard/MDCSTAT01501", "mktId": "ALL", "trdDd": date,
                    "share": "1", "money": "1", "csvxls_isNo": "false"}
            df = pd.DataFrame(self._json(data)["OutBlock_1"])
            if df.empty:
                raise ValueError(f"KRX 가 {date} 의 전종목 시세를 돌려주지 않았습니다 (휴장일이거나 조회 제한).")
            self._snap[date] = df
        return self._snap[date]

    def get_market_ohlcv_by_ticker(self, date: str, market: str) -> pd.DataFrame:
        df = self._all_stocks(date)
        df = df[df["MKT_NM"].isin(self._market_names(market))].copy()
        self._names.update(dict(zip(df["ISU_SRT_CD"], df["ISU_ABBRV"])))
        out = pd.DataFrame({
            "시가": _num(df["TDD_OPNPRC"]), "고가": _num(df["TDD_HGPRC"]), "저가": _num(df["TDD_LWPRC"]),
            "종가": _num(df["TDD_CLSPRC"]), "거래량": _num(df["ACC_TRDVOL"]),
            "거래대금": _num(df["ACC_TRDVAL"]), "등락률": _num(df["FLUC_RT"]),
        })
        out.index = df["ISU_SRT_CD"].values
        return out

    @staticmethod
    def _market_names(market: str):
        # MKT_NM: KOSPI / KOSDAQ / KOSDAQ GLOBAL / KONEX
        return ["KOSPI"] if market == "KOSPI" else ["KOSDAQ", "KOSDAQ GLOBAL"]

    def get_market_ticker_name(self, ticker: str) -> str:
        return self._names.get(ticker, ticker)

    # ---- 개별 종목 일별 시세 (액면분할 등이 반영되지 않은 당시 가격)
    def get_market_ohlcv_by_date(self, start: str, end: str, ticker: str) -> pd.DataFrame:
        df = self._fdr.DataReader(f"KRX:{ticker}", start, end)
        return df.rename(columns={"Open": "시가", "High": "고가", "Low": "저가", "Close": "종가",
                                  "Volume": "거래량", "Amount": "거래대금"})

    # ---- 업종 분류
    def get_market_sector_classifications(self, date: str, market: str) -> pd.DataFrame:
        data = {"bld": "dbms/MDC/STAT/standard/MDCSTAT03901", "mktId": MARKET_ID[market],
                "trdDd": date, "money": "1", "csvxls_isNo": "false"}
        df = pd.DataFrame(self._json(data)["block1"])
        out = pd.DataFrame({"업종명": df["IDX_IND_NM"].values}, index=df["ISU_SRT_CD"].values)
        return out
