import pytest
from models.fittwin_models import UserProfile
from services.fittwin_service import fittwin_calculator
from extractors.size_chart_extractor import size_chart_extractor

def test_top_validation_without_inseam():
    """1. Top profile without inseam validates cleanly."""
    profile = UserProfile(
        bust=92.0,
        waist=76.0,
        across_shoulder=42.0,
        front_length=68.0,
        unit="cm",
        category="top"
    )
    assert profile.bust == 92.0
    assert profile.inseam is None
    assert profile.category == "top"

def test_dress_validation_without_inseam():
    """2. Dress profile without inseam validates cleanly."""
    profile = UserProfile(
        bust=88.0,
        waist=70.0,
        hips=94.0,
        front_length=110.0,
        unit="cm",
        category="dress"
    )
    assert profile.bust == 88.0
    assert profile.hips == 94.0
    assert profile.inseam is None
    assert profile.category == "dress"

def test_bottom_validation_requires_inseam():
    """3. Bottom profile requires waist, hips, and inseam, failing if inseam missing."""
    valid_bottom = UserProfile(
        waist=76.0,
        hips=96.0,
        inseam=78.0,
        unit="cm",
        category="bottom"
    )
    assert valid_bottom.waist == 76.0
    assert valid_bottom.hips == 96.0
    assert valid_bottom.inseam == 78.0

    with pytest.raises(ValueError) as exc_info:
        UserProfile(
            waist=76.0,
            hips=96.0,
            unit="cm",
            category="bottom"
        )
    assert "Inseam" in str(exc_info.value)
    assert "Bottom category" in str(exc_info.value)

def test_5_column_size_chart_matching():
    """4. Size chart with 5 columns (Bust, Waist, Front Length, Across Shoulder, Hips) matches correctly."""
    chart_text = """
    Size\tBust (in)\tWaist (in)\tFront Length (in)\tAcross Shoulder (in)\tHips (in)
    S\t36-38\t30-32\t27-28\t16.5-17\t37-39
    M\t39-41\t33-35\t28-29\t17.5-18\t40-42
    L\t42-44\t36-38\t29-30\t18.5-19\t43-45
    """
    size_chart = size_chart_extractor.extract_from_text(chart_text)
    assert size_chart.get("is_available") is True

    user_prof = UserProfile(
        bust=100.0,  # ~39.3 inches -> Medium
        waist=85.0,  # ~33.5 inches -> Medium
        across_shoulder=45.0, # ~17.7 inches -> Medium
        unit="cm",
        category="top"
    )
    res = fittwin_calculator.calculate_fit(user_prof, size_chart, garment_category="top")
    assert res.recommended_size == "M"
    assert res.fit_status in ["OPTIMAL_FIT", "ACCEPTABLE_FIT"]
    assert res.compared_dimensions_count >= 2

def test_chart_without_inseam_does_not_fail():
    """5. Size chart without Inseam column evaluates cleanly without errors or forced Inseam validation."""
    chart_text = """
    Size\tBust (cm)\tWaist (cm)\tFront Length (cm)
    S\t85-90\t70-75\t65-67
    M\t91-96\t76-81\t68-70
    L\t97-102\t82-87\t71-73
    """
    top_chart_no_inseam = size_chart_extractor.extract_from_text(chart_text)
    assert top_chart_no_inseam.get("is_available") is True

    user_prof = UserProfile(
        bust=93.0,
        waist=78.0,
        unit="cm",
        category="top"
    )
    res = fittwin_calculator.calculate_fit(user_prof, top_chart_no_inseam, garment_category="top")
    assert res.recommended_size == "M"
    assert "Inseam" not in res.ignored_dimensions
    assert res.fit_status in ["OPTIMAL_FIT", "ACCEPTABLE_FIT"]
