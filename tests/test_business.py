"""Business helpers: equal-bad-rate lift, swap sets, DTI bands."""
import numpy as np
import pandas as pd

from crs.business import bad_curve, dti_band, equal_bad_rate, swap

CFG = {"dti": {"bands": [36, 43]}}


def test_equal_bad_rate_lift_on_toy_book():
    y = np.array([0, 0, 0, 0, 1, 0, 0, 1, 1, 1])
    champ = np.arange(10.0)                       # approves in index order: bad at 5th loan
    chal = np.array([0, 1, 2, 3, 9, 4, 5, 6, 7, 8.0])  # pushes that bad to the back
    r = equal_bad_rate(bad_curve(y, champ), bad_curve(y, chal), 0.5)
    assert r["champion_bad_rate"] == 0.2           # 1 bad in the first 5
    assert r["approval_lift"] == 0.7 - 0.5         # challenger keeps 7 loans at <= 20% bad (1 bad of 7)
    assert r["bad_rate_cut"] == 0.2                # challenger's first 5 are all good


def test_swap_sets_are_symmetric():
    y = np.array([0, 1, 0, 1])
    s = swap(y, np.argsort([0, 1, 2, 3]), np.argsort([0, 2, 1, 3]), 0.5)
    assert s["swap_share"] == 0.25 and s["swap_in_bad_rate"] == 0 and s["swap_out_bad_rate"] == 1


def test_dti_band_edges_and_missing():
    b = dti_band(pd.Series([36, 36.5, 43, 44, None]), CFG)
    assert list(b) == ["le36", "36_43", "36_43", "gt43", "missing"]
