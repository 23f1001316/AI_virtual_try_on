from typing import Dict, Any, List, Optional, Literal, Union
from pydantic import BaseModel, Field
from models.fittwin_models import FitRecommendationResponse, UserProfile

class ExtractedReviewSignal(BaseModel):
    """
    Structured signal extracted from product reviews with evidence tracking.
    """
    signal_category: Literal["fit", "comfort", "quality", "material", "return"]
    signal_key: str  # e.g., "too_small", "explicit_return_mentioned", "poor_quality"
    evidence_count: int
    source_type: str = "reviews"
    sample_quotes: List[str] = []

class ReviewSignal(BaseModel):
    """
    Structured signal extracted from a single product review.
    """
    raw_text: str
    rating: Optional[float] = None
    user_size_purchased: Optional[str] = None
    is_explicit_return: bool = False
    fit_feedback: Optional[Literal["too_small", "too_large", "true_to_size"]] = None
    shrinkage_mentioned: bool = False
    fabric_quality_comment: Optional[str] = None

class ReviewAnalysisSummary(BaseModel):
    """
    Aggregated signals across all parsed product reviews.
    """
    review_coverage: Literal["none", "limited", "sufficient"] = "none"
    total_reviews_parsed: int = 0
    extracted_signals: List[ExtractedReviewSignal] = []
    explicit_return_count: int = 0
    explicit_return_ratio: float = 0.0
    runs_small_count: int = 0
    runs_large_count: int = 0
    true_to_size_count: int = 0
    shrinkage_mention_count: int = 0
    average_rating: Optional[float] = None

class ProductInfo(BaseModel):
    """
    Product metadata information consumed by ReturnGuard.
    """
    product_name: str
    category: Optional[str] = None
    brand: Optional[str] = None
    price: Optional[float] = None
    material: Optional[str] = None
    available_sizes: List[str] = []
    color: Optional[str] = None
    product_description: Optional[str] = None
    size_chart: Optional[Dict[str, Any]] = None

class UserReturnPreferences(BaseModel):
    """
    User fit and tolerance preferences.
    """
    preferred_fit: str = "Regular"
    preferred_comfort: Optional[str] = None
    tolerance_for_tight_fit: float = 0.5  # 0.0 (strict) to 1.0 (flexible)
    tolerance_for_loose_fit: float = 0.5

class ReturnGuardInput(BaseModel):
    """
    Inputs consumed by ReturnGuard including actual customer size selection.
    """
    selected_size: Optional[str] = Field(None, description="Size customer actually selected")
    fittwin_output: Optional[Union[FitRecommendationResponse, Dict[str, Any]]] = None
    product_info: Optional[ProductInfo] = None
    reviews_data: Optional[List[Dict[str, Any]]] = []
    user_preference: Optional[UserReturnPreferences] = None

class ReturnGuardDataCoverage(BaseModel):
    """
    Transparency metadata showing information availability.
    """
    has_fittwin_data: bool = False
    has_product_metadata: bool = False
    has_review_data: bool = False
    review_coverage: Literal["none", "limited", "sufficient"] = "none"
    parsed_review_count: int = 0
    compared_dimensions_count: int = 0

class ReturnGuardOutput(BaseModel):
    """
    Structured ReturnGuard Output Contract.
    """
    success: bool = True
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    risk_score: float = Field(..., ge=0.0, le=1.0, description="Deterministic normalized risk score between 0.0 (lowest risk) and 1.0 (highest risk)")
    risk_points: int = Field(0, description="Accumulated transparent risk points")
    selected_size: Optional[str] = None
    recommended_size: Optional[str] = None
    fit_score: Optional[float] = None
    confidence: float = Field(..., ge=0.0, le=1.0, description="Assessment reliability confidence between 0.0 and 1.0")
    recommended_action: str = ""
    recommendation: Optional[str] = None
    reasons: List[str] = []
    positive_signals: List[str] = []
    risk_signals: List[str] = []
    extracted_signals: List[ExtractedReviewSignal] = []
    data_coverage: Optional[ReturnGuardDataCoverage] = None

