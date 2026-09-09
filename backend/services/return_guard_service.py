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

def _get_attr(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)

class ReturnGuardService:
    """
    Deterministic Return Risk Assessment Engine.
    Consumes FitTwin output, Product metadata, Reviews & signals, and User Preferences
    to produce a transparent, deterministic return risk analysis.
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
        Scans product reviews and extracts structured signals.
        Differentiates pure fit signals ("runs small") from explicit return statements ("returned because too small").
        Classifies review coverage: "none" (0), "limited" (1-4), "sufficient" (5+).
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

            # Scan pattern dictionary across all categories
            for cat, key_dict in self.SIGNAL_PATTERNS.items():
                for key, pattern in key_dict.items():
                    if pattern.search(text):
                        mapKey = (cat, key)
                        if mapKey not in extracted_map:
                            extracted_map[mapKey] = []
                        # Preserve short reference snippet (max 80 chars)
                        snippet = text if len(text) <= 80 else text[:77] + "..."
                        if len(extracted_map[mapKey]) < 3:
                            extracted_map[mapKey].append(snippet)

            # Specific counters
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

    def evaluate_return_risk(self, input_data: ReturnGuardInput) -> ReturnGuardOutput:
        ft_out = input_data.fittwin_output
        prod = input_data.product_info
        reviews = input_data.reviews_data or []
        user_pref = input_data.user_preference

        signals, rev_summary = self.analyze_reviews(reviews)

        # 1. Determine Data Coverage safely
        ft_chart_avail = _get_attr(ft_out, "is_chart_available", False)
        ft_status = _get_attr(ft_out, "fit_status", "")
        comp_count = _get_attr(ft_out, "compared_dimensions_count", 0)
        rec_size = _get_attr(ft_out, "recommended_size", None)

        has_ft = bool(ft_out and (ft_chart_avail or bool(ft_status) or comp_count > 0 or rec_size is not None))
        has_prod = bool(prod and _get_attr(prod, "product_name", None))
        has_rev = len(reviews) > 0

        coverage = ReturnGuardDataCoverage(
            has_fittwin_data=has_ft,
            has_product_metadata=has_prod,
            has_review_data=has_rev,
            review_coverage=rev_summary.review_coverage,
            parsed_review_count=rev_summary.total_reviews_parsed,
            compared_dimensions_count=comp_count
        )

        reasons: List[str] = []
        positive_signals: List[str] = []
        risk_signals: List[str] = []

        # =============================================================
        # SIGNAL 1: FITTWIN EVIDENCE (Weight = 0.40)
        # =============================================================
        r_fit = 0.50  # Neutral fallback if no FitTwin data
        if has_ft and ft_out:
            rec_size_display = rec_size or "M"
            if ft_status == "OPTIMAL_FIT":
                if comp_count >= 2:
                    r_fit = 0.05
                    reasons.append(f"FitTwin confirmed Optimal match for Size {rec_size_display} across {comp_count} comparable measurements")
                    positive_signals.append(f"Body measurements match target ranges for Size {rec_size_display}")
                else:
                    r_fit = 0.20
                    reasons.append(f"FitTwin match is Optimal for Size {rec_size_display} based on 1 available measurement")
                    positive_signals.append(f"Bust/Chest measurement is safely within target range for Size {rec_size_display}")
            elif ft_status == "ACCEPTABLE_FIT":
                r_fit = 0.25
                reasons.append(f"FitTwin match is Acceptable for Size {rec_size_display}")
                positive_signals.append(f"Measurements fall within acceptable target bounds for Size {rec_size_display}")
            elif ft_status == "NO_SUITABLE_SIZE":
                r_fit = 0.90
                reasons.append("FitTwin indicates available sizes are either too small or out of user measurement range")
                risk_signals.append("Available product sizes do not accommodate user measurement profile safely")
            elif ft_status == "INSUFFICIENT_DATA":
                r_fit = 0.80
                reasons.append("Insufficient sizing evidence: product size chart lacks overlapping comparable measurements")
                risk_signals.append("No overlapping body measurements found between user profile and product chart")
            else:  # SIZE_CHART_UNAVAILABLE
                r_fit = 0.60
                reasons.append("Retailer size chart unavailable for dimensional verification")
                risk_signals.append("Missing size chart increases fit uncertainty")

        # =============================================================
        # SIGNAL 2: REVIEW SIGNALS EVIDENCE (Weight = 0.30)
        # =============================================================
        r_review = 0.20  # Neutral baseline when no reviews exist
        if rev_summary.review_coverage != "none" and rev_summary.total_reviews_parsed > 0:
            r_review_raw = 0.10
            # Explicit returns (Strongest return signal)
            if rev_summary.explicit_return_count > 0:
                ret_pct = round(rev_summary.explicit_return_ratio * 100)
                r_review_raw += rev_summary.explicit_return_ratio * 0.50
                risk_signals.append(f"{rev_summary.explicit_return_count} explicit return statement(s) found in customer reviews ({ret_pct}%)")
            else:
                positive_signals.append(f"0 explicit return statements found across {rev_summary.total_reviews_parsed} customer reviews")

            # Fit feedback comments ("runs small" vs "runs large")
            if rev_summary.runs_small_count > 0:
                small_pct = round((rev_summary.runs_small_count / rev_summary.total_reviews_parsed) * 100)
                r_review_raw += 0.15
                risk_signals.append(f"Customer reviews report product 'runs small' ({small_pct}%)")
            elif rev_summary.runs_large_count > 0:
                large_pct = round((rev_summary.runs_large_count / rev_summary.total_reviews_parsed) * 100)
                r_review_raw += 0.10
                risk_signals.append(f"Customer feedback notes product 'runs large' ({large_pct}%)")

            # Shrinkage comments
            if rev_summary.shrinkage_mention_count > 0:
                shrink_pct = round((rev_summary.shrinkage_mention_count / rev_summary.total_reviews_parsed) * 100)
                r_review_raw += 0.12
                risk_signals.append(f"{rev_summary.shrinkage_mention_count} review(s) report fabric shrinkage after washing ({shrink_pct}%)")

            # True to size positive signal
            if rev_summary.true_to_size_count > 0:
                tts_pct = round((rev_summary.true_to_size_count / rev_summary.total_reviews_parsed) * 100)
                r_review_raw -= 0.15
                positive_signals.append(f"{rev_summary.true_to_size_count} customer review(s) confirm product fits 'true to size' ({tts_pct}%)")

            r_review = min(1.0, max(0.0, r_review_raw))
        else:
            reasons.append("No customer review data available (review coverage: none)")

        # =============================================================
        # SIGNAL 3: PREFERENCE MISMATCH EVIDENCE (Weight = 0.15)
        # =============================================================
        r_pref = 0.10
        user_pfit = _get_attr(user_pref, "preferred_fit", "Regular") if user_pref else "Regular"
        applied_fit = _get_attr(ft_out, "preferred_fit_applied", "Regular") if ft_out else "Regular"

        if user_pfit == applied_fit:
            r_pref = 0.00
            positive_signals.append(f"Your preferred fit ({user_pfit}) aligns with recommended fit profile ({applied_fit})")
        elif user_pfit == "Slim" and applied_fit == "Regular":
            r_pref = 0.30
            reasons.append("Preference mismatch: You prefer Slim fit, but recommended item fits Regular")
            risk_signals.append("Item fit profile (Regular) may feel slightly looser than your Slim preference")
        elif user_pfit == "Relaxed" and applied_fit == "Slim":
            r_pref = 0.70
            reasons.append("Preference mismatch: You prefer Relaxed fit, but recommended item fits Slim")
            risk_signals.append("Item fit profile (Slim) conflicts with your Relaxed fit preference")
        elif user_pfit == "Regular" and applied_fit == "Relaxed":
            r_pref = 0.25
            risk_signals.append("Item fit profile (Relaxed) is looser than your Regular fit preference")

        # =============================================================
        # SIGNAL 4: PRODUCT & DATA COMPLETENESS RISK (Weight = 0.15)
        # =============================================================
        r_product = 0.10
        if prod:
            prod_mat = _get_attr(prod, "material", None)
            if prod_mat:
                mat_lower = str(prod_mat).lower()
                if any(m in mat_lower for m in ["100% cotton", "cotton", "linen", "wool"]) and rev_summary.shrinkage_mention_count > 0:
                    r_product += 0.25
                    risk_signals.append(f"Fabric material '{prod_mat}' is known to shrink after washing")

            prod_sizes = _get_attr(prod, "available_sizes", [])
            if prod_sizes and len(prod_sizes) <= 1:
                r_product += 0.20
                risk_signals.append("Limited size availability in stock")

        if not has_ft or (ft_out and not _get_attr(ft_out, "is_chart_available", False)):
            r_product += 0.30
            risk_signals.append("Incomplete size chart metadata from retailer")

        r_product = min(1.0, max(0.0, r_product))

        # =============================================================
        # COMBINED WEIGHTED RISK SCORE & THRESHOLD CLASSIFICATION
        # =============================================================
        w_fit = 0.40
        w_review = 0.30
        w_pref = 0.15
        w_product = 0.15

        weighted_risk = (w_fit * r_fit) + (w_review * r_review) + (w_pref * r_pref) + (w_product * r_product)
        risk_score = round(min(1.0, max(0.0, weighted_risk)), 2)

        if risk_score < 0.28:
            risk_level = "LOW"
            rec_size_val = _get_attr(ft_out, "recommended_size", None) if ft_out else None
            rec_size_str = f"Size {rec_size_val}" if rec_size_val else "selection"
            recommended_action = f"Low return risk. {rec_size_str} provides a close dimensional match with consistent sizing feedback."
        elif risk_score < 0.60:
            risk_level = "MEDIUM"
            if ft_out and _get_attr(ft_out, "fit_status", "") == "INSUFFICIENT_DATA":
                recommended_action = "Medium return risk. Sizing evidence is insufficient as the retailer size chart does not contain comparable body measurements."
            elif risk_signals:
                lead_risk = risk_signals[0].lower()
                recommended_action = f"Medium return risk. Risk is elevated because {lead_risk}."
            else:
                recommended_action = "Medium return risk. Consider fit preferences and size chart ranges carefully before purchasing."
        else:
            risk_level = "HIGH"
            if ft_out and _get_attr(ft_out, "fit_status", "") == "INSUFFICIENT_DATA":
                recommended_action = "High return risk. Sizing evidence is insufficient as the retailer size chart does not contain comparable body measurements."
            elif risk_signals:
                recommended_action = f"High return risk. Risk is elevated because {risk_signals[0].lower()}."
            else:
                recommended_action = "High return risk detected — review size chart ranges or select a larger size."

        # Overall Confidence Assessment
        ft_conf_score = _get_attr(ft_out, "confidence_score", None)
        if ft_conf_score is None:
            ft_conf_score = _get_attr(ft_out, "confidence", 0.50)
        base_conf = ft_conf_score if (has_ft and ft_out) else 0.50

        if rev_summary.review_coverage == "sufficient":
            base_conf += 0.10
        elif rev_summary.review_coverage == "none":
            base_conf -= 0.05

        confidence = round(min(1.0, max(0.20, base_conf)), 2)

        return ReturnGuardOutput(
            success=True,
            risk_level=risk_level,
            risk_score=risk_score,
            confidence=confidence,
            recommended_action=recommended_action,
            reasons=reasons,
            positive_signals=positive_signals,
            risk_signals=risk_signals,
            extracted_signals=rev_summary.extracted_signals,
            data_coverage=coverage
        )

return_guard_service = ReturnGuardService()
