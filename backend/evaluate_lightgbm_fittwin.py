import os
import json
import numpy as np
import pandas as pd
import joblib
from typing import Dict, Any, Tuple
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    log_loss
)
import lightgbm as lgb

FEATURE_NAMES = [
    "height",
    "weight",
    "bust",
    "waist",
    "hips",
    "across_shoulder",
    "inseam",
    "category_code",
    "preferred_fit_code",
    "garment_bust_target",
    "garment_waist_target",
    "garment_hips_target",
    "delta_bust",
    "delta_waist",
    "delta_hips"
]

LABEL_MAP = {
    0: "Too Small",
    1: "Optimal Fit (Kept)",
    2: "Too Large"
}

def generate_synthetic_sizing_dataset(num_samples: int = 2500, random_seed: int = 42) -> pd.DataFrame:
    """
    Generates a realistic synthetic e-commerce size & fit dataset matching ModCloth/RentTheRunway schemas.
    Features encompass user body measurements, garment category, preferred fit, target garment dimensions,
    and delta variance indicators.
    """
    np.random.seed(random_seed)

    # 1. User Physical Profile
    height = np.random.normal(168, 8, num_samples).clip(150, 195)
    weight = np.random.normal(68, 12, num_samples).clip(45, 115)
    bust = np.random.normal(92, 10, num_samples).clip(72, 130)
    waist = np.random.normal(76, 9, num_samples).clip(58, 115)
    hips = np.random.normal(98, 10, num_samples).clip(78, 135)
    across_shoulder = np.random.normal(41, 3, num_samples).clip(32, 52)
    inseam = np.random.normal(78, 5, num_samples).clip(62, 95)

    # Categorical Features
    # category_code: 0=Top, 1=Dress, 2=Bottom
    category_code = np.random.choice([0, 1, 2], size=num_samples, p=[0.45, 0.30, 0.25])
    # preferred_fit_code: 0=Slim, 1=Regular, 2=Relaxed, 3=Oversized
    preferred_fit_code = np.random.choice([0, 1, 2, 3], size=num_samples, p=[0.20, 0.50, 0.20, 0.10])

    # 2. Size Chart Target Garment Dimensions
    garment_bust_target = bust + np.random.normal(1.0, 5.0, num_samples)
    garment_waist_target = waist + np.random.normal(1.5, 4.5, num_samples)
    garment_hips_target = hips + np.random.normal(2.0, 5.0, num_samples)

    # Delta Variance Features
    delta_bust = bust - garment_bust_target
    delta_waist = waist - garment_waist_target
    delta_hips = hips - garment_hips_target

    # 3. Ground Truth Fit Label Calculation with Physical Rules & Noise
    # Tolerance offsets based on preferred fit
    # Slim (+1cm tight, -1.5cm loose), Regular (+2cm tight, -3cm loose), Relaxed (+2cm tight, -5cm loose), Oversized (+2cm tight, -8cm loose)
    tight_tol = np.where(preferred_fit_code == 0, 1.0, 2.0)
    loose_tol = np.where(preferred_fit_code == 0, 1.5,
                np.where(preferred_fit_code == 1, 3.0,
                np.where(preferred_fit_code == 2, 5.0, 8.0)))

    # Weighted effective delta based on category
    eff_delta = np.where(
        category_code == 0, 0.6 * delta_bust + 0.4 * delta_waist,
        np.where(category_code == 1, 0.4 * delta_bust + 0.4 * delta_waist + 0.2 * delta_hips,
                 0.6 * delta_waist + 0.4 * delta_hips)
    )

    fit_label = np.ones(num_samples, dtype=int)
    fit_label[eff_delta > tight_tol] = 0   # Too Small
    fit_label[eff_delta < -loose_tol] = 2  # Too Large

    # Add 4% realistic observational noise
    noise_idx = np.random.choice(num_samples, size=int(0.04 * num_samples), replace=False)
    fit_label[noise_idx] = np.random.choice([0, 1, 2], size=len(noise_idx))

    df = pd.DataFrame({
        "height": height,
        "weight": weight,
        "bust": bust,
        "waist": waist,
        "hips": hips,
        "across_shoulder": across_shoulder,
        "inseam": inseam,
        "category_code": category_code,
        "preferred_fit_code": preferred_fit_code,
        "garment_bust_target": garment_bust_target,
        "garment_waist_target": garment_waist_target,
        "garment_hips_target": garment_hips_target,
        "delta_bust": delta_bust,
        "delta_waist": delta_waist,
        "delta_hips": delta_hips,
        "fit_label": fit_label
    })

    return df

def train_and_evaluate_lightgbm() -> Tuple[lgb.LGBMClassifier, Dict[str, Any]]:
    """
    Trains LightGBM classifier on sizing dataset and computes full quantitative metrics.
    Exports trained model to backend/models/fittwin_lightgbm_model.joblib.
    """
    print("[1/4] Generating synthetic e-commerce sizing benchmark dataset...")
    df = generate_synthetic_sizing_dataset(num_samples=3000, random_seed=42)

    X = df[FEATURE_NAMES]
    y = df["fit_label"]

    # Stratified Train/Test Split (80/20)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    print(f"Dataset split: Train samples = {len(X_train)}, Test samples = {len(X_test)}")

    # 2. LightGBM Model Initialization & Training
    print("[2/4] Fitting LightGBM Size & Fit Classifier...")
    model = lgb.LGBMClassifier(
        n_estimators=120,
        learning_rate=0.04,
        num_leaves=31,
        max_depth=6,
        min_child_samples=20,
        subsample=0.8,
        colsample_bytree=0.8,
        objective="multiclass",
        num_class=3,
        random_state=42,
        verbosity=-1
    )

    model.fit(
        X_train,
        y_train,
        eval_set=[(X_test, y_test)],
        eval_names=["test_eval"]
    )

    # 3. Model Evaluation on Test Set
    print("[3/4] Evaluating LightGBM Model performance on unseen test set...")
    y_pred = model.predict(X_test)
    y_proba = model.predict_proba(X_test)

    acc = accuracy_score(y_test, y_pred)
    loss = log_loss(y_test, y_proba)
    conf_matrix = confusion_matrix(y_test, y_pred)
    cls_report = classification_report(y_test, y_pred, target_names=["Too Small", "Optimal Fit", "Too Large"], output_dict=True)

    # Feature Importance Analysis
    importances = model.feature_importances_
    feat_imp = sorted(zip(FEATURE_NAMES, importances), key=lambda x: x[1], reverse=True)

    metrics_report = {
        "accuracy": round(float(acc), 4),
        "log_loss": round(float(loss), 4),
        "confusion_matrix": conf_matrix.tolist(),
        "classification_report": cls_report,
        "feature_importances": {feat: int(imp) for feat, imp in feat_imp}
    }

    # 4. Save Model Artifact
    models_dir = os.path.join(os.path.dirname(__file__), "models")
    os.makedirs(models_dir, exist_ok=True)
    model_path = os.path.join(models_dir, "fittwin_lightgbm_model.joblib")
    joblib.dump(model, model_path)
    print(f"[4/4] Trained LightGBM model successfully exported to: {model_path}")

    # Output Evaluation Summary to Terminal
    print("\n" + "="*60)
    print("      FITTWIN LIGHTGBM MODEL EVALUATION REPORT")
    print("="*60)
    print(f"Overall Accuracy:  {acc*100:.2f}%")
    print(f"Multiclass LogLoss: {loss:.4f}\n")

    print("Class-Wise Performance Breakdown:")
    for label_name in ["Too Small", "Optimal Fit", "Too Large"]:
        stats = cls_report[label_name]
        print(f"  * {label_name:18s} | Precision: {stats['precision']*100:.1f}% | Recall: {stats['recall']*100:.1f}% | F1-Score: {stats['f1-score']*100:.1f}%")

    print("\nConfusion Matrix:")
    print("                  Predicted: Small  Optimal  Large")
    print(f"Actual: Too Small   {conf_matrix[0][0]:8d} {conf_matrix[0][1]:8d} {conf_matrix[0][2]:8d}")
    print(f"Actual: Optimal Fit {conf_matrix[1][0]:8d} {conf_matrix[1][1]:8d} {conf_matrix[1][2]:8d}")
    print(f"Actual: Too Large   {conf_matrix[2][0]:8d} {conf_matrix[2][1]:8d} {conf_matrix[2][2]:8d}")

    print("\nTop 5 Most Important Features:")
    for feat, imp in feat_imp[:5]:
        print(f"  - {feat:22s} : {imp} splits")
    print("="*60 + "\n")

    return model, metrics_report

if __name__ == "__main__":
    train_and_evaluate_lightgbm()
