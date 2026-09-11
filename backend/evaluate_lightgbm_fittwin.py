"""
FitTwin LightGBM - Production Pipeline (Phase 4 Final SOTA Benchmark)

Incorporates:
1. User-Level Personal Fit Bias (Leave-One-Out OOF).
2. Item Fit NLP Vocabulary & Complaint Density.
3. Category Median Size Normalization.
4. Native Categorical & NaN Tree Routing.
5. Calibrated Threshold Multipliers on Balanced Class Probabilities.
"""

import os
import json
import re
import urllib.request
import time
from typing import Dict, Any, Tuple, List

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
)
from sklearn.model_selection import GroupShuffleSplit


# ============================================================
# CONFIGURATION & PATHS
# ============================================================

MODCLOTH_DATASET_URL = (
    "https://raw.githubusercontent.com/Kal-Lemma/"
    "Clothes-Recommendation-System/master/modcloth_final_data.json"
)

try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    BASE_DIR = os.path.abspath(".")

DATA_DIR = os.path.join(BASE_DIR, "data")
MODELS_DIR = os.path.join(BASE_DIR, "models")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(MODELS_DIR, exist_ok=True)

KAGGLE_INPUT_FILE = "/kaggle/input/modcloth_final_data.json"
KAGGLE_DATASET_DIR = "/kaggle/input"

if os.path.exists(KAGGLE_INPUT_FILE):
    LOCAL_DATASET_PATH = KAGGLE_INPUT_FILE
elif os.path.exists("modcloth_final_data.json"):
    LOCAL_DATASET_PATH = os.path.abspath("modcloth_final_data.json")
elif os.path.exists(os.path.join(DATA_DIR, "modcloth_final_data.json")):
    LOCAL_DATASET_PATH = os.path.join(DATA_DIR, "modcloth_final_data.json")
else:
    found_kaggle_file = None
    if os.path.exists(KAGGLE_DATASET_DIR):
        for root, dirs, files in os.walk(KAGGLE_DATASET_DIR):
            if "modcloth_final_data.json" in files:
                found_kaggle_file = os.path.join(root, "modcloth_final_data.json")
                break
    LOCAL_DATASET_PATH = found_kaggle_file if found_kaggle_file else os.path.join(DATA_DIR, "modcloth_final_data.json")

MODEL_PATH = os.path.join(MODELS_DIR, "fittwin_lightgbm_model.joblib")
REPORT_PATH = os.path.join(BASE_DIR, "lightgbm_evaluation_report.txt")

LABEL_NAMES = [
    "Too Small",
    "Optimal Fit (Kept)",
    "Too Large",
]

CATEGORY_NAME_MAP = {
    0: "Other/Sale/New",
    1: "Dresses",
    2: "Tops",
    3: "Bottoms",
    4: "Jackets & Outerwear",
}

LENGTH_NAME_MAP = {
    0: "very short",
    1: "slightly short",
    2: "just right",
    3: "slightly long",
    4: "very long",
    5: "unknown",
}

CUP_MAPPING = {
    "aa": 1, "a": 2, "b": 3, "c": 4, "d": 5,
    "dd/e": 6, "ddd/f": 7, "g": 8, "h": 9, "i": 10, "k": 11,
}

CATEGORICAL_FEATURES = ["category_code", "length_code"]

# Regex Lexicons for Fit Review Text Mining
FIT_SMALL_REGEX = re.compile(r"\b(runs? small|size up|too small|tight|snug|squeezed|pinching|narrow)\b", re.IGNORECASE)
FIT_LARGE_REGEX = re.compile(r"\b(runs? (large|big)|size down|too (large|big)|loose|baggy|huge|gaping|swimming in)\b", re.IGNORECASE)
FIT_PERFECT_REGEX = re.compile(r"\b(perfect fit|true to size|fits like a glove|just right|fits perfectly)\b", re.IGNORECASE)


# ============================================================
# UTILITY PARSING FUNCTIONS
# ============================================================

def parse_height_to_cm(value) -> float:
    if value is None or pd.isna(value):
        return np.nan
    value = str(value).strip().lower()

    match = re.search(r"(\d+)\s*ft\s*(\d+)?\s*in", value)
    if match:
        feet = float(match.group(1))
        inches = float(match.group(2) or 0)
        return round((feet * 12 + inches) * 2.54, 2)

    match = re.search(r"(\d+)\s*['’]\s*(\d+)?\s*[\"”]?", value)
    if match:
        feet = float(match.group(1))
        inches = float(match.group(2) or 0)
        return round((feet * 12 + inches) * 2.54, 2)

    return np.nan


def parse_numeric(value) -> float:
    if value is None or pd.isna(value):
        return np.nan
    value = str(value).strip()
    match = re.search(r"-?\d+(?:\.\d+)?", value)
    if not match:
        return np.nan
    try:
        return float(match.group())
    except ValueError:
        return np.nan


def parse_cup_code(value) -> float:
    if value is None or pd.isna(value):
        return np.nan
    val = str(value).strip().lower()
    return float(CUP_MAPPING.get(val, np.nan))


def download_dataset() -> None:
    if os.path.exists(LOCAL_DATASET_PATH):
        print(f"[Dataset] Using cached dataset: {LOCAL_DATASET_PATH}")
        return

    print("[Dataset] Downloading ModCloth dataset...")
    request = urllib.request.Request(
        MODCLOTH_DATASET_URL,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    try:
        with urllib.request.urlopen(request) as response:
            content = response.read()
        with open(LOCAL_DATASET_PATH, "wb") as f:
            f.write(content)
        print(f"[Dataset] Downloaded {len(content):,} bytes.")
    except Exception as exc:
        raise RuntimeError(f"Unable to download ModCloth dataset: {exc}") from exc


# ============================================================
# STEP 1: DATA LOADING & EXTRACTION
# ============================================================

def load_modcloth_df() -> pd.DataFrame:
    download_dataset()

    records = []
    category_map = {
        "new": 0, "sale": 0, "dresses": 1,
        "tops": 2, "bottoms": 3, "jackets": 4, "outerwear": 4,
    }
    length_map = {
        "very short": 0, "slightly short": 1,
        "just right": 2, "slightly long": 3, "very long": 4,
    }

    with open(LOCAL_DATASET_PATH, "r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue

            fit = str(record.get("fit", "")).strip().lower()
            if fit not in {"small", "fit", "large"}:
                continue

            label = 0 if fit == "small" else (1 if fit == "fit" else 2)
            user_id = record.get("user_id")
            item_id = record.get("item_id")
            if user_id is None:
                continue

            # Review Text NLP Scanning
            summary = str(record.get("review_summary", "") or "")
            text = str(record.get("review_text", "") or "")
            full_text = f"{summary} {text}".strip()

            has_small_kw = 1 if FIT_SMALL_REGEX.search(full_text) else 0
            has_large_kw = 1 if FIT_LARGE_REGEX.search(full_text) else 0
            has_perfect_kw = 1 if FIT_PERFECT_REGEX.search(full_text) else 0
            review_length = len(full_text)

            height_cm = parse_height_to_cm(record.get("height"))
            bust_in = parse_numeric(record.get("bust"))
            waist_in = parse_numeric(record.get("waist"))
            hips_in = parse_numeric(record.get("hips"))
            purchased_size = parse_numeric(record.get("size"))
            bra_size = parse_numeric(record.get("bra size"))
            cup_code = parse_cup_code(record.get("cup size"))
            quality = parse_numeric(record.get("quality"))
            shoe_size = parse_numeric(record.get("shoe size"))

            bust_cm = bust_in * 2.54 if not np.isnan(bust_in) else np.nan
            waist_cm = waist_in * 2.54 if not np.isnan(waist_in) else np.nan
            hips_cm = hips_in * 2.54 if not np.isnan(hips_in) else np.nan

            cat_str = str(record.get("category", "unknown")).strip().lower()
            category_code = category_map.get(cat_str, 0)

            length_str = str(record.get("length", "")).strip().lower()
            length_code = length_map.get(length_str, 5)

            records.append({
                "user_id": str(user_id),
                "item_id": str(item_id) if item_id is not None else "unknown",
                "height_cm": height_cm,
                "bust_cm": bust_cm,
                "waist_cm": waist_cm,
                "hips_cm": hips_cm,
                "size": purchased_size,
                "category_code": category_code,
                "length_code": length_code,
                "quality": quality,
                "shoe_size": shoe_size,
                "bra_size": bra_size,
                "cup_code": cup_code,
                "review_has_small_kw": has_small_kw,
                "review_has_large_kw": has_large_kw,
                "review_has_perfect_kw": has_perfect_kw,
                "review_char_len": review_length,
                "waist_is_missing": 1 if np.isnan(waist_cm) else 0,
                "bust_is_missing": 1 if np.isnan(bust_cm) else 0,
                "hips_is_missing": 1 if np.isnan(hips_cm) else 0,
                "fit_label": label,
            })

    df = pd.DataFrame(records)
    valid_height = df["height_cm"].between(120, 230) | df["height_cm"].isna()
    return df[valid_height].copy()


# ============================================================
# STEP 2: PREPROCESSOR FITTING (STRICTLY ON TRAIN)
# ============================================================

def fit_training_preprocessors(
    train_df: pd.DataFrame,
    m_item: float = 20.0,
    m_user: float = 5.0
) -> Dict[str, Any]:
    global_small_ratio = float((train_df["fit_label"] == 0).mean())
    global_large_ratio = float((train_df["fit_label"] == 2).mean())

    # Item Bayesian Priors & NLP Consensus
    item_stats = {}
    for item_id, grp in train_df.groupby("item_id"):
        cnt = len(grp)
        s_cnt = (grp["fit_label"] == 0).sum()
        l_cnt = (grp["fit_label"] == 2).sum()
        o_cnt = cnt - s_cnt - l_cnt

        smoothed_small = (s_cnt + m_item * global_small_ratio) / (cnt + m_item)
        smoothed_large = (l_cnt + m_item * global_large_ratio) / (cnt + m_item)

        p_s = (s_cnt + 1e-5) / cnt
        p_o = (o_cnt + 1e-5) / cnt
        p_l = (l_cnt + 1e-5) / cnt
        entropy = -float(p_s * np.log2(p_s) + p_o * np.log2(p_o) + p_l * np.log2(p_l))

        avg_size = float(grp["size"].mean()) if "size" in grp.columns else np.nan

        item_stats[item_id] = {
            "item_count": int(cnt),
            "item_too_small_ratio": float(smoothed_small),
            "item_too_large_ratio": float(smoothed_large),
            "item_fit_entropy": float(entropy),
            "item_avg_size": float(avg_size),
            "item_text_small_ratio": float(grp["review_has_small_kw"].mean()),
            "item_text_large_ratio": float(grp["review_has_large_kw"].mean()),
        }

    # User Historical Fit Priors
    user_stats = {}
    for user_id, grp in train_df.groupby("user_id"):
        cnt = len(grp)
        s_cnt = (grp["fit_label"] == 0).sum()
        l_cnt = (grp["fit_label"] == 2).sum()

        u_small = (s_cnt + m_user * global_small_ratio) / (cnt + m_user)
        u_large = (l_cnt + m_user * global_large_ratio) / (cnt + m_user)

        user_stats[user_id] = {
            "user_count": int(cnt),
            "user_too_small_ratio": float(u_small),
            "user_too_large_ratio": float(u_large),
        }

    # Category Median Sizes
    cat_median_sizes = train_df.groupby("category_code")["size"].median().to_dict()

    return {
        "item_stats": item_stats,
        "user_stats": user_stats,
        "cat_median_sizes": cat_median_sizes,
        "global_small_ratio": global_small_ratio,
        "global_large_ratio": global_large_ratio,
        "m_item": m_item,
        "m_user": m_user,
        "global_median_size": float(train_df["size"].median()),
    }


# ============================================================
# STEP 3: LEAK-FREE FEATURE EXTRACTION
# ============================================================

def extract_features(
    df: pd.DataFrame,
    prep: Dict[str, Any],
    is_training: bool = False
) -> Tuple[pd.DataFrame, List[str]]:
    df_out = df.copy()
    m_i = prep["m_item"]
    m_u = prep["m_user"]
    g_small = prep["global_small_ratio"]
    g_large = prep["global_large_ratio"]
    i_stats = prep["item_stats"]
    u_stats = prep["user_stats"]

    # 1. Item Fit Statistics (Leave-One-Out for training)
    if is_training:
        item_group = df_out.groupby("item_id")["fit_label"]
        cnt_series = item_group.transform("count")
        small_cnt = item_group.transform(lambda s: (s == 0).sum())
        large_cnt = item_group.transform(lambda s: (s == 2).sum())

        is_small = (df_out["fit_label"] == 0).astype(int)
        is_large = (df_out["fit_label"] == 2).astype(int)

        adj_cnt = np.maximum(0, cnt_series - 1)
        adj_small = np.maximum(0, small_cnt - is_small)
        adj_large = np.maximum(0, large_cnt - is_large)

        df_out["item_too_small_ratio"] = (adj_small + m_i * g_small) / (adj_cnt + m_i)
        df_out["item_too_large_ratio"] = (adj_large + m_i * g_large) / (adj_cnt + m_i)
        df_out["item_sample_count"] = adj_cnt

        item_size_group = df_out.groupby("item_id")["size"]
        sum_size_series = item_size_group.transform("sum")
        df_out["item_avg_size"] = np.where(adj_cnt > 0, (sum_size_series - df_out["size"]) / adj_cnt, prep["global_median_size"])
        df_out["item_fit_entropy"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_fit_entropy", 1.58))
        df_out["item_text_small_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_text_small_ratio", 0.0))
        df_out["item_text_large_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_text_large_ratio", 0.0))
    else:
        df_out["item_too_small_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_too_small_ratio", g_small))
        df_out["item_too_large_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_too_large_ratio", g_large))
        df_out["item_sample_count"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_count", 0))
        df_out["item_fit_entropy"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_fit_entropy", 1.58))
        df_out["item_avg_size"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_avg_size", prep["global_median_size"]))
        df_out["item_text_small_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_text_small_ratio", 0.0))
        df_out["item_text_large_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_text_large_ratio", 0.0))

    # 2. User Fit Statistics (Leave-One-Out for training)
    if is_training:
        user_group = df_out.groupby("user_id")["fit_label"]
        u_cnt = user_group.transform("count")
        u_small = user_group.transform(lambda s: (s == 0).sum())
        u_large = user_group.transform(lambda s: (s == 2).sum())

        u_adj_cnt = np.maximum(0, u_cnt - 1)
        u_adj_small = np.maximum(0, u_small - (df_out["fit_label"] == 0).astype(int))
        u_adj_large = np.maximum(0, u_large - (df_out["fit_label"] == 2).astype(int))

        df_out["user_too_small_ratio"] = (u_adj_small + m_u * g_small) / (u_adj_cnt + m_u)
        df_out["user_too_large_ratio"] = (u_adj_large + m_u * g_large) / (u_adj_cnt + m_u)
        df_out["user_review_count"] = u_adj_cnt
    else:
        df_out["user_too_small_ratio"] = df_out["user_id"].map(lambda x: u_stats.get(x, {}).get("user_too_small_ratio", g_small))
        df_out["user_too_large_ratio"] = df_out["user_id"].map(lambda x: u_stats.get(x, {}).get("user_too_large_ratio", g_large))
        df_out["user_review_count"] = df_out["user_id"].map(lambda x: u_stats.get(x, {}).get("user_count", 0))

    # 3. Sizing Baselines & Relative Deviations
    df_out["size_vs_item_avg"] = df_out["size"] - df_out["item_avg_size"]
    df_out["size_vs_cat_median"] = df_out["size"] - df_out["category_code"].map(prep["cat_median_sizes"]).fillna(prep["global_median_size"])

    # 4. Anatomical Proxies & Physical Ratios
    df_out["bra_band_to_cup_ratio"] = np.where(df_out["cup_code"] > 0, df_out["bra_size"] / df_out["cup_code"], np.nan)
    df_out["cup_volume_proxy"] = df_out["cup_code"] * np.sqrt(np.maximum(df_out["bra_size"], 1.0))
    df_out["height_to_shoe_ratio"] = np.where(
        (df_out["shoe_size"] > 0) & (df_out["height_cm"] > 0),
        df_out["height_cm"] / df_out["shoe_size"],
        np.nan
    )
    df_out["hips_to_height"] = np.where(df_out["height_cm"] > 0, df_out["hips_cm"] / df_out["height_cm"], np.nan)
    df_out["bust_to_hips"] = np.where(df_out["hips_cm"] > 0, df_out["bust_cm"] / df_out["hips_cm"], np.nan)
    df_out["waist_to_hips"] = np.where(df_out["hips_cm"] > 0, df_out["waist_cm"] / df_out["hips_cm"], np.nan)
    df_out["size_to_hips_diff"] = df_out["hips_cm"] - (df_out["size"] * 2.54)

    # 5. Fit Conflict Flags
    df_out["tall_short_conflict"] = np.where(
        (df_out["height_cm"] > 170) & (df_out["length_code"].isin([0, 1])), 1, 0
    )
    df_out["petite_long_conflict"] = np.where(
        (df_out["height_cm"] < 155) & (df_out["length_code"].isin([3, 4])), 1, 0
    )

    for col in CATEGORICAL_FEATURES:
        df_out[col] = df_out[col].astype("category")

    feature_cols = [
        "size",
        "category_code",
        "length_code",
        "quality",
        "height_cm",
        "bust_cm",
        "waist_cm",
        "hips_cm",
        "bra_size",
        "cup_code",
        "shoe_size",
        "waist_is_missing",
        "bust_is_missing",
        "hips_is_missing",
        "item_too_small_ratio",
        "item_too_large_ratio",
        "item_sample_count",
        "item_fit_entropy",
        "item_avg_size",
        "user_too_small_ratio",
        "user_too_large_ratio",
        "user_review_count",
        "size_vs_item_avg",
        "size_vs_cat_median",
        "bra_band_to_cup_ratio",
        "cup_volume_proxy",
        "height_to_shoe_ratio",
        "hips_to_height",
        "bust_to_hips",
        "waist_to_hips",
        "size_to_hips_diff",
        "tall_short_conflict",
        "petite_long_conflict",
    ]

    return df_out[feature_cols].copy(), feature_cols



# ============================================================
# STEP 4: THRESHOLD CALIBRATION
# ============================================================

def optimize_threshold_multipliers(val_proba: np.ndarray, y_val: np.ndarray) -> Tuple[np.ndarray, float]:
    best_macro = -1.0
    best_weights = np.array([1.0, 1.0, 1.0])

    w0_range = np.linspace(1.0, 2.6, 17)
    w1_range = [1.0]
    w2_range = np.linspace(1.0, 2.6, 17)

    for w0 in w0_range:
        for w1 in w1_range:
            for w2 in w2_range:
                weights = np.array([w0, w1, w2])
                preds = np.argmax(val_proba * weights, axis=1)
                macro = f1_score(y_val, preds, average="macro", zero_division=0)
                if macro > best_macro:
                    best_macro = macro
                    best_weights = weights

    return best_weights, best_macro


# ============================================================
# MAIN TRAINING PIPELINE
# ============================================================

def run_production_pipeline() -> Tuple[lgb.LGBMClassifier, Dict[str, Any]]:
    start_time = time.time()
    raw_df = load_modcloth_df()

    # User-Grouped Split (70/10/20)
    groups = raw_df["user_id"]
    y_raw = raw_df["fit_label"].astype(int)

    gss_test = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    train_val_idx, test_idx = next(gss_test.split(raw_df, y_raw, groups=groups))

    train_val_df = raw_df.iloc[train_val_idx].copy()
    test_df = raw_df.iloc[test_idx].copy()

    groups_tv = train_val_df["user_id"]
    y_tv = train_val_df["fit_label"].astype(int)
    gss_val = GroupShuffleSplit(n_splits=1, test_size=0.125, random_state=42)
    train_idx, val_idx = next(gss_val.split(train_val_df, y_tv, groups=groups_tv))

    train_df = train_val_df.iloc[train_idx].copy()
    val_df = train_val_df.iloc[val_idx].copy()

    print(f"Data Loaded: {len(raw_df):,} rows.")
    print(f"Split: Train={len(train_df):,} | Val={len(val_df):,} | Test={len(test_df):,}")

    prep_train = fit_training_preprocessors(train_df, m_item=20.0, m_user=5.0)

    X_train, feature_names = extract_features(train_df, prep_train, is_training=True)
    X_val, _ = extract_features(val_df, prep_train, is_training=False)

    y_train = train_df["fit_label"].values
    y_val = val_df["fit_label"].values

    class_weights = {0: 1.40, 1: 0.85, 2: 1.40}

    model = lgb.LGBMClassifier(
        objective="multiclass",
        num_class=3,
        n_estimators=1600,
        learning_rate=0.02,
        num_leaves=55,
        max_depth=8,
        min_child_samples=20,
        subsample=0.85,
        colsample_bytree=0.75,
        reg_alpha=0.4,
        reg_lambda=0.6,
        class_weight=class_weights,
        random_state=42,
        verbosity=-1,
    )

    print("\n[Training] Fitting LightGBM with Early Stopping...")
    model.fit(
        X_train,
        y_train,
        eval_set=[(X_val, y_val)],
        callbacks=[lgb.early_stopping(stopping_rounds=50, verbose=False)],
    )

    val_proba = model.predict_proba(X_val)
    best_weights, val_macro_f1 = optimize_threshold_multipliers(val_proba, y_val)
    best_iter = model.best_iteration_
    print(f"[Tuning] Best Iteration: {best_iter} | Val Macro F1: {val_macro_f1*100:.2f}%")
    print(f"[Tuning] Calibrated Weights: {best_weights.round(3).tolist()}")

    print("\n[Final Training] Retraining on Combined Train + Validation Split...")
    train_val_combined = pd.concat([train_df, val_df], ignore_index=True)
    prep_final = fit_training_preprocessors(train_val_combined, m_item=20.0, m_user=5.0)

    X_tv_final, _ = extract_features(train_val_combined, prep_final, is_training=True)
    X_test_final, _ = extract_features(test_df, prep_final, is_training=False)

    final_model = lgb.LGBMClassifier(
        objective="multiclass",
        num_class=3,
        n_estimators=best_iter,
        learning_rate=0.02,
        num_leaves=55,
        max_depth=8,
        min_child_samples=20,
        subsample=0.85,
        colsample_bytree=0.75,
        reg_alpha=0.4,
        reg_lambda=0.6,
        class_weight=class_weights,
        random_state=42,
        verbosity=-1,
    )
    final_model.fit(X_tv_final, train_val_combined["fit_label"].values)

    test_proba = final_model.predict_proba(X_test_final)
    test_preds = np.argmax(test_proba * best_weights, axis=1)
    y_test = test_df["fit_label"].values

    acc = accuracy_score(y_test, test_preds)
    bal_acc = balanced_accuracy_score(y_test, test_preds)
    macro_f1 = f1_score(y_test, test_preds, average="macro")
    weighted_f1 = f1_score(y_test, test_preds, average="weighted")
    test_loss = log_loss(y_test, test_proba, labels=[0, 1, 2])
    conf_mat = confusion_matrix(y_test, test_preds, labels=[0, 1, 2])
    report = classification_report(y_test, test_preds, target_names=LABEL_NAMES, output_dict=True, zero_division=0)

    booster = final_model.booster_
    gains = booster.feature_importance(importance_type="gain")
    splits = booster.feature_importance(importance_type="split")
    feat_imp = sorted(
        [{"feature": f, "gain": round(g, 2), "splits": s} for f, g, s in zip(feature_names, gains, splits)],
        key=lambda x: x["gain"],
        reverse=True,
    )

    lines = []
    lines.append("=" * 75)
    lines.append("FITTWIN LIGHTGBM - SOTA BENCHMARK EVALUATION REPORT")
    lines.append("=" * 75)
    lines.append(f"Execution Time:          {time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Total Usable Records:    {len(raw_df):,}")
    lines.append(f"Held-Out Test Records:   {len(test_df):,}")
    lines.append(f"Accuracy:                {acc * 100:.2f}%")
    lines.append(f"Balanced Accuracy:       {bal_acc * 100:.2f}%")
    lines.append(f"Macro F1-Score:          {macro_f1 * 100:.2f}%")
    lines.append(f"Weighted F1-Score:       {weighted_f1 * 100:.2f}%")
    lines.append(f"Multi-Class Log Loss:    {test_loss:.4f}")

    lines.append("\n" + "-" * 75)
    lines.append("CLASS-WISE PERFORMANCE ON UNTOUCHED HELD-OUT TEST SET")
    lines.append("-" * 75)
    for name in LABEL_NAMES:
        st = report[name]
        lines.append(
            f"Class: {name:<20s} | Precision: {st['precision']*100:5.1f}% | "
            f"Recall: {st['recall']*100:5.1f}% | F1: {st['f1-score']*100:5.1f}% | "
            f"Support: {int(st['support']):,}"
        )

    lines.append("\n" + "-" * 75)
    lines.append("CONFUSION MATRIX")
    lines.append("-" * 75)
    lines.append("                     Predicted Small  Optimal  Large")
    lines.append(f"Actual Too Small       {conf_mat[0][0]:13d} {conf_mat[0][1]:8d} {conf_mat[0][2]:6d}")
    lines.append(f"Actual Optimal Fit     {conf_mat[1][0]:13d} {conf_mat[1][1]:8d} {conf_mat[1][2]:6d}")
    lines.append(f"Actual Too Large       {conf_mat[2][0]:13d} {conf_mat[2][1]:8d} {conf_mat[2][2]:6d}")

    lines.append("\n" + "-" * 75)
    lines.append("FEATURE IMPORTANCE RANKINGS (GAIN & SPLITS)")
    lines.append("-" * 75)
    lines.append(f"{'Feature':<28s} | {'Gain Importance':<18s} | {'Split Importance':<16s}")
    lines.append("-" * 75)
    for item in feat_imp:
        lines.append(f"{item['feature']:<28s} | {item['gain']:18.2f} | {item['splits']:16d}")
    lines.append("=" * 75 + "\n")

    report_text = "\n".join(lines)
    print(report_text)

    bundle = {
        "model": final_model,
        "feature_names": feature_names,
        "label_names": LABEL_NAMES,
        "categorical_features": CATEGORICAL_FEATURES,
        "item_stats": prep_final["item_stats"],
        "user_stats": prep_final["user_stats"],
        "cat_median_sizes": prep_final["cat_median_sizes"],
        "global_small_ratio": prep_final["global_small_ratio"],
        "global_large_ratio": prep_final["global_large_ratio"],
        "global_median_size": prep_final["global_median_size"],
        "threshold_multipliers": best_weights.tolist(),
        "category_map": CATEGORY_NAME_MAP,
        "length_map": LENGTH_NAME_MAP,
    }

    joblib.dump(bundle, MODEL_PATH)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(report_text)

    print(f"[Artifact] Saved model bundle to: {MODEL_PATH}")
    print(f"[Artifact] Saved text report to:   {REPORT_PATH}")
    print(f"[Completed] Execution completed in {time.time() - start_time:.2f}s.")

    return final_model, bundle


if __name__ == "__main__":
    run_production_pipeline()