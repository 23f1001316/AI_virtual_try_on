from typing import Optional, Literal, Dict, Any, List
from pydantic import BaseModel, Field, field_validator, model_validator

class UserProfile(BaseModel):
    """
    Pydantic Model for User Measurement Profile & Fit Preferences.
    Uses exact size chart terminology (Bust, Waist, Front Length, Hips, Across Shoulder, Inseam)
    and enforces category-specific required vs optional rules.
    """
    unit: Literal["cm", "in"] = "cm"
    category: Optional[str] = Field(None, description="Garment category: top, dress, bottom")
    height: Optional[float] = Field(None, description="Height in cm or in")
    weight: Optional[float] = Field(None, description="Weight in kg or lbs")
    bust: Optional[float] = Field(None, description="Bust measurement in cm or in")
    waist: Optional[float] = Field(None, description="Waist measurement in cm or in")
    hips: Optional[float] = Field(None, description="Hips measurement in cm or in")
    across_shoulder: Optional[float] = Field(None, description="Across Shoulder width in cm or in")
    front_length: Optional[float] = Field(None, description="Front Length in cm or in")
    inseam: Optional[float] = Field(None, description="Inseam measurement in cm or in")
    thigh: Optional[float] = Field(None, description="Thigh measurement in cm or in")
    sleeve_length: Optional[float] = Field(None, description="Sleeve length in cm or in")
    preferred_fit: Literal["Slim", "Regular", "Relaxed", "Oversized"] = "Regular"

    @model_validator(mode="before")
    @classmethod
    def populate_aliases(cls, values: Any) -> Any:
        if isinstance(values, dict):
            # Aliases & fallback mappings for legacy parameter names
            if values.get("bust") is None and values.get("chest") is not None:
                values["bust"] = values.get("chest")
            if values.get("hips") is None and values.get("hip") is not None:
                values["hips"] = values.get("hip")
            if values.get("across_shoulder") is None and values.get("shoulder") is not None:
                values["across_shoulder"] = values.get("shoulder")
            if values.get("front_length") is None:
                if values.get("top_length") is not None:
                    values["front_length"] = values.get("top_length")
                elif values.get("dress_length") is not None:
                    values["front_length"] = values.get("dress_length")

            # Category-specific scoping: null out irrelevant fields for the category
            cat = (values.get("category") or "").lower().strip()
            if cat in ["top", "t-shirt", "shirt", "upper"]:
                values["inseam"] = None
                values["thigh"] = None
                values["hips"] = None
                values["hip"] = None
            elif cat in ["dress", "gown", "frock"]:
                values["inseam"] = None
                values["thigh"] = None
            elif cat in ["bottom", "pants", "jeans", "trouser", "skirt", "shorts", "lower"]:
                values["bust"] = None
                values["chest"] = None
                values["sleeve_length"] = None
        return values

    @property
    def chest(self) -> Optional[float]:
        return self.bust

    @property
    def hip(self) -> Optional[float]:
        return self.hips

    @property
    def shoulder(self) -> Optional[float]:
        return self.across_shoulder

    @property
    def top_length(self) -> Optional[float]:
        return self.front_length

    @property
    def dress_length(self) -> Optional[float]:
        return self.front_length

    @field_validator("preferred_fit", mode="before")
    def sanitize_preferred_fit(cls, v):
        if isinstance(v, str) and v.strip():
            capitalized = v.strip().capitalize()
            if capitalized in ["Slim", "Regular", "Relaxed", "Oversized"]:
                return capitalized
        return v

    @field_validator("height")
    def validate_height(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (50.0, 250.0) if unit == "cm" else (20.0, 98.0)
        if v <= 0:
            raise ValueError("Height must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Height must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("weight")
    def validate_weight(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (20.0, 300.0) if unit == "cm" else (44.0, 660.0)
        if v <= 0:
            raise ValueError("Weight must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Weight must be between {min_val} and {max_val} {unit == 'cm' and 'kg' or 'lbs'}.")
        return v

    @field_validator("bust")
    def validate_bust(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (30.0, 200.0) if unit == "cm" else (12.0, 78.0)
        if v <= 0:
            raise ValueError("Bust measurement must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Bust measurement must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("waist")
    def validate_waist(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (30.0, 200.0) if unit == "cm" else (12.0, 78.0)
        if v <= 0:
            raise ValueError("Waist measurement must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Waist measurement must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("across_shoulder")
    def validate_across_shoulder(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (20.0, 100.0) if unit == "cm" else (8.0, 39.0)
        if v <= 0:
            raise ValueError("Across Shoulder width must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Across Shoulder width must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("hips")
    def validate_hips(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (30.0, 200.0) if unit == "cm" else (12.0, 78.0)
        if v <= 0:
            raise ValueError("Hips measurement must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Hips measurement must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("inseam")
    def validate_inseam(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (30.0, 150.0) if unit == "cm" else (12.0, 59.0)
        if v <= 0:
            raise ValueError("Inseam measurement must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Inseam measurement must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("thigh")
    def validate_thigh(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (20.0, 120.0) if unit == "cm" else (8.0, 47.0)
        if v <= 0:
            raise ValueError("Thigh measurement must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Thigh measurement must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("front_length")
    def validate_front_length(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (20.0, 220.0) if unit == "cm" else (8.0, 87.0)
        if v <= 0:
            raise ValueError("Front Length must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Front Length must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("sleeve_length")
    def validate_sleeve_length(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (15.0, 120.0) if unit == "cm" else (6.0, 47.0)
        if v <= 0:
            raise ValueError("Sleeve length must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Sleeve length must be between {min_val} and {max_val} {unit}.")
        return v

    @model_validator(mode="after")
    def validate_category_requirements(self) -> "UserProfile":
        cat = (self.category or "").lower().strip()
        if cat in ["top", "t-shirt", "shirt", "upper"]:
            if self.bust is None or self.bust <= 0:
                raise ValueError("Bust measurement is required for Top / T-Shirt category.")
        elif cat in ["dress", "gown", "frock"]:
            if self.bust is None or self.bust <= 0:
                raise ValueError("Bust measurement is required for Dress category.")
        elif cat in ["bottom", "pants", "jeans", "trouser", "skirt", "shorts", "lower"]:
            missing = []
            if self.waist is None or self.waist <= 0:
                missing.append("Waist")
            if self.hips is None or self.hips <= 0:
                missing.append("Hips")
            if self.inseam is None or self.inseam <= 0:
                missing.append("Inseam")
            if missing:
                raise ValueError(f"Required measurement(s) missing for Bottom category: {', '.join(missing)}.")
        else:
            # Unspecified category flexible check
            meas = [self.bust, self.waist, self.hips, self.across_shoulder, self.front_length, self.inseam]
            if not any(v is not None and v > 0 for v in meas) and (self.height is None or self.height <= 0):
                raise ValueError("At least one valid body measurement must be provided in user profile.")

        return self

    def to_normalized_cm(self) -> "UserProfile":
        """
        Returns a copy of the UserProfile with all measurements converted to metric (cm & kg) if in inches/lbs.
        """
        if self.unit == "cm":
            return self

        scale = 2.54
        weight_kg = round(self.weight * 0.453592, 2) if self.weight else None
        return UserProfile(
            height=round(self.height * scale, 2) if self.height else None,
            weight=weight_kg,
            bust=round(self.bust * scale, 2) if self.bust else None,
            waist=round(self.waist * scale, 2) if self.waist else None,
            hips=round(self.hips * scale, 2) if self.hips else None,
            across_shoulder=round(self.across_shoulder * scale, 2) if self.across_shoulder else None,
            front_length=round(self.front_length * scale, 2) if self.front_length else None,
            inseam=round(self.inseam * scale, 2) if self.inseam else None,
            thigh=round(self.thigh * scale, 2) if self.thigh else None,
            sleeve_length=round(self.sleeve_length * scale, 2) if self.sleeve_length else None,
            category=self.category,
            unit="cm",
            preferred_fit=self.preferred_fit
        )

class DimensionFitResult(BaseModel):
    """
    Evaluated result for a single body dimension (chest, waist, shoulder, etc.).
    """
    attribute: str
    classification: Literal["Too Small", "Likely Fit", "Likely Loose", "Not Available in Chart", "Not Provided by User", "Unknown"]
    user_val_cm: Optional[float] = None
    target_min_cm: Optional[float] = None
    target_max_cm: Optional[float] = None
    delta_cm: Optional[float] = None
    provenance: str = "derived"
    note: str = ""

class FitRecommendationResponse(BaseModel):
    """
    Complete FitTwin Size Recommendation Output Response with Rich Explainability & LightGBM suitability scores.
    """
    success: bool = True
    recommended_size: Optional[str] = None
    confidence_score: float = 0.0  # 0.0 to 1.0 (e.g. 0.85 = 85% match confidence)
    confidence_level: Literal["High", "Moderate", "Low"] = "High"
    confidence_reason: Optional[str] = None
    confidence_breakdown: Optional[Dict[str, Any]] = None
    fit_status: str
    preferred_fit_applied: str = "Regular"
    compared_dimensions_count: int = 0
    compared_dimensions: List[str] = []
    ignored_dimensions: List[Dict[str, str]] = []
    dimension_results: Dict[str, DimensionFitResult] = {}
    size_scores: Dict[str, float] = {}  # All candidate scores e.g. {"S": 0.61, "M": 0.91, "L": 0.74}
    explanation_bullets: List[str] = []  # Human readable reason bullet points
    alternative_size: Optional[str] = None
    alternative_reason: Optional[str] = None
    conflict_warning: Optional[str] = None  # e.g. "Bust fits M, but hip space is tight"
    out_of_range_details: Optional[str] = None
    reason: str
    data_quality_warnings: List[str] = []
    is_chart_available: bool = False

    # ReturnGuard Interoperability Contract Fields
    candidate_sizes: List[Dict[str, Any]] = []
    measurement_analysis: Dict[str, Dict[str, Any]] = {}
    measurement_conflicts: List[str] = []
    category: Optional[str] = None
    fit_preference: Optional[str] = None

