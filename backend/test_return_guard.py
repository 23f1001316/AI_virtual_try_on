"""
Validation Test Suite for ReturnGuard Module.
Executes 9 core test scenarios matching product specification.
"""

import os
import sys

# Ensure backend directory is in python path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from models.return_guard_models import ReturnGuardInput, ReturnGuardOutput
from services.return_guard_service import return_guard_service


def run_return_guard_tests():
    print("=" * 80)
    print("RETURNGUARD ARCHITECTURE & FUNCTIONAL VALIDATION SUITE")
    print("=" * 80)

    # -------------------------------------------------------------------------
    # TEST 1: Recommended M = 0.91, Selected M = 0.91, No conflicts -> LOW
    # -------------------------------------------------------------------------
    inp1 = ReturnGuardInput(
        selected_size="M",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.90,
            "size_scores": {"S": 0.65, "M": 0.91, "L": 0.70},
            "category": "top",
            "dimension_results": {
                "bust": {"classification": "Likely Fit", "user_val_cm": 90.0, "target_min_cm": 88.0, "target_max_cm": 92.0},
                "across_shoulder": {"classification": "Likely Fit", "user_val_cm": 38.0, "target_min_cm": 37.0, "target_max_cm": 39.0}
            }
        }
    )
    res1 = return_guard_service.evaluate_return_risk(inp1)
    print(f"\n[TEST 1] Rec M (0.91), Sel M (0.91), No Conflicts")
    print(f" -> Risk Level: {res1.risk_level} (Points: {res1.risk_points}, Score: {res1.risk_score})")
    print(f" -> Recommendation: {res1.recommendation}")
    assert res1.risk_level == "LOW", f"Expected LOW risk, got {res1.risk_level}"

    # -------------------------------------------------------------------------
    # TEST 2: Recommended M = 0.91, Selected S = 0.89, No conflicts -> LOW / MEDIUM (Not HIGH)
    # -------------------------------------------------------------------------
    inp2 = ReturnGuardInput(
        selected_size="S",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.88,
            "size_scores": {"S": 0.89, "M": 0.91, "L": 0.70},
            "category": "dress",
            "dimension_results": {
                "bust": {"classification": "Likely Fit", "user_val_cm": 86.0, "target_min_cm": 84.0, "target_max_cm": 88.0}
            }
        }
    )
    res2 = return_guard_service.evaluate_return_risk(inp2)
    print(f"\n[TEST 2] Rec M (0.91), Sel S (0.89), Minor Score Gap (0.02)")
    print(f" -> Risk Level: {res2.risk_level} (Points: {res2.risk_points}, Score: {res2.risk_score})")
    print(f" -> Recommendation: {res2.recommendation}")
    assert res2.risk_level in ["LOW", "MEDIUM"], f"Expected LOW or MEDIUM, got {res2.risk_level}"
    assert res2.risk_level != "HIGH", "Small gap (0.02) must NOT automatically produce HIGH risk!"

    # -------------------------------------------------------------------------
    # TEST 3: Recommended M = 0.92, Selected S = 0.55 (Score Gap = 0.37) -> Higher Risk (MEDIUM / HIGH)
    # -------------------------------------------------------------------------
    inp3 = ReturnGuardInput(
        selected_size="S",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.92,
            "size_scores": {"S": 0.55, "M": 0.92, "L": 0.74},
            "category": "top",
            "dimension_results": {}
        }
    )
    res3 = return_guard_service.evaluate_return_risk(inp3)
    print(f"\n[TEST 3] Rec M (0.92), Sel S (0.55), Large Score Gap (0.37)")
    print(f" -> Risk Level: {res3.risk_level} (Points: {res3.risk_points}, Score: {res3.risk_score})")
    print(f" -> Recommendation: {res3.recommendation}")
    assert res3.risk_level in ["MEDIUM", "HIGH"], f"Expected MEDIUM or HIGH risk, got {res3.risk_level}"

    # -------------------------------------------------------------------------
    # TEST 4: Recommended M = 0.90, Selected M = 0.90, Multiple Serious Conflicts -> Risk Increases
    # -------------------------------------------------------------------------
    inp4 = ReturnGuardInput(
        selected_size="M",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.85,
            "size_scores": {"M": 0.90},
            "category": "top",
            "dimension_results": {
                "bust": {"classification": "Too Small", "user_val_cm": 98.0, "target_min_cm": 88.0, "target_max_cm": 92.0},
                "across_shoulder": {"classification": "Too Small", "user_val_cm": 44.0, "target_min_cm": 38.0, "target_max_cm": 40.0}
            }
        }
    )
    res4 = return_guard_service.evaluate_return_risk(inp4)
    print(f"\n[TEST 4] Rec M (0.90), Sel M (0.90), Multiple Conflicts (Bust & Shoulder Too Small)")
    print(f" -> Risk Level: {res4.risk_level} (Points: {res4.risk_points}, Score: {res4.risk_score})")
    print(f" -> Risk Signals: {res4.risk_signals}")
    assert res4.risk_points >= 2, "Multiple conflicts must increase risk points!"

    # -------------------------------------------------------------------------
    # TEST 5: FitTwin Confidence is Low (< 0.60) -> Risk reflects uncertainty
    # -------------------------------------------------------------------------
    inp5 = ReturnGuardInput(
        selected_size="M",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.45,
            "size_scores": {"M": 0.70},
            "category": "dress",
            "dimension_results": {}
        }
    )
    res5 = return_guard_service.evaluate_return_risk(inp5)
    print(f"\n[TEST 5] FitTwin Low Confidence (0.45)")
    print(f" -> Risk Level: {res5.risk_level} (Points: {res5.risk_points}, Score: {res5.risk_score})")
    print(f" -> Reasons: {res5.reasons}")
    assert any("confidence" in r.lower() for r in res5.reasons + res5.risk_signals), "Low confidence signal missing!"

    # -------------------------------------------------------------------------
    # TEST 6: Missing Measurement -> Do not treat missing as zero or as conflict
    # -------------------------------------------------------------------------
    inp6 = ReturnGuardInput(
        selected_size="M",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.85,
            "size_scores": {"M": 0.90},
            "category": "top",
            "dimension_results": {
                "bust": {"classification": "Likely Fit", "user_val_cm": 88.0, "target_min_cm": 86.0, "target_max_cm": 90.0},
                "across_shoulder": {"classification": "Not Provided by User", "user_val_cm": None}
            }
        }
    )
    res6 = return_guard_service.evaluate_return_risk(inp6)
    print(f"\n[TEST 6] Missing Shoulder Measurement (Not Provided by User)")
    print(f" -> Risk Level: {res6.risk_level} (Points: {res6.risk_points})")
    assert res6.risk_level == "LOW", f"Missing optional measurement must NOT cause false risk conflict! Got {res6.risk_level}"

    # -------------------------------------------------------------------------
    # TEST 7: Dress -> Inseam Ignored
    # -------------------------------------------------------------------------
    inp7 = ReturnGuardInput(
        selected_size="M",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.90,
            "size_scores": {"M": 0.90},
            "category": "dress",
            "dimension_results": {
                "bust": {"classification": "Likely Fit", "user_val_cm": 88.0, "target_min_cm": 86.0, "target_max_cm": 90.0},
                "inseam": {"classification": "Too Small", "user_val_cm": 80.0, "target_min_cm": 70.0, "target_max_cm": 72.0}
            }
        }
    )
    res7 = return_guard_service.evaluate_return_risk(inp7)
    print(f"\n[TEST 7] Dress Category (Inseam 'Too Small' provided in error)")
    print(f" -> Risk Level: {res7.risk_level} (Points: {res7.risk_points})")
    assert res7.risk_points == 0, f"Dress category must ignore inseam conflicts! Got points={res7.risk_points}"

    # -------------------------------------------------------------------------
    # TEST 8: Top -> Inseam Ignored
    # -------------------------------------------------------------------------
    inp8 = ReturnGuardInput(
        selected_size="M",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.90,
            "size_scores": {"M": 0.90},
            "category": "top",
            "dimension_results": {
                "bust": {"classification": "Likely Fit", "user_val_cm": 88.0, "target_min_cm": 86.0, "target_max_cm": 90.0},
                "inseam": {"classification": "Too Small", "user_val_cm": 80.0, "target_min_cm": 70.0, "target_max_cm": 72.0}
            }
        }
    )
    res8 = return_guard_service.evaluate_return_risk(inp8)
    print(f"\n[TEST 8] Top Category (Inseam 'Too Small' provided in error)")
    print(f" -> Risk Level: {res8.risk_level} (Points: {res8.risk_points})")
    assert res8.risk_points == 0, f"Top category must ignore inseam conflicts! Got points={res8.risk_points}"

    # -------------------------------------------------------------------------
    # TEST 9: Bottom -> Evaluate Waist, Hips, Inseam
    # -------------------------------------------------------------------------
    inp9 = ReturnGuardInput(
        selected_size="M",
        fittwin_output={
            "recommended_size": "M",
            "confidence_score": 0.90,
            "size_scores": {"M": 0.90},
            "category": "bottom",
            "dimension_results": {
                "waist": {"classification": "Likely Fit", "user_val_cm": 76.0, "target_min_cm": 74.0, "target_max_cm": 78.0},
                "hips": {"classification": "Likely Fit", "user_val_cm": 98.0, "target_min_cm": 96.0, "target_max_cm": 100.0},
                "inseam": {"classification": "Too Small", "user_val_cm": 85.0, "target_min_cm": 75.0, "target_max_cm": 78.0}
            }
        }
    )
    res9 = return_guard_service.evaluate_return_risk(inp9)
    print(f"\n[TEST 9] Bottom Category (Inseam evaluated for Bottoms)")
    print(f" -> Risk Level: {res9.risk_level} (Points: {res9.risk_points})")
    assert res9.risk_points == 1, f"Bottom category must evaluate inseam conflict! Got points={res9.risk_points}"

    print("\n" + "=" * 80)
    print("ALL 9 RETURNGUARD VALIDATION TEST SCENARIOS PASSED PERFECTLY!")
    print("=" * 80)


if __name__ == "__main__":
    run_return_guard_tests()
