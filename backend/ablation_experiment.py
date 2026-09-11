"""
Ablation Experiment: Model A (Full Model with Same-Row Review NLP Features)
                 vs Model B (Leakage-Safe Model with ALL Text/Review Features Removed)
"""

import os
import sys
import json
import re
import time
from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd
import lightgbm as lgb

from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, log_loss, classification_report

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOCAL_DATASET_PATH = os.path.join(DATA_DIR, "modcloth_final_data.json")

# Regex Lexicons
FIT_SMALL_REGEX = re.compile(r"\b(runs? small|size up|too small|tight|snug|squeezed|pinching|narrow)\b", re.IGNORECASE)
FIT_LARGE_REGEX = re.compile(r"\b(runs? (large|big)|size down|too (large|big)|loose|baggy|huge|gaping|swimming in)\b", re.IGNORECASE)
FIT_PERFECT_REGEX = re.compile(r"\b(perfect fit|true to size|fits like a glove|just right|fits perfectly)\b", re.IGNORECASE)

CUP_MAPPING = {"aa": 1, "a": 2, "b": 3, "c": 4, "d": 5, "dd/e": 6, "ddd/f": 7, "g": 8, "h": 9, "i": 10, "k": 11}

def parse_height_to_cm(value) -> float:
    if value is None or pd.isna(value): return np.nan
    val = str(value).strip().lower()
    m = re.search(r"(\d+)\s*ft\s*(\d+)?\s*in", val) or re.search(r"(\d+)\s*['’]\s*(\d+)?\s*[\"”]?", val)
    if m:
        return round((float(m.group(1)) * 12 + float(m.group(2) or 0)) * 2.54, 2)
    return np.nan

def parse_num(value) -> float:
    if value is None or pd.isna(value): return np.nan
    m = re.search(r"-?\d+(?:\.\d+)?", str(value).strip())
    return float(m.group()) if m else np.nan

def load_data() -> pd.DataFrame:
    records = []
    cat_map = {"new": 0, "sale": 0, "dresses": 1, "tops": 2, "bottoms": 3, "jackets": 4, "outerwear": 4}
    len_map = {"very short": 0, "slightly short": 1, "just right": 2, "slightly long": 3, "very long": 4}

    with open(LOCAL_DATASET_PATH, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip(): continue
            rec = json.loads(line)
            fit = str(rec.get("fit", "")).strip().lower()
            if fit not in {"small", "fit", "large"}: continue
            label = 0 if fit == "small" else (1 if fit == "fit" else 2)
            uid = rec.get("user_id")
            if uid is None: continue

            summary = str(rec.get("review_summary", "") or "")
            text = str(rec.get("review_text", "") or "")
            full_text = f"{summary} {text}".strip()

            h_cm = parse_height_to_cm(rec.get("height"))
            b_in = parse_num(rec.get("bust"))
            w_in = parse_num(rec.get("waist"))
            hip_in = parse_num(rec.get("hips"))

            records.append({
                "user_id": str(uid),
                "item_id": str(rec.get("item_id", "unknown")),
                "height_cm": h_cm,
                "bust_cm": b_in * 2.54 if not np.isnan(b_in) else np.nan,
                "waist_cm": w_in * 2.54 if not np.isnan(w_in) else np.nan,
                "hips_cm": hip_in * 2.54 if not np.isnan(hip_in) else np.nan,
                "size": parse_num(rec.get("size")),
                "category_code": cat_map.get(str(rec.get("category", "")).strip().lower(), 0),
                "length_code": len_map.get(str(rec.get("length", "")).strip().lower(), 5),
                "quality": parse_num(rec.get("quality")),
                "shoe_size": parse_num(rec.get("shoe size")),
                "bra_size": parse_num(rec.get("bra size")),
                "cup_code": CUP_MAPPING.get(str(rec.get("cup size", "")).strip().lower(), np.nan),
                "review_has_small_kw": 1 if FIT_SMALL_REGEX.search(full_text) else 0,
                "review_has_large_kw": 1 if FIT_LARGE_REGEX.search(full_text) else 0,
                "review_has_perfect_kw": 1 if FIT_PERFECT_REGEX.search(full_text) else 0,
                "review_char_len": len(full_text),
                "waist_is_missing": 1 if np.isnan(w_in) else 0,
                "bust_is_missing": 1 if np.isnan(b_in) else 0,
                "hips_is_missing": 1 if np.isnan(hip_in) else 0,
                "fit_label": label
            })
    return pd.DataFrame(records)

def fit_preprocessors(train_df: pd.DataFrame, m_item=20.0, m_user=5.0):
    g_small = float((train_df["fit_label"] == 0).mean())
    g_large = float((train_df["fit_label"] == 2).mean())

    item_stats = {}
    for item_id, grp in train_df.groupby("item_id"):
        cnt = len(grp)
        s_cnt = (grp["fit_label"] == 0).sum()
        l_cnt = (grp["fit_label"] == 2).sum()
        o_cnt = cnt - s_cnt - l_cnt
        p_s, p_o, p_l = (s_cnt + 1e-5)/cnt, (o_cnt + 1e-5)/cnt, (l_cnt + 1e-5)/cnt
        entropy = -float(p_s * np.log2(p_s) + p_o * np.log2(p_o) + p_l * np.log2(p_l))

        item_stats[item_id] = {
            "item_count": int(cnt),
            "item_too_small_ratio": float((s_cnt + m_item * g_small) / (cnt + m_item)),
            "item_too_large_ratio": float((l_cnt + m_item * g_large) / (cnt + m_item)),
            "item_fit_entropy": float(entropy),
            "item_avg_size": float(grp["size"].mean()) if "size" in grp.columns else np.nan,
            "item_text_small_ratio": float(grp["review_has_small_kw"].mean()),
            "item_text_large_ratio": float(grp["review_has_large_kw"].mean()),
        }

    user_stats = {}
    for user_id, grp in train_df.groupby("user_id"):
        cnt = len(grp)
        s_cnt = (grp["fit_label"] == 0).sum()
        l_cnt = (grp["fit_label"] == 2).sum()
        user_stats[user_id] = {
            "user_count": int(cnt),
            "user_too_small_ratio": float((s_cnt + m_user * g_small) / (cnt + m_user)),
            "user_too_large_ratio": float((l_cnt + m_user * g_large) / (cnt + m_user)),
        }

    cat_medians = train_df.groupby("category_code")["size"].median().to_dict()
    return {
        "item_stats": item_stats, "user_stats": user_stats, "cat_median_sizes": cat_medians,
        "global_small_ratio": g_small, "global_large_ratio": g_large, "m_item": m_item, "m_user": m_user,
        "global_median_size": float(train_df["size"].median())
    }

def extract_feat(df: pd.DataFrame, prep: Dict[str, Any], is_training: bool, include_text_features: bool):
    df_out = df.copy()
    m_i, m_u = prep["m_item"], prep["m_user"]
    g_small, g_large = prep["global_small_ratio"], prep["global_large_ratio"]
    i_stats, u_stats = prep["item_stats"], prep["user_stats"]

    # LOO for training rows
    if is_training:
        ig = df_out.groupby("item_id")["fit_label"]
        cnt_s = ig.transform("count")
        s_cnt = ig.transform(lambda s: (s == 0).sum())
        l_cnt = ig.transform(lambda s: (s == 2).sum())
        is_s = (df_out["fit_label"] == 0).astype(int)
        is_l = (df_out["fit_label"] == 2).astype(int)
        adj_cnt = np.maximum(0, cnt_s - 1)
        adj_small = np.maximum(0, s_cnt - is_s)
        adj_large = np.maximum(0, l_cnt - is_l)
        df_out["item_too_small_ratio"] = (adj_small + m_i * g_small) / (adj_cnt + m_i)
        df_out["item_too_large_ratio"] = (adj_large + m_i * g_large) / (adj_cnt + m_i)
        df_out["item_sample_count"] = adj_cnt
        df_out["item_fit_entropy"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_fit_entropy", 1.58))
        df_out["item_avg_size"] = np.where(adj_cnt > 0, (df_out.groupby("item_id")["size"].transform("sum") - df_out["size"]) / adj_cnt, prep["global_median_size"])
        
        ug = df_out.groupby("user_id")["fit_label"]
        u_cnt = ug.transform("count")
        u_s = ug.transform(lambda s: (s == 0).sum())
        u_l = ug.transform(lambda s: (s == 2).sum())
        u_adj_cnt = np.maximum(0, u_cnt - 1)
        u_adj_small = np.maximum(0, u_s - is_s)
        u_adj_large = np.maximum(0, u_l - is_l)
        df_out["user_too_small_ratio"] = (u_adj_small + m_u * g_small) / (u_adj_cnt + m_u)
        df_out["user_too_large_ratio"] = (u_adj_large + m_u * g_large) / (u_adj_cnt + m_u)
        df_out["user_review_count"] = u_adj_cnt
    else:
        df_out["item_too_small_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_too_small_ratio", g_small))
        df_out["item_too_large_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_too_large_ratio", g_large))
        df_out["item_sample_count"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_count", 0))
        df_out["item_fit_entropy"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_fit_entropy", 1.58))
        df_out["item_avg_size"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_avg_size", prep["global_median_size"]))
        df_out["user_too_small_ratio"] = df_out["user_id"].map(lambda x: u_stats.get(x, {}).get("user_too_small_ratio", g_small))
        df_out["user_too_large_ratio"] = df_out["user_id"].map(lambda x: u_stats.get(x, {}).get("user_too_large_ratio", g_large))
        df_out["user_review_count"] = df_out["user_id"].map(lambda x: u_stats.get(x, {}).get("user_count", 0))

    if include_text_features:
        df_out["item_text_small_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_text_small_ratio", 0.0))
        df_out["item_text_large_ratio"] = df_out["item_id"].map(lambda x: i_stats.get(x, {}).get("item_text_large_ratio", 0.0))

    # Deviations & Physical Proxies
    df_out["size_vs_item_avg"] = df_out["size"] - df_out["item_avg_size"]
    df_out["size_vs_cat_median"] = df_out["size"] - df_out["category_code"].map(prep["cat_median_sizes"]).fillna(prep["global_median_size"])
    df_out["bra_band_to_cup_ratio"] = np.where(df_out["cup_code"] > 0, df_out["bra_size"] / df_out["cup_code"], np.nan)
    df_out["cup_volume_proxy"] = df_out["cup_code"] * np.sqrt(np.maximum(df_out["bra_size"], 1.0))
    df_out["height_to_shoe_ratio"] = np.where((df_out["shoe_size"] > 0) & (df_out["height_cm"] > 0), df_out["height_cm"] / df_out["shoe_size"], np.nan)
    df_out["hips_to_height"] = np.where(df_out["height_cm"] > 0, df_out["hips_cm"] / df_out["height_cm"], np.nan)
    df_out["bust_to_hips"] = np.where(df_out["hips_cm"] > 0, df_out["bust_cm"] / df_out["hips_cm"], np.nan)
    df_out["waist_to_hips"] = np.where(df_out["hips_cm"] > 0, df_out["waist_cm"] / df_out["hips_cm"], np.nan)
    df_out["size_to_hips_diff"] = df_out["hips_cm"] - (df_out["size"] * 2.54)
    df_out["tall_short_conflict"] = np.where((df_out["height_cm"] > 170) & (df_out["length_code"].isin([0, 1])), 1, 0)
    df_out["petite_long_conflict"] = np.where((df_out["height_cm"] < 155) & (df_out["length_code"].isin([3, 4])), 1, 0)

    for c in ["category_code", "length_code"]:
        df_out[c] = df_out[c].astype("category")

    cols = [
        "size", "category_code", "length_code", "quality", "height_cm", "bust_cm", "waist_cm", "hips_cm",
        "bra_size", "cup_code", "shoe_size", "waist_is_missing", "bust_is_missing", "hips_is_missing",
        "item_too_small_ratio", "item_too_large_ratio", "item_sample_count", "item_fit_entropy", "item_avg_size",
        "user_too_small_ratio", "user_too_large_ratio", "user_review_count", "size_vs_item_avg", "size_vs_cat_median",
        "bra_band_to_cup_ratio", "cup_volume_proxy", "height_to_shoe_ratio", "hips_to_height", "bust_to_hips",
        "waist_to_hips", "size_to_hips_diff", "tall_short_conflict", "petite_long_conflict"
    ]
    if include_text_features:
        cols.extend(["item_text_small_ratio", "item_text_large_ratio", "review_has_small_kw", "review_has_large_kw", "review_has_perfect_kw", "review_char_len"])

    return df_out[cols].copy()

def run_ablation():
    print("=" * 80)
    print("LIGHTGBM TARGET LEAKAGE AUDIT & ABLATION EXPERIMENT")
    print("=" * 80)
    df = load_data()
    groups = df["user_id"]
    y_raw = df["fit_label"].astype(int)

    # 70 / 10 / 20 split
    gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    tv_idx, test_idx = next(gss.split(df, y_raw, groups=groups))
    tv_df, test_df = df.iloc[tv_idx].copy(), df.iloc[test_idx].copy()

    gss_val = GroupShuffleSplit(n_splits=1, test_size=0.125, random_state=42)
    tr_idx, val_idx = next(gss_val.split(tv_df, tv_df["fit_label"], groups=tv_df["user_id"]))
    train_df, val_df = tv_df.iloc[tr_idx].copy(), tv_df.iloc[val_idx].copy()

    print(f"Dataset Size: {len(df):,} rows | Train={len(train_df):,} | Val={len(val_df):,} | Test={len(test_df):,}")

    prep_train = fit_preprocessors(train_df)

    def train_eval(model_name: str, include_text: bool):
        print(f"\n--- Running {model_name} ---")
        X_tr = extract_feat(train_df, prep_train, is_training=True, include_text_features=include_text)
        X_va = extract_feat(val_df, prep_train, is_training=False, include_text_features=include_text)
        y_tr, y_va = train_df["fit_label"].values, val_df["fit_label"].values

        clf = lgb.LGBMClassifier(
            objective="multiclass", num_class=3, n_estimators=1600, learning_rate=0.02,
            num_leaves=55, max_depth=8, min_child_samples=20, subsample=0.85, colsample_bytree=0.75,
            reg_alpha=0.4, reg_lambda=0.6, class_weight={0: 1.4, 1: 0.85, 2: 1.4}, random_state=42, verbosity=-1
        )
        clf.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], callbacks=[lgb.early_stopping(50, verbose=False)])

        # Retrain on Combined Train + Val
        tv_combined = pd.concat([train_df, val_df], ignore_index=True)
        prep_final = fit_preprocessors(tv_combined)
        X_tv = extract_feat(tv_combined, prep_final, is_training=True, include_text_features=include_text)
        X_te = extract_feat(test_df, prep_final, is_training=False, include_text_features=include_text)
        y_tv, y_te = tv_combined["fit_label"].values, test_df["fit_label"].values

        final_clf = lgb.LGBMClassifier(
            objective="multiclass", num_class=3, n_estimators=clf.best_iteration_, learning_rate=0.02,
            num_leaves=55, max_depth=8, min_child_samples=20, subsample=0.85, colsample_bytree=0.75,
            reg_alpha=0.4, reg_lambda=0.6, class_weight={0: 1.4, 1: 0.85, 2: 1.4}, random_state=42, verbosity=-1
        )
        final_clf.fit(X_tv, y_tv)

        preds = final_clf.predict(X_te)
        proba = final_clf.predict_proba(X_te)

        acc = accuracy_score(y_te, preds)
        bal_acc = balanced_accuracy_score(y_te, preds)
        macro_f1 = f1_score(y_te, preds, average="macro")
        w_f1 = f1_score(y_te, preds, average="weighted")
        loss = log_loss(y_te, proba)

        print(f"[{model_name} Test Results]")
        print(f"  Accuracy:          {acc*100:.2f}%")
        print(f"  Balanced Accuracy: {bal_acc*100:.2f}%")
        print(f"  Macro F1-Score:    {macro_f1*100:.2f}%")
        print(f"  Weighted F1-Score: {w_f1*100:.2f}%")
        print(f"  Log Loss:          {loss:.4f}")

        return {
            "model_name": model_name,
            "accuracy": acc,
            "balanced_accuracy": bal_acc,
            "macro_f1": macro_f1,
            "weighted_f1": w_f1,
            "log_loss": loss
        }

    res_A = train_eval("Model A (Full Model with Review Text Features)", include_text=True)
    res_B = train_eval("Model B (Leakage-Safe Model: NO Same-Row Text Features)", include_text=False)

    print("\n" + "=" * 80)
    print("LEAKAGE AUDIT COMPARISON SUMMARY")
    print("=" * 80)
    print(f"Metric                | Model A (With Text) | Model B (Leakage-Safe)")
    print("-" * 80)
    print(f"Accuracy              | {res_A['accuracy']*100:17.2f}% | {res_B['accuracy']*100:20.2f}%")
    print(f"Balanced Accuracy     | {res_A['balanced_accuracy']*100:17.2f}% | {res_B['balanced_accuracy']*100:20.2f}%")
    print(f"Macro F1-Score        | {res_A['macro_f1']*100:17.2f}% | {res_B['macro_f1']*100:20.2f}%")
    print(f"Weighted F1-Score     | {res_A['weighted_f1']*100:17.2f}% | {res_B['weighted_f1']*100:20.2f}%")
    print(f"LogLoss               | {res_A['log_loss']:17.4f} | {res_B['log_loss']:20.4f}")
    print("=" * 80)

if __name__ == "__main__":
    run_ablation()
