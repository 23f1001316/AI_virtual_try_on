from typing import Optional, Literal, Dict, Any, List
from pydantic import BaseModel, Field, field_validator

class UserProfile(BaseModel):
    """
    Pydantic Model for User Measurement Profile & Fit Preferences.
    Handles unit specification, physiological boundary checks, and measurement validation.
    """
    unit: Literal["cm", "in"] = "cm"
    height: float = Field(..., description="Height in cm or in")
    chest: Optional[float] = Field(None, description="Chest measurement in cm or in")
    waist: Optional[float] = Field(None, description="Waist measurement in cm or in")
    shoulder: Optional[float] = Field(None, description="Shoulder width in cm or in")
    hip: Optional[float] = Field(None, description="Hip measurement in cm or in")
    sleeve_length: Optional[float] = Field(None, description="Sleeve length in cm or in")
    preferred_fit: Literal["Slim", "Regular", "Relaxed", "Oversized"] = "Regular"

    @field_validator("height")
    def validate_height(cls, v, info):
        unit = info.data.get("unit", "cm")
        min_val, max_val = (50.0, 250.0) if unit == "cm" else (20.0, 98.0)
        if v <= 0:
            raise ValueError("Height must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Height must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("chest")
    def validate_chest(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (30.0, 200.0) if unit == "cm" else (12.0, 78.0)
        if v <= 0:
            raise ValueError("Chest measurement must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Chest measurement must be between {min_val} and {max_val} {unit}.")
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

    @field_validator("shoulder")
    def validate_shoulder(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (20.0, 100.0) if unit == "cm" else (8.0, 39.0)
        if v <= 0:
            raise ValueError("Shoulder width must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Shoulder width must be between {min_val} and {max_val} {unit}.")
        return v

    @field_validator("hip")
    def validate_hip(cls, v, info):
        if v is None:
            return v
        unit = info.data.get("unit", "cm")
        min_val, max_val = (30.0, 200.0) if unit == "cm" else (12.0, 78.0)
        if v <= 0:
            raise ValueError("Hip measurement must be a positive number.")
        if v < min_val or v > max_val:
            raise ValueError(f"Hip measurement must be between {min_val} and {max_val} {unit}.")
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

    def to_normalized_cm(self) -> "UserProfile":
        """
        Returns a copy of the UserProfile with all measurements converted to cm if in inches.
        """
        if self.unit == "cm":
            return self

        scale = 2.54
        return UserProfile(
            height=round(self.height * scale, 2),
            chest=round(self.chest * scale, 2) if self.chest else None,
            waist=round(self.waist * scale, 2) if self.waist else None,
            shoulder=round(self.shoulder * scale, 2) if self.shoulder else None,
            hip=round(self.hip * scale, 2) if self.hip else None,
            sleeve_length=round(self.sleeve_length * scale, 2) if self.sleeve_length else None,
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
    Complete FitTwin Size Recommendation Output Response.
    """
    success: bool = True
    recommended_size: Optional[str] = None
    confidence_score: float = 0.0  # 0.0 to 1.0 (e.g. 0.85 = 85% match confidence)
    confidence_reason: Optional[str] = None
    confidence_breakdown: Optional[Dict[str, Any]] = None
    fit_status: str
    preferred_fit_applied: str = "Regular"
    compared_dimensions_count: int = 0
    compared_dimensions: List[str] = []
    ignored_dimensions: List[Dict[str, str]] = []
    dimension_results: Dict[str, DimensionFitResult] = {}
    reason: str
    data_quality_warnings: List[str] = []
    is_chart_available: bool = False
