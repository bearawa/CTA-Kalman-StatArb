from cta.data.mt5_loader import synthetic_panel
from cta.research.screener import screen_pairs


def test_screen_pairs_finds_candidates():
    panel = synthetic_panel(["A", "B", "C", "D"], n=2000, seed=1)
    cands = screen_pairs(
        panel,
        corr_window=400,
        min_abs_corr=0.5,
        cointegration_pvalue=0.10,
        max_pairs=10,
    )
    assert isinstance(cands, list)
    assert len(cands) >= 1
