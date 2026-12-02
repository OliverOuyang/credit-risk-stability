import pandas as pd

from crs.target import ORIG_COLS, PERF_COLS, ROOT, label, load_cfg
from scripts.assist_audit import classify, summarize

# Our column / feature name -> Attribute Name in file_layout.xlsx.
PERF_NAMES = {"loan_id": "Loan Identifier", "period": "Period", "dlq": "Current Loan Delinquency Status",
              "loan_age": "Loan Age", "zbc": "Zero Balance Code", "deferral": "Payment Deferral Flag",
              "disaster": "Delinquency Due to Disaster", "assistance": "Borrower Assistance Plan"}
ORIG_NAMES = {
    "classic_fico": "Classic FICO®", "first_payment_date": "First Payment Date",
    "first_time_homebuyer": "First Time Homebuyer Indicator", "maturity_date": "Maturity Date",
    "msa": "Metropolitan Statistical Area (MSA) Or Metropolitan Division",
    "mi_pct": "Mortgage Insurance Percentage (MI %)", "number_of_units": "Number of Units",
    "occupancy_status": "Occupancy Status", "original_cltv": "Original Combined Loan-to-Value (CLTV)",
    "original_dti": "Original Debt-to-Income (DTI) Ratio", "original_upb": "Original UPB",
    "original_ltv": "Original Loan-to-Value (LTV)", "original_interest_rate": "Original Interest Rate",
    "channel": "Channel", "prepayment_penalty": "Prepayment Penalty Indicator",
    "amortization_type": "Amortization Type", "property_state": "Property State", "property_type": "Property Type",
    "postal_code": "Postal Code", "loan_id": "Loan Identifier", "loan_purpose": "Loan Purpose",
    "original_loan_term": "Original Loan Term", "number_of_borrowers": "Number of Borrowers",
    "seller_name": "Seller Name", "super_conforming_flag": "Super Conforming Flag",
    "pre_harp_loan_id": "Pre-HARP Loan Sequence Number", "special_eligibility_program": "Special Eligibility Program",
    "harp_indicator": "HARP Indicator", "property_valuation_method": "Property Valuation Method",
    "interest_only_indicator": "Interest Only (I/O) Indicator", "vantagescore_4": "VantageScore® 4.0",
}


def perf(loan, rows):
    return pd.DataFrame([dict(loan_id=loan, period="", dlq=d, loan_age=str(a), zbc=z,
                              deferral=None, disaster=None, assistance=s) for a, d, z, s in rows])


def test_label_rules():
    cfg = load_cfg("target")
    orig = pd.DataFrame({"loan_id": ["F10Q1000001", "F10Q1000002", "F10Q1000003", "F10Q1000004",
                                     "F10Q1000005", "F24Q2000006"],
                         "first_payment_date": ["201003"] * 5 + ["202408"]})
    p = pd.concat([
        perf("F10Q1000001", [(5, "0", None, None), (12, "3", None, None)]),     # 90+ dpd -> bad
        perf("F10Q1000002", [(6, "0", "01", None)]),                             # prepaid -> good, kept
        perf("F10Q1000003", [(30, "5", None, None)]),                            # bad after month 24 -> good
        perf("F10Q1000004", [(8, "1", None, "F")]),                              # forbearance -> assisted
        perf("F10Q1000005", [(10, "RA", None, None)]),                           # REO acquisition -> bad
        perf("F24Q2000006", [(1, "0", None, None)]),                             # fpd+23 > 2026-06 -> censored
    ])
    out = label(orig, p, cfg).set_index("loan_id")
    assert "F24Q2000006" not in out.index
    assert out.loc["F10Q1000001", "bad"] == 1
    assert out.loc["F10Q1000002", "bad"] == 0
    assert out.loc["F10Q1000003", "bad"] == 0
    assert out.loc["F10Q1000004", "assisted"] == 1
    assert out.loc["F10Q1000005", "bad"] == 1
    assert (out["vintage_year"] == 2010).all()


def test_assist_order():
    ids = ["F18Q1000001", "F18Q1000002", "F18Q1000003"]
    orig = pd.DataFrame({"loan_id": ids, "first_payment_date": ["201803"] * 3})
    p = pd.concat([perf(ids[0], [(5, "3", None, None), (9, "4", None, "F")]),   # bad, then forbearance
                   perf(ids[1], [(5, "1", None, "F"), (9, "3", None, "F")]),    # forbearance, then bad
                   perf(ids[2], [(7, "3", None, "F")])])                        # same loan age
    cfg = load_cfg("target")
    cfg["assistance"]["only_if_not_after_first_bad"] = False  # the audit counts what the old rule moved out
    out = classify(orig, p, cfg)
    assert out["bad_before_assist"].to_dict() == dict(zip(ids, [1, 0, 0]))
    assert out["bad_same_month"].to_dict() == dict(zip(ids, [0, 0, 1]))
    total = summarize(out).iloc[-1]
    assert (total["bads_main"], total["assisted_bads"], total["share"]) == (0, 3, 1.0)


def test_column_positions_match_official_layout():
    csv = pd.read_csv(ROOT / "tests" / "fixtures" / "file_layout_cols.csv", comment="#")
    layout = {f: dict(zip(g["position"], g["field_name"])) for f, g in csv.groupby("file")}
    for i, col in PERF_COLS.items():
        assert layout["perf"][i] == PERF_NAMES[col], (i, col)
    for i, col in ORIG_COLS.items():
        assert layout["orig"][i] == ORIG_NAMES[col], (i, col)
    feats = [f["name"] for f in load_cfg("features")["origination"]]
    assert [ORIG_NAMES[n] for n in feats] == [layout["orig"][i] for i in range(len(layout["orig"]))]
