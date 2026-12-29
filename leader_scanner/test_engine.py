from cache import CachedProvider
from demo_data import DemoStock
from engine import Params, analyze


def test_analyze_demo_end_to_end():
    r = analyze(DemoStock(), Params(date="20261228", min_value=300, top=40))
    assert r.base == "20261228" and len(r.df) > 5
    assert {"급락일이후저점유지", "변곡점(첫장대양봉)", "충족수", "그룹", "대장", "상한가"} <= set(r.df.columns)
    top = r.df.sort_values(["충족수", "등락률"], ascending=[False, False])
    assert list(top.index) == list(r.df.index)                      # 충족수↓ 등락률↓ 정렬
    assert r.df["상한가"].any()                                      # 데모의 상한가 종목
    assert (r.df["거래대금(억)"] >= 300).all()
    assert set(r.markets) == {"KOSPI", "KOSDAQ"} and r.markets["KOSPI"]["state"]["ok"]
    leader = r.df[r.df["대장"]]
    assert (leader["등락률"] > leader.apply(lambda x: r.markets[x["시장"]]["day_ret"], axis=1)).all()
    assert "동반강세수" in r.groups.columns


def test_min_value_slider_filters():
    lo = analyze(DemoStock(), Params(date="20261228", min_value=300, top=60))
    hi = analyze(DemoStock(), Params(date="20261228", min_value=800, top=60))
    assert len(hi.df) < len(lo.df) and (hi.df["거래대금(억)"] >= 800).all()


def test_cache_avoids_second_fetch(tmp_path):
    class Counting(DemoStock):
        calls = 0

        def get_market_ohlcv_by_date(self, *a, **k):
            Counting.calls += 1
            return super().get_market_ohlcv_by_date(*a, **k)

    prov = CachedProvider(Counting(), str(tmp_path), tag="t")
    p = Params(date="20261228", min_value=300, top=10)
    analyze(prov, p)
    first = Counting.calls
    r2 = analyze(prov, p)
    assert Counting.calls == first and len(r2.df) > 0               # 두 번째는 캐시에서
    assert r2.df["종목명"].str.startswith("데모").all()               # 캐시에서도 종목명 유지
    assert prov.clear() > 0
