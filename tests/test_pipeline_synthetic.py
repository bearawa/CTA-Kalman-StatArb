from cta.pipeline import run_research


def test_run_research_synthetic(tmp_path):
    result = run_research(
        timeframe="H1",
        use_mt5=False,
        out_dir=tmp_path,
        symbols=["EURUSD", "GBPUSD", "AUDUSD", "XAUUSD", "XAGUSD"],
    )
    assert result["n_candidates"] >= 0
    assert result.get("realistic") is False
    assert (tmp_path / "candidates.csv").exists()
    assert (tmp_path / "ranking.csv").exists()
