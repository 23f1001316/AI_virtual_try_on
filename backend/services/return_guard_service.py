import logging
import re
from typing import Dict, Any, List, Optional, Tuple

from models.return_guard_models import (
    ReturnGuardInput,
    ReturnGuardOutput,
    ReturnGuardDataCoverage,
    ReviewSignal,
    ExtractedReviewSignal,
    ReviewAnalysisSummary
)

logger = logging.getLogger(__name__)

def _get_attr(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


class ReturnGuardService:
    """
    Independent & Explainable Return Risk Assessment Engine for ReturnGuard.
    Evaluates fit-related return risk given actual user-selected size and FitTwin evaluation output.
    Uses a transparent risk-point system, score gap analysis, and category-specific conflict scoping.
    """

    SIGNAL_PATTERNS = {
        "fit": {
            "too_small": re.compile(r'\b(too small|runs small|small size)\b', re.IGNORECASE),
            "too_large": re.compile(r'\b(too large|too big|runs large|huge|baggy)\b', re.IGNORECASE),
            "true_to_size": re.compile(r'\b(true to size|tts|fits true to size)\b', re.IGNORECASE),
            "tight": re.compile(r'\b(tight|snug|narrow|constricting)\b', re.IGNORECASE),
            "loose": re.compile(r'\b(loose|oversized|roomy)\b', re.IGNORECASE),
            "good_fit": re.compile(r'\b(good fit|great fit|fits perfectly|fits well|perfect fit)\b', re.IGNORECASE),
            "sizing_inconsistent": re.compile(r'\b(inconsistent sizing|sizing varies|inconsistent|unpredictable sizing)\b', re.IGNORECASE)
        },
        "comfort": {
            "comfortable": re.compile(r'\b(comfortable|comfy|cozy|soft|pleasant to wear)\b', re.IGNORECASE),
            "uncomfortable": re.compile(r'\b(uncomfortable|scratchy|itchy|stiff|rough)\b', re.IGNORECASE)
        },
        "quality": {
            "good_quality": re.compile(r'\b(good quality|great quality|quality was great|well made|high quality|excellent quality)\b', re.IGNORECASE),
            "poor_quality": re.compile(r'\b(poor quality|terrible quality|quality was terrible|quality was poor|cheap|bad quality|poor construction|fell apart)\b', re.IGNORECASE)
        },
        "material": {
            "stretchy": re.compile(r'\b(stretchy|good stretch|elastic|stretches)\b', re.IGNORECASE),
            "non_stretch": re.compile(r'\b(non stretch|no stretch|stiff fabric|zero stretch)\b', re.IGNORECASE),
            "shrinks": re.compile(r'\b(shrinks|shrank|shrunk|shrinkage)\b', re.IGNORECASE),
            "fabric_issue": re.compile(r'\b(thin fabric|see through|pilling|cheap fabric|flimsy)\b', re.IGNORECASE)
        },
        "return": {
            "explicit_return_mentioned": re.compile(r'\b(returned|returning|sent back|send back|refund|exchanged|had to return)\b', re.IGNORECASE)
        }
    }

    def analyze_reviews(self, reviews_list: List[Dict[str, Any]]) -> Tuple[List[ReviewSignal], ReviewAnalysisSummary]:
        """
        Scans product reviews and extracts structured fit, material, and return signals.
        """
        if not reviews_list or not isinstance(reviews_list, list):
            return [], ReviewAnalysisSummary(review_coverage="none", total_reviews_parsed=0)

        total_cnt = len(reviews_list)
        if total_cnt == 0:
            coverage_label = "none"
        elif total_cnt <= 4:
            coverage_label = "limited"
        else:
            coverage_label = "sufficient"

        signals: List[ReviewSignal] = []
        extracted_map: Dict[Tuple[str, str], List[str]] = {}

        explicit_returns = 0
        runs_small = 0
        runs_large = 0
        true_to_size = 0
        shrinkage_mentions = 0
        ratings = []

        for rev in reviews_list:
            text = str(rev.get("text", "") or rev.get("comment", "") or "").strip()
            rating = rev.get("rating")
            if isinstance(rating, (int, float)):
                ratings.append(float(rating))

            for cat, key_dict in self.SIGNAL_PATTERNS.items():
                for key, pattern in key_dict.items():
                    if pattern.search(text):
                        mapKey = (cat, key)
                        if mapKey not in extracted_map:
                            extracted_map[mapKey] = []
                        snippet = text if len(text) <= 80 else text[:77] + "..."
                        if len(extracted_map[mapKey]) < 3:
                            extracted_map[mapKey].append(snippet)

            is_ret = bool(self.SIGNAL_PATTERNS["return"]["explicit_return_mentioned"].search(text))
            if is_ret:
                explicit_returns += 1

            fit_feed = None
            if self.SIGNAL_PATTERNS["fit"]["true_to_size"].search(text) or self.SIGNAL_PATTERNS["fit"]["good_fit"].search(text):
                fit_feed = "true_to_size"
                true_to_size += 1
            elif self.SIGNAL_PATTERNS["fit"]["too_small"].search(text) or self.SIGNAL_PATTERNS["fit"]["tight"].search(text):
                fit_feed = "too_small"
                runs_small += 1
            elif self.SIGNAL_PATTERNS["fit"]["too_large"].search(text) or self.SIGNAL_PATTERNS["fit"]["loose"].search(text):
                fit_feed = "too_large"
                runs_large += 1

            shrink_flag = bool(self.SIGNAL_PATTERNS["material"]["shrinks"].search(text))
            if shrink_flag:
                shrinkage_mentions += 1

            signals.append(ReviewSignal(
                raw_text=text,
                rating=float(rating) if isinstance(rating, (int, float)) else None,
                user_size_purchased=rev.get("size_purchased"),
                is_explicit_return=is_ret,
                fit_feedback=fit_feed,
                shrinkage_mentioned=shrink_flag
            ))

        extracted_signals_list: List[ExtractedReviewSignal] = []
        for (cat, key), quotes in extracted_map.items():
            count = sum(1 for r in reviews_list if self.SIGNAL_PATTERNS[cat][key].search(str(r.get("text","") or r.get("comment",""))))
            extracted_signals_list.append(ExtractedReviewSignal(
                signal_category=cat,
                signal_key=key,
                evidence_count=count,
                source_type="reviews",
                sample_quotes=quotes
            ))

        summary = ReviewAnalysisSummary(
            review_coverage=coverage_label,
            total_reviews_parsed=total_cnt,
            extracted_signals=extracted_signals_list,
            explicit_return_count=explicit_returns,
            explicit_return_ratio=round(explicit_returns / total_cnt, 2) if total_cnt > 0 else 0.0,
            runs_small_count=runs_small,
            runs_large_count=runs_large,
            true_to_size_count=true_to_size,
            shrinkage_mention_count=shrinkage_mentions,
            average_rating=round(sum(ratings) / len(ratings), 1) if ratings else None
        )

        return signals, summary

    def _normalize_category(self, cat_str: Optional[str]) -> str:
        if not cat_str or not isinstance(cat_str, str):
            return "top"
        c = cat_str.lower().strip()
        if any(k in c for k in ["dress", "gown", "frock", "maxi", "midi", "mini"]):
            return "dress"
        if any(k in c for k in ["pant", "jeans", "trouser", "skirt", "short", "bottom", "lower"]):
            return "bottom"
        return "top"

    def evaluate_return_risk(self, input_data: ReturnGuardInput) -> ReturnGuardOutput:
        """
        Evaluates fit-related return risk deterministically given FitTwin results & actual selected size.
        """
        ft_out = input_data.fittwin_output
        prod = input_data.product_info
        reviews = input_data.reviews_data or []
        user_pref = input_data.user_preference

        # Scan review signals
        signals, rev_summary = self.analyze_reviews(reviews)

        # 1. Check FitTwin Data Availability
        has_ft = ft_out is not None
        is_chart_avail = _get_attr(ft_out, "is_chart_available", False) if has_ft else False
        rec_size = _get_attr(ft_out, "recommended_size", None) if has_ft else None
        fit_status = _get_attr(ft_out, "fit_status", "") if has_ft else ""

        # Check if required FitTwin inputs are missing
        if not has_ft or not rec_size or fit_status in ["INSUFFICIENT_DATA", "SIZE_CHART_UNAVAILABLE"]:
            reason_msg = "Return risk unavailable: Size chart or FitTwin recommendation is missing or incomplete."
            return ReturnGuardOutput(
                success=True,
                risk_level="MEDIUM",
                risk_score=0.50,
                risk_points=0,
                selected_size=input_data.selected_size,
                recommended_size=rec_size,
                fit_score=None,
                confidence=0.30,
                recommended_action=reason_msg,
                recommendation=reason_msg,
                reasons=["FitTwin size recommendation is unavailable for comparison"],
                positive_signals=[],
                risk_signals=["Missing size chart or measurement data"],
                extracted_signals=rev_summary.extracted_signals,
                data_coverage=ReturnGuardDataCoverage(
                    has_fittwin_data=has_ft,
                    has_product_metadata=bool(prod),
                    has_review_data=len(reviews) > 0,
                    review_coverage=rev_summary.review_coverage,
                    parsed_review_count=rev_summary.total_reviews_parsed,
                    compared_dimensions_count=_get_attr(ft_out, "compared_dimensions_count", 0) if has_ft else 0
                )
            )

        # 2. Extract Customer Selected Size & Scores
        selected_size = input_data.selected_size or rec_size
        size_scores = _get_attr(ft_out, "size_scores", {}) or {}

        # Candidate size score lookup
        rec_score = size_scores.get(rec_size, 0.90)
        sel_score = size_scores.get(selected_size)
        if sel_score is None:
            sel_score = rec_score if selected_size == rec_size else 0.50

        rec_score = round(float(rec_score), 2)
        sel_score = round(float(sel_score), 2)

        score_gap = max(0.0, round(rec_score - sel_score, 2))

        # FitTwin Confidence & Category
        ft_confidence = _get_attr(ft_out, "confidence_score", None)
        if ft_confidence is None:
            ft_confidence = _get_attr(ft_out, "confidence", 0.85)
        ft_confidence = round(float(ft_confidence), 2)

        raw_cat = _get_attr(ft_out, "category", None) or (_get_attr(prod, "category", None) if prod else None)
        category = self._normalize_category(raw_cat)

        # 3. Category-Specific Measurement Conflict Analysis for Selected Size
        # Define relevant body dimensions per category
        if category == "dress":
            allowed_attrs = {"bust", "chest", "waist", "hips", "hip", "across_shoulder", "shoulder", "front_length", "dress_length"}
        elif category == "bottom":
            allowed_attrs = {"waist", "hips", "hip", "inseam", "thigh"}
        else:  # top
            allowed_attrs = {"bust", "chest", "across_shoulder", "shoulder", "waist", "front_length", "top_length", "sleeve_length"}

        # Extract dimension results from FitTwin
        dim_results = _get_attr(ft_out, "dimension_results", {}) or {}

        conflict_count = 0
        conflict_details = []

        # Evaluate dimension conflicts strictly for allowed attributes of the garment category
        for attr_name, dim_info in dim_results.items():
            if attr_name.lower() in allowed_attrs:
                classification = _get_attr(dim_info, "classification", "")
                if classification == "Too Small":
                    conflict_count += 1
                    conflict_details.append(f"{attr_name.replace('_', ' ').capitalize()} measurement is too small for selected Size {selected_size}")

        if selected_size != rec_size and sel_score < 0.60:
            conflict_count += 1
            conflict_details.append(f"Selected Size {selected_size} has low measurement compatibility ({sel_score:.0%})")

        # 4. Transparent Risk Point System
        risk_points = 0
        reasons: List[str] = []
        positive_signals: List[str] = []
        risk_signals: List[str] = []

        # RULE A: Selected Size vs. Recommended Size & Score Gap (Un-correlated)
        if selected_size != rec_size:
            if score_gap >= 0.20:
                risk_points += 3  # 2 for large score gap + 1 for size mismatch
                risk_signals.append(f"Selected Size {selected_size} differs from recommended Size {rec_size} with a large fit score gap ({score_gap:.2f})")
            elif score_gap >= 0.10:
                risk_points += 2  # 1 for moderate score gap + 1 for size mismatch
                risk_signals.append(f"Selected Size {selected_size} differs from recommended Size {rec_size} (score gap: {score_gap:.2f})")
            else:
                # Small score gap (e.g. gap = 0.02)
                risk_points += 1  # 1 point small concern
                risk_signals.append(f"Selected Size {selected_size} differs from recommended Size {rec_size}, but fit scores are close ({sel_score:.0%} vs {rec_score:.0%})")
        else:
            positive_signals.append(f"Selected Size {selected_size} matches FitTwin recommendation")

        # RULE B: Category-Specific Measurement Conflicts
        if conflict_count >= 2:
            risk_points += 2
            risk_signals.append(f"Multiple measurement conflicts ({conflict_count}) detected for Size {selected_size}")
        elif conflict_count == 1:
            risk_points += 1
            risk_signals.append(f"1 measurement conflict detected for Size {selected_size}")
        else:
            positive_signals.append("No major measurement conflicts detected")

        # RULE C: FitTwin Confidence
        if ft_confidence < 0.60:
            risk_points += 1
            risk_signals.append(f"FitTwin confidence is low ({ft_confidence:.0%}) due to limited size chart overlap")
        else:
            positive_signals.append(f"High FitTwin sizing confidence ({ft_confidence:.0%})")

        # RULE D: Customer Reviews Evidence (Supplemental)
        if rev_summary.review_coverage != "none" and rev_summary.total_reviews_parsed > 0:
            if rev_summary.explicit_return_ratio >= 0.20:
                risk_points += 1
                risk_signals.append(f"Customer reviews report explicit return rate ({rev_summary.explicit_return_ratio:.0%})")

        # 5. Risk Level Classification & Score Normalization
        if risk_points <= 1:
            risk_level = "LOW"
            risk_score = round(min(0.25, 0.10 + (risk_points * 0.08)), 2)
        elif risk_points <= 3:
            risk_level = "MEDIUM"
            risk_score = round(min(0.55, 0.35 + ((risk_points - 2) * 0.10)), 2)
        else:
            risk_level = "HIGH"
            risk_score = round(min(0.95, 0.65 + ((risk_points - 4) * 0.10)), 2)

        # 6. Tailored Reasons & Non-Alarmist Recommendation Phrasing
        if risk_level in ["HIGH", "MEDIUM"]:
            if selected_size != rec_size:
                reasons.append(f"Selected Size {selected_size} differs from recommended Size {rec_size}.")
                reasons.append(f"Recommended Size {rec_size} provides a substantially better fit score ({rec_score:.0%}) than selected Size {selected_size} ({sel_score:.0%}).")
            if conflict_details:
                for cd in conflict_details:
                    reasons.append(cd)
            elif conflict_count > 0:
                reasons.append(f"Garment measurement bounds for Size {selected_size} conflict with your body dimensions.")
            if ft_confidence < 0.60:
                reasons.append(f"Sizing confidence is limited ({ft_confidence:.0%}) due to restricted size chart overlap.")
        else:
            # LOW RISK REASONS
            if selected_size == rec_size:
                reasons.append(f"Selected Size {selected_size} matches the recommended size.")
                reasons.append(f"Strong measurement fit score ({sel_score:.0%}) across comparable body dimensions.")
            else:
                reasons.append(f"Selected Size {selected_size} is very close in fit compatibility to Size {rec_size} (gap: {score_gap:.2f}).")
            reasons.append("No major measurement conflicts detected for your body profile.")

        if selected_size == rec_size:
            recommendation = f"Size {selected_size} is the strongest fit match for your measurements."
            recommended_action = f"Low return risk. Size {selected_size} matches FitTwin recommendation with high confidence."
        else:
            recommendation = f"Consider size {rec_size} for a better fit match (FitTwin score {rec_score:.0%} vs {sel_score:.0%})."
            if risk_level == "LOW":
                recommended_action = f"Low return risk. Size {selected_size} differs slightly from recommended Size {rec_size}, but has a close fit score."
            elif risk_level == "MEDIUM":
                recommended_action = f"Medium return risk. Size {selected_size} has a lower FitTwin score ({sel_score:.0%}) than recommended Size {rec_size} ({rec_score:.0%})."
            else:
                recommended_action = f"High return risk. Size {rec_size} has a substantially better measurement fit than selected Size {selected_size}."


        # 7. Debug Logging
        debug_msg = (
            f"[ReturnGuard Evaluation]\n"
            f"  - Selected Size: {selected_size} (Score: {sel_score})\n"
            f"  - Recommended Size: {rec_size} (Score: {rec_score})\n"
            f"  - Score Gap: {score_gap}\n"
            f"  - FitTwin Confidence: {ft_confidence}\n"
            f"  - Category: {category} (Allowed attrs: {allowed_attrs})\n"
            f"  - Conflict Count: {conflict_count}\n"
            f"  - Risk Points: {risk_points}\n"
            f"  - Final Risk Level: {risk_level} (Score: {risk_score})"
        )
        logger.info(debug_msg)
        print(debug_msg)

        coverage = ReturnGuardDataCoverage(
            has_fittwin_data=has_ft,
            has_product_metadata=bool(prod),
            has_review_data=len(reviews) > 0,
            review_coverage=rev_summary.review_coverage,
            parsed_review_count=rev_summary.total_reviews_parsed,
            compared_dimensions_count=_get_attr(ft_out, "compared_dimensions_count", 0)
        )

        return ReturnGuardOutput(
            success=True,
            risk_level=risk_level,
            risk_score=risk_score,
            risk_points=risk_points,
            selected_size=selected_size,
            recommended_size=rec_size,
            fit_score=sel_score,
            confidence=ft_confidence,
            recommended_action=recommended_action,
            recommendation=recommendation,
            reasons=reasons,
            positive_signals=positive_signals,
            risk_signals=risk_signals,
            extracted_signals=rev_summary.extracted_signals,
            data_coverage=coverage
        )

return_guard_service = ReturnGuardService()
