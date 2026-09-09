"""
Evaluation Script for IDM-VTON Virtual Try-On Results.

This script scans existing try-on outputs without re-running model inference.
It generates a structured CSV for manual evaluation with columns:
  image_id, garment_similarity, color_preservation, garment_alignment, naturalness, identity_preservation, overall_score, comments
It also provides a summary utility to calculate average scores for each metric (1-5 rating scale) and overall average.
"""

import os
import csv
import sys
import argparse
import glob
from typing import List, Dict, Any, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GENERATED_DIR = os.path.join(BASE_DIR, "generated_tryons")
PERSONS_DIR = os.path.join(BASE_DIR, "processed_persons")
GARMENTS_DIR = os.path.join(BASE_DIR, "processed_garments")
UPLOADS_DIR = os.path.join(BASE_DIR, "temp_uploads")

CSV_COLUMNS = [
    "image_id",
    "garment_similarity",
    "color_preservation",
    "garment_alignment",
    "naturalness",
    "identity_preservation",
    "overall_score",
    "comments"
]

METRIC_COLUMNS = [
    "garment_similarity",
    "color_preservation",
    "garment_alignment",
    "naturalness",
    "identity_preservation"
]


def find_existing_tryon_images() -> List[str]:
    """
    Scans generated_tryons directory for tryon output images.
    """
    if not os.path.exists(GENERATED_DIR):
        print(f"[Warning] Directory {GENERATED_DIR} does not exist.")
        return []

    pattern = os.path.join(GENERATED_DIR, "*.png")
    image_files = sorted(glob.glob(pattern))

    # Exclude intermediate masks or debug images
    valid_tryon_images = []
    for filepath in image_files:
        filename = os.path.basename(filepath)
        if filename.startswith("tryon_") or filename in ["final_result.png", "vton_raw_output.png"]:
            valid_tryon_images.append(filename)

    return valid_tryon_images


def generate_evaluation_csv(output_csv_path: str, prefill_samples: bool = False) -> None:
    """
    Generates CSV template with all indexed try-on outputs and required evaluation columns.
    """
    tryon_filenames = find_existing_tryon_images()

    if not tryon_filenames:
        print("[Error] No generated try-on images found in generated_tryons directory.")
        return

    print(f"Indexing {len(tryon_filenames)} try-on images from {GENERATED_DIR}...")

    rows = []
    for filename in tryon_filenames:
        if prefill_samples:
            # Demonstration sample ratings on 1-5 scale for testing
            row = {
                "image_id": filename,
                "garment_similarity": "4.5",
                "color_preservation": "4.8",
                "garment_alignment": "4.2",
                "naturalness": "4.4",
                "identity_preservation": "4.7",
                "overall_score": "4.52",
                "comments": "Good garment fit and color fidelity."
            }
        else:
            # Blank template for manual evaluation
            row = {
                "image_id": filename,
                "garment_similarity": "",
                "color_preservation": "",
                "garment_alignment": "",
                "naturalness": "",
                "identity_preservation": "",
                "overall_score": "",
                "comments": ""
            }
        rows.append(row)

    with open(output_csv_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Successfully generated evaluation CSV: {output_csv_path}")
    print(f"Columns: {', '.join(CSV_COLUMNS)}")
    print("Scale: 1 (Poor) to 5 (Excellent)")


def calculate_evaluation_summary(csv_path: str, summary_txt_path: Optional[str] = None) -> Dict[str, float]:
    """
    Reads populated manual evaluation CSV, validates 1-5 rating scores,
    calculates metric averages and overall average score.
    """
    if not os.path.exists(csv_path):
        print(f"[Error] Evaluation CSV file not found at: {csv_path}")
        return {}

    metric_totals = {metric: 0.0 for metric in METRIC_COLUMNS}
    metric_counts = {metric: 0 for metric in METRIC_COLUMNS}
    overall_scores = []

    valid_rows_count = 0

    with open(csv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row_idx, row in enumerate(reader, start=2):
            image_id = row.get("image_id", f"Row_{row_idx}")

            row_metrics = []
            for metric in METRIC_COLUMNS:
                val_str = (row.get(metric) or "").strip()
                if val_str:
                    try:
                        val = float(val_str)
                        if 1.0 <= val <= 5.0:
                            metric_totals[metric] += val
                            metric_counts[metric] += 1
                            row_metrics.append(val)
                        else:
                            print(f"[Warning] Row {row_idx} ({image_id}): {metric} value {val} out of 1-5 scale range.")
                    except ValueError:
                        print(f"[Warning] Row {row_idx} ({image_id}): Invalid numeric value '{val_str}' for {metric}.")

            # Compute or validate overall_score for this row
            overall_val_str = (row.get("overall_score") or "").strip()
            if overall_val_str:
                try:
                    overall_val = float(overall_val_str)
                    if 1.0 <= overall_val <= 5.0:
                        overall_scores.append(overall_val)
                except ValueError:
                    pass
            elif row_metrics:
                # If overall_score column was left empty, average the row's metric scores
                row_avg = sum(row_metrics) / len(row_metrics)
                overall_scores.append(row_avg)

            if row_metrics:
                valid_rows_count += 1

    if valid_rows_count == 0:
        print("[Notice] No completed ratings found in CSV yet. Please add scores (1-5 scale) in the CSV.")
        return {}

    metric_averages = {}
    for metric in METRIC_COLUMNS:
        count = metric_counts[metric]
        metric_averages[metric] = round(metric_totals[metric] / count, 2) if count > 0 else 0.0

    grand_overall_avg = round(sum(overall_scores) / len(overall_scores), 2) if overall_scores else 0.0

    # Print Summary Report Table
    print("\n" + "=" * 60)
    print("      IDM-VTON VIRTUAL TRY-ON EVALUATION SUMMARY REPORT")
    print("=" * 60)
    print(f"Total Evaluated Images: {valid_rows_count}")
    print(f"Rating Scale: 1 (Poor) to 5 (Excellent)")
    print("-" * 60)
    print(f"{'Metric':<28} | {'Average Score (1-5)':<20}")
    print("-" * 60)

    for metric in METRIC_COLUMNS:
        formatted_name = metric.replace("_", " ").title()
        score = metric_averages[metric]
        print(f"{formatted_name:<28} | {score:<20.2f}")

    print("-" * 60)
    print(f"{'OVERALL AVERAGE SCORE':<28} | {grand_overall_avg:<20.2f}")
    print("=" * 60 + "\n")

    if summary_txt_path:
        with open(summary_txt_path, "w", encoding="utf-8") as sf:
            sf.write("=" * 60 + "\n")
            sf.write("      IDM-VTON VIRTUAL TRY-ON EVALUATION SUMMARY REPORT\n")
            sf.write("=" * 60 + "\n")
            sf.write(f"Total Evaluated Images: {valid_rows_count}\n")
            sf.write("Rating Scale: 1 (Poor) to 5 (Excellent)\n")
            sf.write("-" * 60 + "\n")
            sf.write(f"{'Metric':<28} | {'Average Score (1-5)':<20}\n")
            sf.write("-" * 60 + "\n")
            for metric in METRIC_COLUMNS:
                formatted_name = metric.replace("_", " ").title()
                score = metric_averages[metric]
                sf.write(f"{formatted_name:<28} | {score:<20.2f}\n")
            sf.write("-" * 60 + "\n")
            sf.write(f"{'OVERALL AVERAGE SCORE':<28} | {grand_overall_avg:<20.2f}\n")
            sf.write("=" * 60 + "\n")
        print(f"Saved evaluation summary report to: {summary_txt_path}")

    return {**metric_averages, "overall_average": grand_overall_avg}


def main():
    parser = argparse.ArgumentParser(description="Evaluation script for IDM-VTON Virtual Try-On results.")
    parser.add_argument(
        "--generate-csv",
        action="store_true",
        help="Generate evaluation CSV template for existing try-on outputs."
    )
    parser.add_argument(
        "--csv-path",
        type=str,
        default=os.path.join(BASE_DIR, "vton_manual_evaluation.csv"),
        help="Path for evaluation CSV file (default: backend/vton_manual_evaluation.csv)."
    )
    parser.add_argument(
        "--summarize",
        action="store_true",
        help="Calculate and display evaluation summary metrics from CSV."
    )
    parser.add_argument(
        "--prefill-samples",
        action="store_true",
        help="Prefill CSV with sample ratings (1-5 scale) for quick testing/demonstration."
    )
    parser.add_argument(
        "--summary-path",
        type=str,
        default=os.path.join(BASE_DIR, "vton_evaluation_summary.txt"),
        help="Path for saving text summary report (default: backend/vton_evaluation_summary.txt)."
    )

    args = parser.parse_args()

    # If no flags passed, run both generation and summary by default
    if not args.generate_csv and not args.summarize:
        print("[Info] No mode flag specified. Running both CSV generation and summary report...\n")
        generate_evaluation_csv(args.csv_path, prefill_samples=args.prefill_samples)
        calculate_evaluation_summary(args.csv_path, summary_txt_path=args.summary_path)
        return

    if args.generate_csv:
        generate_evaluation_csv(args.csv_path, prefill_samples=args.prefill_samples)

    if args.summarize:
        calculate_evaluation_summary(args.csv_path, summary_txt_path=args.summary_path)


if __name__ == "__main__":
    main()
