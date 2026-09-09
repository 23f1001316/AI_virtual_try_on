import os
import logging
from typing import Dict, Any, List, Optional, Tuple
from models.fittwin_models import UserProfile, DimensionFitResult, FitRecommendationResponse
from config.vton_config import get_fitting_config

logger = logging.getLogger(__name__)

class FitTwinCalculatorService:
    """
    Deterministic & Explainable Fit Calculation Engine for FitTwin.
    Performs dimensional variance matching, category weighting, tolerance adjustment
    based on preferred fit, and generates transparent size recommendations.
    """

    # Fit Preference Tolerances (in metric cm)
    # [tightness_tolerance, looseness_tolerance]
    TOLERANCE_MAP = {
        "Slim": (1.0, 1.5),
        "Regular": (2.0, 3.0),
        "Relaxed": (2.0, 5.0),
        "Oversized": (2.0, 8.0)
    }

    # Attribute Weights by Garment Category Group
    GARMENT_WEIGHTS = {
        "upper": {"chest": 0.45, "waist": 0.25, "shoulder": 0.15, "top_length": 0.10, "sleeve_length": 0.05},
        "dress": {"chest": 0.30, "waist": 0.30, "hip": 0.25, "shoulder": 0.10, "dress_length": 0.05},
        "lower": {"waist": 0.60, "hip": 0.40},
        "general": {"chest": 0.50, "waist": 0.50}
    }

    def _get_category_group(self, category: Optional[str]) -> str:
        if not category or not isinstance(category, str):
            return "general"
        cat_lower = category.lower().strip()
        if any(k in cat_lower for k in ["dress", "gown", "frock", "overall"]):
            return "dress"
        if any(k in cat_lower for k in ["pant", "jeans", "trouser", "skirt", "short", "bottom"]):
            return "lower"
        return "upper"

    def evaluate_dimension(
        self,
        attr_name: str,
        user_val_cm: Optional[float],
        meas_data: Optional[Dict[str, Any]],
        preferred_fit: str
    ) -> DimensionFitResult:
        """
        Evaluates a single dimension (e.g. chest, waist) deterministically.
        """
        user_has_val = user_val_cm is not None and user_val_cm > 0
        chart_has_val = (
            meas_data is not None
            and isinstance(meas_data, dict)
            and meas_data.get("normalized_min") is not None
            and meas_data.get("normalized_max") is not None
        )

        if user_has_val and not chart_has_val:
            return DimensionFitResult(
                attribute=attr_name,
                classification="Not Available in Chart",
                user_val_cm=user_val_cm,
                provenance="not_in_chart",
                note=f"{attr_name.replace('_', ' ').capitalize()} dimension not provided by retailer in product size chart."
            )

        if not user_has_val and chart_has_val:
            target_min = meas_data.get("normalized_min")
            target_max = meas_data.get("normalized_max")
            return DimensionFitResult(
                attribute=attr_name,
                classification="Not Provided by User",
                user_val_cm=None,
                target_min_cm=target_min,
                target_max_cm=target_max,
                provenance="omitted_by_user",
                note=f"{attr_name.replace('_', ' ').capitalize()} measurement omitted in your profile."
            )

        if not user_has_val and not chart_has_val:
            return DimensionFitResult(
                attribute=attr_name,
                classification="Not Available in Chart",
                user_val_cm=None,
                provenance="absent",
                note=f"{attr_name.replace('_', ' ').capitalize()} dimension is absent from both profile and size chart."
            )

        target_min = meas_data.get("normalized_min")
        target_max = meas_data.get("normalized_max")
        target_mid = (target_min + target_max) / 2.0
        delta_cm = round(user_val_cm - target_mid, 2)

        tight_tol, loose_tol = self.TOLERANCE_MAP.get(preferred_fit, (2.0, 3.0))

        # Check classification boundaries
        if user_val_cm > (target_max + tight_tol):
            classification = "Too Small"
            diff = round(user_val_cm - target_max, 1)
            note = f"Garment is too small across {attr_name.replace('_', ' ')} ({diff} cm over maximum target)."
        elif user_val_cm < (target_min - loose_tol):
            classification = "Likely Loose"
            diff = round(target_min - user_val_cm, 1)
            note = f"Garment is loose across {attr_name.replace('_', ' ')} ({diff} cm under minimum target)."
        else:
            classification = "Likely Fit"
            note = f"Fits comfortably across {attr_name.replace('_', ' ')} (target range: {target_min}-{target_max} cm)."

        return DimensionFitResult(
            attribute=attr_name,
            classification=classification,
            user_val_cm=user_val_cm,
            target_min_cm=target_min,
            target_max_cm=target_max,
            delta_cm=delta_cm,
            provenance="derived",
            note=note
        )

class LightGBMFitModel:
    """
    ML-ready LightGBM Predictor Wrapper for FitTwin.
    Evaluates fit suitability probability per size candidate using tabular body & garment feature vectors.
    Falls back cleanly to the deterministic measurement-matching baseline when model weights are uninitialized.
    """
    def __init__(self, model_path: Optional[str] = None):
        self.model = None
        self.is_loaded = False
        default_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", "fittwin_lightgbm_model.joblib")
        target_path = model_path or default_path
        if os.path.exists(target_path):
            self.load_model(target_path)

    def load_model(self, model_path: str):
        try:
            import joblib
            self.model = joblib.load(model_path)
            self.is_loaded = True
            logger.info(f"[LightGBMFitModel] Successfully loaded trained LightGBM model from {model_path}")
        except Exception as e:
            logger.info(f"[LightGBMFitModel] Model load note: {e}. Defaulting to deterministic distance baseline.")
            self.is_loaded = False

    def predict_suitability(
        self,
        user_profile: UserProfile,
        garment_measurements: Dict[str, Any],
        garment_category: str,
        preferred_fit: str
    ) -> Optional[float]:
        """
        Calculates fit suitability probability score between 0.0 and 1.0 for a size candidate.
        Returns None if model is uninitialized, triggering baseline fallback.
        """
        if not self.is_loaded or self.model is None:
            return None
        try:
            norm_user = user_profile.to_normalized_cm()
            
            cat_map = {"top": 0, "upper": 0, "dress": 1, "bottom": 2, "lower": 2}
            fit_map = {"Slim": 0, "Regular": 1, "Relaxed": 2, "Oversized": 3}

            cat_code = cat_map.get((garment_category or "top").lower().strip(), 0)
            fit_code = fit_map.get(preferred_fit or "Regular", 1)

            h = norm_user.height or 168.0
            w = norm_user.weight or 68.0
            bust_val = norm_user.bust or norm_user.chest or 92.0
            waist_val = norm_user.waist or 76.0
            hips_val = norm_user.hips or norm_user.hip or 98.0
            sh_val = norm_user.across_shoulder or norm_user.shoulder or 41.0
            ins_val = norm_user.inseam or 78.0

            # Target garment midpoints
            g_bust = bust_val
            g_waist = waist_val
            g_hips = hips_val

            if isinstance(garment_measurements, dict):
                b_dict = garment_measurements.get("bust") or garment_measurements.get("chest")
                if b_dict and isinstance(b_dict, dict) and b_dict.get("normalized_min") is not None:
                    g_bust = (b_dict["normalized_min"] + b_dict["normalized_max"]) / 2.0

                w_dict = garment_measurements.get("waist")
                if w_dict and isinstance(w_dict, dict) and w_dict.get("normalized_min") is not None:
                    g_waist = (w_dict["normalized_min"] + w_dict["normalized_max"]) / 2.0

                h_dict = garment_measurements.get("hips") or garment_measurements.get("hip")
                if h_dict and isinstance(h_dict, dict) and h_dict.get("normalized_min") is not None:
                    g_hips = (h_dict["normalized_min"] + h_dict["normalized_max"]) / 2.0

            d_bust = bust_val - g_bust
            d_waist = waist_val - g_waist
            d_hips = hips_val - g_hips

            features = [
                [h, w, bust_val, waist_val, hips_val, sh_val, ins_val,
                 cat_code, fit_code, g_bust, g_waist, g_hips,
                 d_bust, d_waist, d_hips]
            ]

            probas = self.model.predict_proba(features)[0]
            # Class 1 = Optimal Fit (Kept)
            optimal_proba = round(float(probas[1]), 4)
            return optimal_proba
        except Exception as e:
            logger.error(f"[LightGBMFitModel] Prediction error: {e}")
            return None

lightgbm_fit_model = LightGBMFitModel()

class FitTwinCalculatorService:
    """
    Deterministic & Explainable Fit Calculation Engine for FitTwin.
    Performs category-specific dimensional variance matching (TOP, DRESS, BOTTOM),
    tolerance adjustment based on preferred fit, and generates transparent size recommendations.
    """

    # Fit Preference Tolerances (in metric cm)
    TOLERANCE_MAP = {
        "Slim": (1.0, 1.5),
        "Regular": (2.0, 3.0),
        "Relaxed": (2.0, 5.0),
        "Oversized": (2.0, 8.0)
    }

    def _get_category_group(self, category: Optional[str]) -> str:
        if not category or not isinstance(category, str):
            return "top"
        cat_lower = category.lower().strip()
        if any(k in cat_lower for k in ["dress", "gown", "frock", "overall", "maxi", "midi", "mini"]):
            return "dress"
        if any(k in cat_lower for k in ["pant", "jeans", "trouser", "skirt", "short", "bottom", "lower"]):
            return "bottom"
        return "top"

    def evaluate_dimension(
        self,
        attr_name: str,
        user_val_cm: Optional[float],
        meas_data: Optional[Dict[str, Any]],
        preferred_fit: str
    ) -> DimensionFitResult:
        """
        Evaluates a single dimension (e.g. chest, waist, hip, inseam) deterministically.
        """
        user_has_val = user_val_cm is not None and user_val_cm > 0
        chart_has_val = (
            meas_data is not None
            and isinstance(meas_data, dict)
            and meas_data.get("normalized_min") is not None
            and meas_data.get("normalized_max") is not None
        )

        if user_has_val and not chart_has_val:
            return DimensionFitResult(
                attribute=attr_name,
                classification="Not Available in Chart",
                user_val_cm=user_val_cm,
                provenance="not_in_chart",
                note=f"{attr_name.replace('_', ' ').capitalize()} dimension not provided by retailer in product size chart."
            )

        if not user_has_val and chart_has_val:
            target_min = meas_data.get("normalized_min")
            target_max = meas_data.get("normalized_max")
            return DimensionFitResult(
                attribute=attr_name,
                classification="Not Provided by User",
                user_val_cm=None,
                target_min_cm=target_min,
                target_max_cm=target_max,
                provenance="omitted_by_user",
                note=f"{attr_name.replace('_', ' ').capitalize()} measurement omitted in your profile."
            )

        if not user_has_val and not chart_has_val:
            return DimensionFitResult(
                attribute=attr_name,
                classification="Not Available in Chart",
                user_val_cm=None,
                provenance="absent",
                note=f"{attr_name.replace('_', ' ').capitalize()} dimension is absent from both profile and size chart."
            )

        target_min = meas_data.get("normalized_min")
        target_max = meas_data.get("normalized_max")
        target_mid = (target_min + target_max) / 2.0
        delta_cm = round(user_val_cm - target_mid, 2)

        tight_tol, loose_tol = self.TOLERANCE_MAP.get(preferred_fit, (2.0, 3.0))

        # Check classification boundaries
        if user_val_cm > (target_max + tight_tol):
            classification = "Too Small"
            diff = round(user_val_cm - target_max, 1)
            note = f"Garment is too small across {attr_name.replace('_', ' ')} ({diff} cm over maximum target)."
        elif user_val_cm < (target_min - loose_tol):
            classification = "Likely Loose"
            diff = round(target_min - user_val_cm, 1)
            note = f"Garment is loose across {attr_name.replace('_', ' ')} ({diff} cm under minimum target)."
        else:
            classification = "Likely Fit"
            note = f"Fits comfortably across {attr_name.replace('_', ' ')} (target range: {target_min}-{target_max} cm)."

        return DimensionFitResult(
            attribute=attr_name,
            classification=classification,
            user_val_cm=user_val_cm,
            target_min_cm=target_min,
            target_max_cm=target_max,
            delta_cm=delta_cm,
            provenance="derived",
            note=note
        )

    def calculate_fit(
        self,
        user_profile: UserProfile,
        size_chart: Dict[str, Any],
        garment_category: Optional[str] = None
    ) -> FitRecommendationResponse:
        """
        Main calculation function comparing normalized user profile against product size chart.
        Calculates size recommendation dynamically based strictly on available, matching dimensions.
        Support distinct category schemas (TOP, DRESS, BOTTOM) and LightGBM model fallback.
        """
        data_warnings = []

        # 1. Check if size chart is available
        if not size_chart or not size_chart.get("is_available") or not size_chart.get("sizes"):
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=0.0,
                confidence_level="Low",
                fit_status="SIZE_CHART_UNAVAILABLE",
                preferred_fit_applied=user_profile.preferred_fit,
                dimension_results={},
                explanation_bullets=["Size chart is not available for this retailer product URL."],
                reason="Unable to confidently recommend a size. Size chart unavailable for this product.",
                data_quality_warnings=["Size chart unavailable for this product."],
                is_chart_available=False
            )

        # 2. Normalize User Profile to Metric (cm & kg)
        norm_user = user_profile.to_normalized_cm()
        pref_fit = norm_user.preferred_fit

        if size_chart.get("original_unit") == "unknown":
            data_warnings.append("Original size chart unit was unverified; comparison performed assuming metric standards.")

        sizes_list = size_chart.get("sizes", [])
        fit_config = get_fitting_config(garment_category or size_chart.get("garment_category"))
        category_weights = fit_config["attribute_weights"]
        req_cat = fit_config["category"]

        fitting_log_msg = f"[FitTwin] Evaluating category: '{req_cat.upper()}' with weights {category_weights}"
        logger.info(fitting_log_msg)
        print(fitting_log_msg)

        # Distinct Canonical Attributes per Category
        if req_cat == "dress":
            canonical_attrs = ["bust", "waist", "hips", "across_shoulder", "front_length"]
        elif req_cat == "bottom":
            canonical_attrs = ["waist", "hips", "inseam", "front_length", "across_shoulder", "thigh"]
        else:  # top
            canonical_attrs = ["bust", "across_shoulder", "waist", "front_length", "sleeve_length"]

        user_dim_map = {
            "bust": norm_user.bust,
            "waist": norm_user.waist,
            "across_shoulder": norm_user.across_shoulder,
            "hips": norm_user.hips,
            "inseam": norm_user.inseam,
            "front_length": norm_user.front_length,
            "thigh": norm_user.thigh,
            "sleeve_length": norm_user.sleeve_length,
            "height": norm_user.height,
            "weight": norm_user.weight,
            # Legacy fallback keys
            "chest": norm_user.bust,
            "hip": norm_user.hips,
            "shoulder": norm_user.across_shoulder,
            "top_length": norm_user.front_length,
            "dress_length": norm_user.front_length
        }

        # Find all attributes present in the product size chart
        chart_attrs = set()
        for size_entry in sizes_list:
            meas = size_entry.get("measurements") or {}
            for attr_name, val_dict in meas.items():
                if val_dict and isinstance(val_dict, dict) and val_dict.get("normalized_min") is not None:
                    # Normalize chart attribute aliases to canonical keys
                    norm_attr = attr_name
                    if attr_name == "chest": norm_attr = "bust"
                    elif attr_name == "hip": norm_attr = "hips"
                    elif attr_name == "shoulder": norm_attr = "across_shoulder"
                    elif attr_name in ["top_length", "dress_length", "length", "garment_length"]: norm_attr = "front_length"
                    chart_attrs.add(norm_attr)

        # 3. Determine Compared & Ignored Dimensions
        compared_dimensions = [
            attr for attr in canonical_attrs
            if user_dim_map.get(attr) is not None and attr in chart_attrs
        ]
        compared_dimensions_count = len(compared_dimensions)

        def format_attr_name(a: str) -> str:
            name_map = {
                "bust": "Bust",
                "waist": "Waist",
                "hips": "Hips",
                "across_shoulder": "Across Shoulder",
                "front_length": "Front Length",
                "inseam": "Inseam",
                "thigh": "Thigh",
                "sleeve_length": "Sleeve Length",
                "height": "Height",
                "weight": "Weight"
            }
            return name_map.get(a, a.replace('_', ' ').title())

        ignored_dimensions = []
        for attr in canonical_attrs:
            u_has = user_dim_map.get(attr) is not None
            c_has = attr in chart_attrs
            attr_label = format_attr_name(attr)

            if u_has and not c_has:
                ignored_dimensions.append({
                    "attribute": attr,
                    "reason": f"Retailer chart does not provide {attr_label}"
                })
            elif not u_has and c_has:
                ignored_dimensions.append({
                    "attribute": attr,
                    "reason": f"Omitted in your profile"
                })

        candidate_evaluations = []

        # 4. Evaluate Each Size Candidate (S, M, L, XL...)
        for size_entry in sizes_list:
            size_label = size_entry.get("size")
            raw_measurements = size_entry.get("measurements") or {}

            # Map raw measurements dictionary keys to canonical keys
            measurements = {}
            for k, v in raw_measurements.items():
                c_key = k
                if k == "chest": c_key = "bust"
                elif k == "hip": c_key = "hips"
                elif k == "shoulder": c_key = "across_shoulder"
                elif k in ["top_length", "dress_length", "length", "garment_length"]: c_key = "front_length"
                measurements[c_key] = v

            # Check if LightGBM model score available
            ml_score = lightgbm_fit_model.predict_suitability(
                user_profile=norm_user,
                garment_measurements=measurements,
                garment_category=req_cat,
                preferred_fit=pref_fit
            )

            dim_results = {}
            weighted_score = 0.0
            total_weight = 0.0
            evaluated_count = 0
            has_too_small = False

            relevant_attrs = [
                attr for attr in canonical_attrs
                if (user_dim_map.get(attr) is not None) or (measurements.get(attr) is not None)
            ]

            for attr in relevant_attrs:
                u_val = user_dim_map.get(attr)
                m_val = measurements.get(attr)
                weight = category_weights.get(attr, 0.20)

                dim_res = self.evaluate_dimension(attr, u_val, m_val, pref_fit)
                dim_results[attr] = dim_res

                if dim_res.classification in ["Likely Fit", "Likely Loose", "Too Small"]:
                    if dim_res.classification == "Too Small":
                        has_too_small = True
                        dim_score = 0.0
                    elif dim_res.classification == "Likely Fit":
                        dim_score = 1.0
                    elif dim_res.classification == "Likely Loose":
                        dim_score = 0.60
                    else:
                        dim_score = 0.0

                    weighted_score += dim_score * weight
                    total_weight += weight
                    evaluated_count += 1

            if ml_score is not None:
                final_score = ml_score
            else:
                final_score = (weighted_score / total_weight) if total_weight > 0 else 0.0

            if has_too_small:
                final_score *= 0.20

            candidate_evaluations.append({
                "size_label": size_label,
                "score": round(final_score, 2),
                "dimension_results": dim_results,
                "has_too_small": has_too_small,
                "evaluated_count": evaluated_count,
                "measurements": measurements
            })

        if not candidate_evaluations:
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=0.0,
                confidence_level="Low",
                fit_status="INSUFFICIENT_DATA",
                preferred_fit_applied=pref_fit,
                compared_dimensions_count=0,
                compared_dimensions=[],
                ignored_dimensions=ignored_dimensions,
                dimension_results={},
                explanation_bullets=["No processable size entries found in the size guide."],
                reason="Unable to calculate size recommendation. Size chart contains no processable measurements.",
                data_quality_warnings=data_warnings,
                is_chart_available=True
            )

        # Sort candidate sizes by fit score descending
        candidate_evaluations.sort(key=lambda x: x["score"], reverse=True)
        best_candidate = candidate_evaluations[0]

        best_score = best_candidate["score"]
        best_size = best_candidate["size_label"]
        best_dim_results = best_candidate["dimension_results"]

        # Collect size_scores dictionary across all evaluated sizes
        size_scores = {cand["size_label"]: cand["score"] for cand in candidate_evaluations}

        if compared_dimensions_count == 0:
            conf_reason = "Insufficient data. No overlapping measurements found between your profile and the retailer size chart."
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=0.0,
                confidence_level="Low",
                confidence_reason=conf_reason,
                confidence_breakdown={
                    "dimensional_match_score": 0.0,
                    "coverage_factor": 0.0,
                    "data_quality_factor": 0.0,
                    "compared_dimensions_count": 0,
                    "confidence_reason": conf_reason
                },
                fit_status="INSUFFICIENT_DATA",
                preferred_fit_applied=pref_fit,
                compared_dimensions_count=0,
                compared_dimensions=[],
                ignored_dimensions=ignored_dimensions,
                dimension_results=best_dim_results,
                size_scores=size_scores,
                explanation_bullets=["Product size guide does not contain comparable body measurements."],
                reason="Unable to calculate a reliable dimensional recommendation because the product size chart does not contain measurements that can be compared with the provided profile.",
                data_quality_warnings=data_warnings,
                is_chart_available=True
            )

        # 5. Compute Reliability-Based Confidence Score
        s_match = best_score
        if compared_dimensions_count >= 3:
            f_coverage = 1.00
        elif compared_dimensions_count == 2:
            f_coverage = 0.85
        elif compared_dimensions_count == 1:
            f_coverage = 0.60
        else:
            f_coverage = 0.00

        f_quality = 1.00
        if size_chart.get("original_unit") == "unknown":
            f_quality *= 0.85

        raw_confidence = s_match * f_coverage * f_quality
        confidence_score = round(min(1.0, max(0.0, raw_confidence)), 2)

        # 6. Generate Bullet Explanations & Conflict Detection
        explanation_bullets = []
        conflict_warning = None

        # Check dimension matches for best size
        for attr_key in canonical_attrs:
            res = best_dim_results.get(attr_key)
            if not res or res.classification not in ["Likely Fit", "Likely Loose", "Too Small"]:
                continue
            lbl = format_attr_name(attr_key)
            u_v = res.user_val_cm
            t_min = res.target_min_cm
            t_max = res.target_max_cm

            if res.classification == "Likely Fit":
                explanation_bullets.append(f"✓ {lbl} ({u_v} cm) matches recommended target range ({t_min}-{t_max} cm).")
            elif res.classification == "Likely Loose":
                explanation_bullets.append(f"✓ {lbl} ({u_v} cm) has comfortable ease for a {pref_fit.lower()} fit.")

        # DRESS CONFLICT DETECTION: Bust fits, but Hips tight!
        if req_cat == "dress":
            bust_res = best_dim_results.get("bust") or best_dim_results.get("chest")
            hips_res = best_dim_results.get("hips") or best_dim_results.get("hip")
            if bust_res and bust_res.classification == "Likely Fit":
                if hips_res and (hips_res.classification == "Too Small" or (norm_user.hips and hips_res.target_max_cm and norm_user.hips > (hips_res.target_max_cm - 1.0))):
                    conflict_warning = f"Size {best_size} fits your bust ({norm_user.bust} cm) well, but your hips measurement ({norm_user.hips} cm) is tight/close to the upper limit of Size {best_size}."
                    explanation_bullets.append(f"⚠️ Hips measurement ({norm_user.hips} cm) is near upper capacity of Size {best_size}.")

        # TOP CONFLICT DETECTION: Bust fits, shoulder bottleneck
        if req_cat == "top":
            bust_res = best_dim_results.get("bust") or best_dim_results.get("chest")
            sh_res = best_dim_results.get("across_shoulder") or best_dim_results.get("shoulder")
            if bust_res and bust_res.classification == "Likely Fit" and sh_res and sh_res.classification == "Too Small":
                conflict_warning = f"Size {best_size} fits your bust well, but your shoulder width ({norm_user.across_shoulder} cm) is broader than the Size {best_size} shoulder width."

        # 7. Borderline Case & Alternative Size Logic
        alternative_size = None
        alternative_reason = None
        confidence_level = "High" if confidence_score >= 0.75 else ("Moderate" if confidence_score >= 0.45 else "Low")

        if len(candidate_evaluations) >= 2:
            second_cand = candidate_evaluations[1]
            score_diff = best_score - second_cand["score"]
            if score_diff < 0.10 and second_cand["score"] >= 0.40:
                confidence_level = "Moderate"
                alternative_size = second_cand["size_label"]
                alternative_reason = f"Sizes {best_size} and {alternative_size} are close matches ({round(best_score*100)}% vs {round(second_cand['score']*100)}%). Size {best_size} provides a slightly closer overall measurement fit."

        # Out of Range handling if best score is poor
        out_of_range_details = None
        if best_score < 0.35 or best_candidate["has_too_small"]:
            out_of_range_details = f"Your measurements exceed the available target bounds for Size {best_size}."
            confidence_level = "Low"
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=confidence_score,
                confidence_level=confidence_level,
                confidence_reason=f"No strong size match found for your measurements.",
                confidence_breakdown={
                    "dimensional_match_score": round(best_score, 2),
                    "coverage_factor": round(f_coverage, 2),
                    "confidence_reason": f"No strong size match found."
                },
                fit_status="NO_SUITABLE_SIZE",
                preferred_fit_applied=pref_fit,
                compared_dimensions_count=compared_dimensions_count,
                compared_dimensions=compared_dimensions,
                ignored_dimensions=ignored_dimensions,
                dimension_results=best_dim_results,
                size_scores=size_scores,
                explanation_bullets=explanation_bullets or ["Available sizes are either too small or outside your measurement profile range."],
                out_of_range_details=out_of_range_details,
                reason="Unable to confidently recommend a size. Available product sizes are either too small or fall outside your measurement range.",
                data_quality_warnings=data_warnings,
                is_chart_available=True
            )

        compared_names_display = [format_attr_name(attr) for attr in compared_dimensions]
        dims_joined = ", ".join(compared_names_display)
        conf_reason = f"{confidence_level} confidence ({round(confidence_score * 100)}%) based on matches across {compared_dimensions_count} comparable measurements ({dims_joined})."

        conf_breakdown = {
            "dimensional_match_score": round(s_match, 2),
            "coverage_factor": round(f_coverage, 2),
            "data_quality_factor": round(f_quality, 2),
            "compared_dimensions_count": compared_dimensions_count,
            "confidence_reason": conf_reason
        }

        # Primary summary reason
        if len(compared_names_display) == 1:
            reason_msg = f"Size {best_size} is recommended based on the available {compared_names_display[0]} measurement."
        elif len(compared_names_display) > 1:
            dims_list_str = ", ".join(compared_names_display[:-1]) + " and " + compared_names_display[-1]
            reason_msg = f"Size {best_size} is recommended based on the closest match across {dims_list_str}."
        else:
            reason_msg = f"Size {best_size} is recommended as the best candidate based on your provided measurements."

        fit_status = "OPTIMAL_FIT" if confidence_score >= 0.80 else "ACCEPTABLE_FIT"

        return FitRecommendationResponse(
            success=True,
            recommended_size=best_size,
            confidence_score=confidence_score,
            confidence_level=confidence_level,
            confidence_reason=conf_reason,
            confidence_breakdown=conf_breakdown,
            fit_status=fit_status,
            preferred_fit_applied=pref_fit,
            compared_dimensions_count=compared_dimensions_count,
            compared_dimensions=compared_dimensions,
            ignored_dimensions=ignored_dimensions,
            dimension_results=best_dim_results,
            size_scores=size_scores,
            explanation_bullets=explanation_bullets,
            alternative_size=alternative_size,
            alternative_reason=alternative_reason,
            conflict_warning=conflict_warning,
            reason=reason_msg,
            data_quality_warnings=data_warnings,
            is_chart_available=True
        )

    def get_category_group(self, category: Optional[str]) -> str:
        return self._get_category_group(category)

fittwin_calculator = FitTwinCalculatorService()
