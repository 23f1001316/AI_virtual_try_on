"""
Category Configuration Module for Modular AI Virtual Try-On Pipeline.
Centralizes VTON and Fitting parameters for 'top' (Upper Body) and 'dress' (Full Body) clothing categories.
"""

from typing import Dict, Any, Optional

TOP_CONFIG: Dict[str, Any] = {
    "category": "top",
    "label": "Top / T-shirt",
    "target_body_region": "upper_body",
    "vton_category": "upper_body",
    "catvton_type": "upper",
    "segmentation_prompt": "top",
    "garment_des_template": "a clean upper body top garment",
    "mask_type": "upper_body_mask",
    "garment_region": "upper_body",
    "focus_regions": ["shoulders", "bust", "torso", "waist", "arms"],
    "body_coverage": "upper_body",
    "canvas_positioning": "center",
    "vertical_anchor_ratio": 0.50,
    "max_vertical_stretch_ratio": 0.65,
    "boundary_feather_px": 5,
    "fitting_dimensions": ["bust", "across_shoulder", "waist", "front_length", "sleeve_length"],
    "attribute_weights": {"bust": 0.45, "across_shoulder": 0.25, "waist": 0.15, "front_length": 0.10, "sleeve_length": 0.05},
    "fallback_dimensions": ["bust", "across_shoulder", "waist"],
    "fallback_strategy": "upper_body_default",
    "anchor_top_margin": 20
}

DRESS_CONFIG: Dict[str, Any] = {
    "category": "dress",
    "label": "Dress",
    "target_body_region": "full_body",
    "vton_category": "dresses",
    "catvton_type": "overall",
    "segmentation_prompt": "dress",
    "garment_des_template": "a clean full-length dress worn as an overall one-piece outfit, replacing upper top and lower pants/skirt seamlessly down to the hemline",
    "mask_type": "dress_mask",
    "garment_region": "full_body/dress",
    "focus_regions": ["shoulders", "bust", "waist", "hips", "dress length", "legs", "remove_pants"],
    "body_coverage": "full_body",
    "canvas_positioning": "top_anchor",
    "vertical_anchor_ratio": 0.10,
    "max_vertical_stretch_ratio": 0.98,
    "boundary_feather_px": 7,
    "hemline_ratios": {
        "mini": 0.70,   # Above knee
        "midi": 0.92,   # Below knee / mid-calf
        "maxi": 0.98    # Ankle / feet level
    },
    "remove_pants": True,
    "add_black_tights": False,
    "fitting_dimensions": ["bust", "waist", "hips", "across_shoulder", "front_length"],
    "attribute_weights": {"bust": 0.30, "waist": 0.30, "hips": 0.25, "across_shoulder": 0.10, "front_length": 0.05},
    "fallback_dimensions": ["bust", "waist", "hips"],
    "fallback_strategy": "full_body_default",
    "anchor_top_margin": 5
}

BOTTOM_CONFIG: Dict[str, Any] = {
    "category": "bottom",
    "label": "Bottom / Pants / Skirt",
    "target_body_region": "lower_body",
    "vton_category": "lower_body",
    "catvton_type": "lower",
    "segmentation_prompt": "pants",
    "garment_des_template": "a clean lower body garment, skirt or pants",
    "mask_type": "lower_body_mask",
    "garment_region": "lower_body",
    "focus_regions": ["waist", "hips", "legs"],
    "body_coverage": "lower_body",
    "canvas_positioning": "center",
    "vertical_anchor_ratio": 0.60,
    "max_vertical_stretch_ratio": 0.75,
    "boundary_feather_px": 5,
    "fitting_dimensions": ["waist", "hips", "inseam", "front_length", "thigh"],
    "attribute_weights": {"waist": 0.40, "hips": 0.30, "inseam": 0.20, "front_length": 0.05, "thigh": 0.05},
    "fallback_dimensions": ["waist", "hips", "inseam"],
    "fallback_strategy": "lower_body_default",
    "anchor_top_margin": 20
}

CATEGORY_CONFIGS: Dict[str, Dict[str, Any]] = {
    "top": TOP_CONFIG,
    "upper_body": TOP_CONFIG,
    "upper": TOP_CONFIG,
    "t-shirt": TOP_CONFIG,
    "shirt": TOP_CONFIG,
    "dress": DRESS_CONFIG,
    "frock": DRESS_CONFIG,
    "gown": DRESS_CONFIG,
    "overall": DRESS_CONFIG,
    "bottom": BOTTOM_CONFIG,
    "skirt": BOTTOM_CONFIG,
    "pants": BOTTOM_CONFIG,
    "jeans": BOTTOM_CONFIG,
    "trousers": BOTTOM_CONFIG,
    "lower_body": BOTTOM_CONFIG,
    "lower": BOTTOM_CONFIG
}

FITTING_CONFIG: Dict[str, Dict[str, Any]] = {
    "top": TOP_CONFIG,
    "dress": DRESS_CONFIG,
    "bottom": BOTTOM_CONFIG
}

def get_category_config(category_name: Optional[str]) -> Dict[str, Any]:
    """
    Returns the appropriate category configuration dictionary based on category_name.
    Defaults to TOP_CONFIG if category_name is empty or ambiguous.
    """
    if not category_name or not isinstance(category_name, str):
        return TOP_CONFIG

    cat_lower = category_name.lower().strip()

    # Check for dress keywords first
    if any(k in cat_lower for k in ["dress", "gown", "frock", "maxi", "midi", "mini", "overall", "full"]):
        return DRESS_CONFIG

    # Check for bottom/skirt/pants keywords
    if any(k in cat_lower for k in ["skirt", "pants", "jeans", "trousers", "bottom", "lower"]):
        return BOTTOM_CONFIG

    # Default to top config for upper clothing / tops
    return TOP_CONFIG

def get_fitting_config(category_name: Optional[str]) -> Dict[str, Any]:
    """
    Returns category-specific fitting configuration (top vs dress).
    """
    return get_category_config(category_name)
