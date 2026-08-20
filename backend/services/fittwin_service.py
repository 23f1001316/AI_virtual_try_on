import logging
from typing import Dict, Any, List, Optional, Tuple
from models.fittwin_models import UserProfile, DimensionFitResult, FitRecommendationResponse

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
        "upper": {"chest": 0.6, "waist": 0.3, "shoulder": 0.1},
        "lower": {"waist": 0.6, "hip": 0.4},
        "dress": {"chest": 0.4, "waist": 0.4, "hip": 0.2},
        "general": {"chest": 0.5, "waist": 0.5}
    }

    def _get_category_group(self, category: Optional[str]) -> str:
        if not category or not isinstance(category, str):
            return "general"
        cat_lower = category.lower().strip()
        if any(k in cat_lower for k in ["dress", "gown", "frock"]):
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
        Classifies as:
        - 'Likely Fit', 'Too Small', 'Likely Loose' when both user measurement and product target range exist.
        - 'Not Available in Chart' when user measurement exists but product size chart lacks this dimension.
        - 'Not Provided by User' when product target range exists but user omitted this measurement.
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
                note=f"{attr_name.capitalize()} dimension not provided by retailer in product size chart."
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
                note=f"{attr_name.capitalize()} measurement omitted in your profile."
            )

        if not user_has_val and not chart_has_val:
            return DimensionFitResult(
                attribute=attr_name,
                classification="Not Available in Chart",
                user_val_cm=None,
                provenance="absent",
                note=f"{attr_name.capitalize()} dimension is absent from both profile and size chart."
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
            note = f"Garment is too small across {attr_name} ({diff} cm over maximum target)."
        elif user_val_cm < (target_min - loose_tol):
            classification = "Likely Loose"
            diff = round(target_min - user_val_cm, 1)
            note = f"Garment is loose across {attr_name} ({diff} cm under minimum target)."
        else:
            classification = "Likely Fit"
            note = f"Fits comfortably across {attr_name} (target range: {target_min}-{target_max} cm)."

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
        """
        data_warnings = []

        # 1. Check if size chart is available
        if not size_chart or not size_chart.get("is_available") or not size_chart.get("sizes"):
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=0.0,
                fit_status="SIZE_CHART_UNAVAILABLE",
                preferred_fit_applied=user_profile.preferred_fit,
                dimension_results={},
                reason="Unable to confidently recommend a size. Size chart unavailable for this product.",
                data_quality_warnings=["Size chart unavailable for this product."],
                is_chart_available=False
            )

        # 2. Normalize User Profile to Metric (cm)
        norm_user = user_profile.to_normalized_cm()
        pref_fit = norm_user.preferred_fit

        if size_chart.get("original_unit") == "unknown":
            data_warnings.append("Original size chart unit was unverified; comparison performed assuming metric standards.")

        sizes_list = size_chart.get("sizes", [])
        category_group = self.get_category_group(garment_category or size_chart.get("garment_category"))
        category_weights = self.GARMENT_WEIGHTS.get(category_group, self.GARMENT_WEIGHTS["general"])

        canonical_attrs = ["chest", "waist", "shoulder", "hip", "sleeve_length"]
        user_dim_map = {
            "chest": norm_user.chest,
            "waist": norm_user.waist,
            "shoulder": norm_user.shoulder,
            "hip": norm_user.hip,
            "sleeve_length": norm_user.sleeve_length
        }

        # Find all attributes present in the product size chart
        chart_attrs = set()
        for size_entry in sizes_list:
            meas = size_entry.get("measurements", {})
            for attr_name, val_dict in meas.items():
                if val_dict and isinstance(val_dict, dict) and val_dict.get("normalized_min") is not None:
                    chart_attrs.add(attr_name)

        # 3. Determine Compared & Ignored Dimensions
        compared_dimensions = [
            attr for attr in canonical_attrs
            if user_dim_map.get(attr) is not None and attr in chart_attrs
        ]
        compared_dimensions_count = len(compared_dimensions)

        ignored_dimensions = []
        for attr in canonical_attrs:
            u_has = user_dim_map.get(attr) is not None
            c_has = attr in chart_attrs
            attr_label = "Bust" if attr == "chest" else attr.capitalize()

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

        # 4. Evaluate Each Size Candidate
        for size_entry in sizes_list:
            size_label = size_entry.get("size")
            measurements = size_entry.get("measurements", {})

            dim_results = {}
            weighted_score = 0.0
            total_weight = 0.0
            evaluated_count = 0
            has_too_small = False

            # Collect dimensions present in either user profile or chart
            relevant_attrs = [
                attr for attr in canonical_attrs
                if (user_dim_map.get(attr) is not None) or (measurements.get(attr) is not None)
            ]

            for attr in relevant_attrs:
                u_val = user_dim_map.get(attr)
                m_val = measurements.get(attr)
                weight = category_weights.get(attr, 0.3)

                dim_res = self.evaluate_dimension(attr, u_val, m_val, pref_fit)
                dim_results[attr] = dim_res

                # Only include in weighted score if BOTH user value and chart measurement exist
                if dim_res.classification in ["Likely Fit", "Likely Loose", "Too Small"]:
                    if dim_res.classification == "Too Small":
                        has_too_small = True
                        dim_score = 0.0
                    elif dim_res.classification == "Likely Fit":
                        dim_score = 1.0
                    elif dim_res.classification == "Likely Loose":
                        dim_score = 0.6
                    else:
                        dim_score = 0.0

                    weighted_score += dim_score * weight
                    total_weight += weight
                    evaluated_count += 1

            final_score = (weighted_score / total_weight) if total_weight > 0 else 0.0
            if has_too_small:
                final_score *= 0.2

            candidate_evaluations.append({
                "size_label": size_label,
                "score": round(final_score, 2),
                "dimension_results": dim_results,
                "has_too_small": has_too_small,
                "evaluated_count": evaluated_count
            })

        if not candidate_evaluations:
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=0.0,
                fit_status="INSUFFICIENT_DATA",
                preferred_fit_applied=pref_fit,
                compared_dimensions_count=0,
                compared_dimensions=[],
                ignored_dimensions=ignored_dimensions,
                dimension_results={},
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

        if compared_dimensions_count == 0:
            conf_reason = "Insufficient data. No overlapping measurements found between your profile and the retailer size chart."
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=0.0,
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
        diag = size_chart.get("diagnostics", {})
        if diag and diag.get("unsupported_headers"):
            f_quality *= 0.95

        raw_confidence = s_match * f_coverage * f_quality
        confidence_score = round(min(1.0, max(0.0, raw_confidence)), 2)

        # Display names for explanation & confidence notes
        def format_attr_display(attr_name: str) -> str:
            if attr_name == "chest":
                return "Bust" if "bust" in str(size_chart).lower() else "Chest"
            if attr_name == "sleeve_length":
                return "Sleeve"
            return attr_name.capitalize()

        compared_names_display = [format_attr_display(attr) for attr in compared_dimensions]
        dims_joined = ", ".join(compared_names_display)

        if compared_dimensions_count == 1:
            conf_reason = f"Conservative confidence ({round(confidence_score * 100)}%) because recommendation is based on only 1 available comparable measurement ({dims_joined})."
        elif compared_dimensions_count == 2:
            conf_reason = f"Good confidence ({round(confidence_score * 100)}%) based on matches across 2 comparable measurements ({dims_joined})."
        else:
            conf_reason = f"High confidence ({round(confidence_score * 100)}%) based on matches across {compared_dimensions_count} comparable measurements ({dims_joined})."

        conf_breakdown = {
            "dimensional_match_score": round(s_match, 2),
            "coverage_factor": round(f_coverage, 2),
            "data_quality_factor": round(f_quality, 2),
            "compared_dimensions_count": compared_dimensions_count,
            "confidence_reason": conf_reason
        }

        if best_score < 0.35 or best_candidate["has_too_small"]:
            return FitRecommendationResponse(
                success=True,
                recommended_size=None,
                confidence_score=confidence_score,
                confidence_reason=conf_reason,
                confidence_breakdown=conf_breakdown,
                fit_status="NO_SUITABLE_SIZE",
                preferred_fit_applied=pref_fit,
                compared_dimensions_count=compared_dimensions_count,
                compared_dimensions=compared_dimensions,
                ignored_dimensions=ignored_dimensions,
                dimension_results=best_dim_results,
                reason="Unable to confidently recommend a size. Available product sizes are either too small or fall outside your measurement range.",
                data_quality_warnings=data_warnings,
                is_chart_available=True
            )

        # 6. Generate Truthful Explanation
        if len(compared_names_display) == 1:
            reason_msg = f"Size {best_size} is recommended based on the available {compared_names_display[0]} measurement. Other dimensions were not provided in the retailer size chart."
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
            confidence_reason=conf_reason,
            confidence_breakdown=conf_breakdown,
            fit_status=fit_status,
            preferred_fit_applied=pref_fit,
            compared_dimensions_count=compared_dimensions_count,
            compared_dimensions=compared_dimensions,
            ignored_dimensions=ignored_dimensions,
            dimension_results=best_dim_results,
            reason=reason_msg,
            data_quality_warnings=data_warnings,
            is_chart_available=True
        )

    def get_category_group(self, category: Optional[str]) -> str:
        return self._get_category_group(category)

fittwin_calculator = FitTwinCalculatorService()
