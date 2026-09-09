import os
import shutil
import hashlib
import uuid
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from services.product_extractor import p_extractor
from services.garment_processor import garment_processor
from services.person_processor import person_processor
from services.virtual_tryon import virtual_tryon
from services.fittwin_service import fittwin_calculator
from extractors.size_chart_extractor import size_chart_extractor
from models.fittwin_models import UserProfile, FitRecommendationResponse
from models.return_guard_models import ReturnGuardInput, ReturnGuardOutput
from services.return_guard_service import return_guard_service
from config.vton_config import get_category_config

from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder

app = FastAPI(title="AI Virtual Try-On Assistant Backend")

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    error_msgs = []
    for err in errors:
        msg = err.get("msg", "")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        loc_parts = [str(l) for l in err.get("loc", []) if l not in ("body",)]
        loc = " -> ".join(loc_parts)
        if loc:
            error_msgs.append(f"{loc}: {msg}")
        else:
            error_msgs.append(msg)
    clean_msg = "; ".join(error_msgs) if error_msgs else "Validation error occurred."
    return JSONResponse(
        status_code=422,
        content={"success": False, "error": clean_msg, "detail": jsonable_encoder(errors)}
    )

# Enable CORS for frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For development, allow all origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Directory to save temporary uploads, processed garments, processed persons, and generated tryons
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "temp_uploads")
PROCESSED_DIR = os.path.join(BASE_DIR, "processed_garments")
PERSONS_DIR = os.path.join(BASE_DIR, "processed_persons")
GENERATED_DIR = os.path.join(BASE_DIR, "generated_tryons")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)
os.makedirs(PERSONS_DIR, exist_ok=True)
os.makedirs(GENERATED_DIR, exist_ok=True)

# Mount static directories for frontend resources, processed garments, persons, and generated tryons
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")
if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

@app.get("/", response_class=FileResponse)
async def serve_root_index():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return JSONResponse(status_code=404, content={"error": "index.html not found"})

@app.get("/styles.css", response_class=FileResponse)
async def serve_root_styles():
    styles_path = os.path.join(FRONTEND_DIR, "styles.css")
    if os.path.exists(styles_path):
        return FileResponse(styles_path)
    return JSONResponse(status_code=404, content={"error": "styles.css not found"})

@app.get("/app.js", response_class=FileResponse)
async def serve_root_app_js():
    js_path = os.path.join(FRONTEND_DIR, "app.js")
    if os.path.exists(js_path):
        return FileResponse(js_path)
    return JSONResponse(status_code=404, content={"error": "app.js not found"})

app.mount("/temp_uploads", StaticFiles(directory=UPLOAD_DIR), name="temp_uploads")
app.mount("/processed_garments", StaticFiles(directory=PROCESSED_DIR), name="processed_garments")
app.mount("/processed_persons", StaticFiles(directory=PERSONS_DIR), name="processed_persons")
app.mount("/generated_tryons", StaticFiles(directory=GENERATED_DIR), name="generated_tryons")

class ExtractProductRequest(BaseModel):
    url: str

class ProcessGarmentRequest(BaseModel):
    image_url: str
    product_name: Optional[str] = None
    category: Optional[str] = None

# 1. Phase 6 End-to-End Unified Try-On Orchestrator Endpoint
async def handle_unified_tryon(
    req: Request,
    product_url: str = Form(...),
    user_photo: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
    category: Optional[str] = Form(None),
    selected_size: Optional[str] = Form(None),
    fit_height: Optional[float] = Form(None),
    fit_weight: Optional[float] = Form(None),
    fit_bust: Optional[float] = Form(None),
    fit_chest: Optional[float] = Form(None),
    fit_waist: Optional[float] = Form(None),
    fit_hips: Optional[float] = Form(None),
    fit_hip: Optional[float] = Form(None),
    fit_across_shoulder: Optional[float] = Form(None),
    fit_shoulder: Optional[float] = Form(None),
    fit_front_length: Optional[float] = Form(None),
    fit_length: Optional[float] = Form(None),
    fit_inseam: Optional[float] = Form(None),
    fit_thigh: Optional[float] = Form(None),
    fit_sleeve: Optional[float] = Form(None),
    fit_unit: Optional[str] = Form("cm"),
    fit_preference: Optional[str] = Form("Regular")
):
    current_stage = "input_validation"
    try:
        photo_file = user_photo or image
        url = (product_url or "").strip()

        if not category or not isinstance(category, str) or not category.strip():
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "input_validation", "error": "Please select a clothing category."}
            )

        req_cat = category.strip().lower()
        if req_cat not in ["top", "dress", "bottom"]:
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "input_validation", "error": f"Invalid category '{category}'. Only 'top', 'dress', and 'bottom' are supported."}
            )

        cat_config = get_category_config(req_cat)
        vton_cat = cat_config["vton_category"]

        # Debug Logging
        print(f"[VTON] Requested category: {req_cat}, VTON category: {vton_cat}, Selected Size: {selected_size or 'Default'}")

        # 1. Stage: input_validation
        if not url:
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "input_validation", "error": "Product URL cannot be empty."}
            )

        if not p_extractor.is_safe_url(url):
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "input_validation", "error": "Invalid, unsupported, or unsafe product URL provided."}
            )

        if not photo_file or not photo_file.filename:
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "input_validation", "error": "User photo file is missing."}
            )

        allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
        file_ext = os.path.splitext(photo_file.filename.lower())[1]
        if file_ext not in allowed_extensions:
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "input_validation", "error": f"Unsupported file format '{file_ext}'. Allowed formats: JPG, JPEG, PNG, WEBP."}
            )

        base_url = str(req.base_url).rstrip("/")

        # Save original user photo for BEFORE comparison
        orig_filename = f"user_orig_{uuid.uuid4().hex[:10]}{file_ext}"
        orig_filepath = os.path.join(UPLOAD_DIR, orig_filename)
        try:
            content = await photo_file.read()
            with open(orig_filepath, "wb") as f:
                f.write(content)
            original_user_image_url = f"{base_url}/temp_uploads/{orig_filename}"
        except Exception as e_save:
            import traceback
            tb = traceback.format_exc()
            print(f"[Stage user_photo_save Exception]: {e_save}\n{tb}")
            return JSONResponse(
                status_code=500,
                content={"success": False, "stage": "input_validation", "error": f"Failed to save user photo: {str(e_save)}"}
            )

        # 2. Stage: product_extraction
        current_stage = "product_extraction"
        extraction_res = p_extractor.extract_product(url)
        if not extraction_res.get("success"):
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "product_extraction", "error": extraction_res.get("message") or "Could not extract product from URL."}
            )

        extracted_image_url = extraction_res.get("image")
        product_name = extraction_res.get("name")
        size_chart = extraction_res.get("size_chart", {})

        # Independent FitTwin calculation if user measurements provided
        fittwin_result = None
        bust_val = fit_bust if fit_bust is not None else fit_chest
        hips_val = fit_hips if fit_hips is not None else fit_hip
        shoulder_val = fit_across_shoulder if fit_across_shoulder is not None else fit_shoulder
        length_val = fit_front_length if fit_front_length is not None else fit_length

        if fit_height or fit_weight or bust_val or fit_waist or hips_val or shoulder_val or length_val or fit_inseam:
            try:
                user_prof = UserProfile(
                    height=fit_height,
                    weight=fit_weight,
                    bust=bust_val,
                    waist=fit_waist,
                    hips=hips_val,
                    across_shoulder=shoulder_val,
                    front_length=length_val,
                    inseam=fit_inseam,
                    thigh=fit_thigh,
                    sleeve_length=fit_sleeve,
                    unit=fit_unit or "cm",
                    preferred_fit=fit_preference or "Regular",
                    category=req_cat
                )
                garment_cat = req_cat if req_cat else garment_processor.infer_garment_category(product_name)
                rec = fittwin_calculator.calculate_fit(user_prof, size_chart, garment_cat)
                fittwin_result = {
                    "success": True,
                    "product_name": product_name,
                    "recommended_size": rec.recommended_size,
                    "selected_size": selected_size or rec.recommended_size,
                    "confidence": rec.confidence_score,
                    "confidence_level": rec.confidence_level,
                    "confidence_reason": rec.confidence_reason,
                    "confidence_breakdown": rec.confidence_breakdown,
                    "fit_status": rec.fit_status,
                    "preferred_fit_applied": rec.preferred_fit_applied,
                    "compared_dimensions_count": rec.compared_dimensions_count,
                    "compared_dimensions": rec.compared_dimensions,
                    "ignored_dimensions": rec.ignored_dimensions,
                    "dimension_results": {k: v.dict() for k, v in rec.dimension_results.items()},
                    "size_scores": rec.size_scores,
                    "explanation_bullets": rec.explanation_bullets,
                    "alternative_size": rec.alternative_size,
                    "alternative_reason": rec.alternative_reason,
                    "conflict_warning": rec.conflict_warning,
                    "out_of_range_details": rec.out_of_range_details,
                    "explanation": rec.reason,
                    "warnings": rec.data_quality_warnings,
                    "data_quality": {
                        "is_chart_available": rec.is_chart_available,
                        "original_unit": size_chart.get("original_unit", "unknown"),
                        "normalized_unit": size_chart.get("normalized_unit", "unknown"),
                        "source": extraction_res.get("source", "unknown")
                    }
                }
            except Exception as ft_e:
                print(f"[Phase 6 FitTwin Soft Failure]: {ft_e}")
                fittwin_result = None

        # 3. Stage: garment_processing
        current_stage = "garment_processing"
        req_cat = (category or "").strip().lower()
        selected_category = req_cat if req_cat else None
        garment_res = garment_processor.process_garment(extracted_image_url, product_name=product_name, garment_category=selected_category)
        if not garment_res.get("success"):
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "garment_processing", "error": garment_res.get("message") or "Garment processing failed."}
            )

        garment_filename = garment_res.get("filename")
        garment_category = garment_res.get("garment_category", "upper clothing")
        processed_garment_url = f"{base_url}/processed_garments/{garment_filename}"
        processed_garment_path = os.path.join(PROCESSED_DIR, garment_filename)

        # 4. Stage: person_processing
        current_stage = "person_processing"
        person_result = person_processor.process_person(content, category=req_cat)
        if not person_result.get("success"):
            return JSONResponse(
                status_code=400,
                content={"success": False, "stage": "person_processing", "error": person_result.get("error") or "Person processing failed."}
            )

        person_filename = person_result.get("filename")
        processed_person_url = f"{base_url}/processed_persons/{person_filename}"

        # 5. Stage: virtual_tryon
        current_stage = "virtual_tryon"
        person_processed_path = person_result.get("processed_image_path") or orig_filepath
        vton_result = virtual_tryon.generate_tryon(
            person_image_path=person_processed_path,
            garment_image_path=processed_garment_path,
            garment_category=req_cat,
            garment_description=product_name
        )

        if not vton_result.get("success"):
            err_detail = vton_result.get("error") or "Virtual Try-On generation failed."
            print(f"[Phase 6 VTON Stage Failure]: {err_detail}")
            return JSONResponse(
                status_code=500,
                content={"success": False, "stage": "virtual_tryon", "error": err_detail, "fittwin_result": fittwin_result}
            )

        # 6. Stage: result_saving
        current_stage = "result_saving"
        tryon_filename = vton_result.get("filename")
        generated_image_url = f"{base_url}/generated_tryons/{tryon_filename}"

        mask_fn = vton_result.get("mask_filename")
        parsed_fn = vton_result.get("parsed_filename")
        person_mask_url = f"{base_url}/processed_persons/{mask_fn}" if mask_fn else None
        person_parsed_url = f"{base_url}/processed_persons/{parsed_fn}" if parsed_fn else None

        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "product_name": product_name,
                "product_image": extracted_image_url,
                "original_image": original_user_image_url,
                "processed_person_image": processed_person_url,
                "processed_garment_image": processed_garment_url,
                "person_mask_image": person_mask_url,
                "person_parsed_image": person_parsed_url,
                "generated_image": generated_image_url,
                "model": vton_result.get("model", "IDM-VTON"),
                "garment_category": garment_category,
                "filename": tryon_filename,
                "fittwin_result": fittwin_result
            }
        )
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"[Phase 6 Orchestration Exception at stage '{current_stage}']: {e}\n{tb}")
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "stage": current_stage,
                "error": f"Virtual try-on failed during '{current_stage}': {str(e)}"
            }
        )

@app.post("/try-on")
async def tryon_unified_endpoint(
    req: Request,
    product_url: str = Form(...),
    user_photo: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
    category: Optional[str] = Form(None),
    fit_height: Optional[float] = Form(None),
    fit_chest: Optional[float] = Form(None),
    fit_waist: Optional[float] = Form(None),
    fit_shoulder: Optional[float] = Form(None),
    fit_hip: Optional[float] = Form(None),
    fit_sleeve: Optional[float] = Form(None),
    fit_unit: Optional[str] = Form("cm"),
    fit_preference: Optional[str] = Form("Regular")
):
    return await handle_unified_tryon(
        req, product_url=product_url, user_photo=user_photo, image=image, category=category,
        fit_height=fit_height, fit_chest=fit_chest, fit_waist=fit_waist,
        fit_shoulder=fit_shoulder, fit_hip=fit_hip, fit_sleeve=fit_sleeve,
        fit_unit=fit_unit, fit_preference=fit_preference
    )

@app.post("/api/try-on")
async def api_tryon_unified_endpoint(
    req: Request,
    product_url: str = Form(...),
    user_photo: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
    category: Optional[str] = Form(None),
    fit_height: Optional[float] = Form(None),
    fit_chest: Optional[float] = Form(None),
    fit_waist: Optional[float] = Form(None),
    fit_shoulder: Optional[float] = Form(None),
    fit_hip: Optional[float] = Form(None),
    fit_sleeve: Optional[float] = Form(None),
    fit_unit: Optional[str] = Form("cm"),
    fit_preference: Optional[str] = Form("Regular")
):
    return await handle_unified_tryon(
        req, product_url=product_url, user_photo=user_photo, image=image, category=category,
        fit_height=fit_height, fit_chest=fit_chest, fit_waist=fit_waist,
        fit_shoulder=fit_shoulder, fit_hip=fit_hip, fit_sleeve=fit_sleeve,
        fit_unit=fit_unit, fit_preference=fit_preference
    )

@app.post("/api/tryon")
async def api_tryon_legacy_endpoint(
    req: Request,
    product_url: str = Form(...),
    user_photo: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
    category: Optional[str] = Form(None)
):
    return await handle_unified_tryon(req, product_url=product_url, user_photo=user_photo, image=image, category=category)

# 2. Phase 2 Product Extraction Endpoint
@app.post("/api/extract-product")
def extract_product_endpoint(request: ExtractProductRequest):
    url = request.url.strip()
    
    if not url:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "URL cannot be empty."}
        )
        
    if not p_extractor.is_safe_url(url):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Invalid, unsupported, or unsafe URL provided."}
        )

    try:
        result = p_extractor.extract_product(url)
        if result.get("success"):
            return JSONResponse(
                status_code=200,
                content={
                    "success": True,
                    "name": result.get("name"),
                    "image": result.get("image"),
                    "source": result.get("source"),
                    "size_chart": result.get("size_chart")
                }
            )
        else:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": result.get("message") or "Unable to extract product information from this URL."
                }
            )
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": f"Server error: {str(e)}"}
        )

# FitTwin Profile Validation Endpoint
@app.post("/api/fittwin/profile")
def validate_user_profile(profile: UserProfile):
    try:
        norm_profile = profile.to_normalized_cm()
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "message": "User profile validated successfully.",
                "profile": profile.dict(),
                "normalized_profile": norm_profile.dict()
            }
        )
    except Exception as e:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": str(e)}
        )

class FitRecommendationRequest(BaseModel):
    product_url: str
    user_profile: UserProfile
    category: Optional[str] = None
    custom_size_chart_text: Optional[str] = None

def handle_fit_recommendation(request_data: FitRecommendationRequest):
    url = request_data.product_url.strip()
    if not url or not p_extractor.is_safe_url(url):
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Invalid, unsupported, or unsafe product URL provided."}
        )

    try:
        # Step 1: Extract Product Metadata & Size Chart
        extraction_res = p_extractor.extract_product(url)
        if not extraction_res.get("success"):
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": extraction_res.get("message") or "Could not extract product from URL."}
            )

        size_chart = extraction_res.get("size_chart", {})

        # Optional: Override with custom size chart text if provided by user
        if request_data.custom_size_chart_text and request_data.custom_size_chart_text.strip():
            custom_chart = size_chart_extractor.extract_from_text(request_data.custom_size_chart_text.strip())
            if custom_chart and custom_chart.get("is_available"):
                size_chart = custom_chart

        product_name = extraction_res.get("name")
        req_cat = (request_data.category or "").strip().lower()
        garment_category = req_cat if req_cat else garment_processor.infer_garment_category(product_name)

        # Step 2: Deterministic Fit Recommendation Calculation
        recommendation = fittwin_calculator.calculate_fit(
            user_profile=request_data.user_profile,
            size_chart=size_chart,
            garment_category=garment_category
        )

        diag = size_chart.get("diagnostics", {})
        all_warnings = list(recommendation.data_quality_warnings)
        if diag.get("unsupported_headers"):
            unsupported_str = ", ".join(diag["unsupported_headers"])
            all_warnings.append(f"Header columns not recognized for body matching: {unsupported_str}.")

        res_dict = {
            "success": True,
            "product_name": product_name,
            "recommended_size": recommendation.recommended_size,
            "confidence": recommendation.confidence_score,
            "confidence_score": recommendation.confidence_score,
            "confidence_level": recommendation.confidence_level,
            "is_chart_available": recommendation.is_chart_available,
            "confidence_reason": recommendation.confidence_reason,
            "confidence_breakdown": recommendation.confidence_breakdown,
            "fit_status": recommendation.fit_status,
            "preferred_fit_applied": recommendation.preferred_fit_applied,
            "compared_dimensions_count": recommendation.compared_dimensions_count,
            "compared_dimensions": recommendation.compared_dimensions,
            "ignored_dimensions": recommendation.ignored_dimensions,
            "dimension_results": {k: v.dict() for k, v in recommendation.dimension_results.items()},
            "size_scores": recommendation.size_scores,
            "explanation_bullets": recommendation.explanation_bullets,
            "alternative_size": recommendation.alternative_size,
            "alternative_reason": recommendation.alternative_reason,
            "conflict_warning": recommendation.conflict_warning,
            "out_of_range_details": recommendation.out_of_range_details,
            "explanation": recommendation.reason,
            "reason": recommendation.reason,
            "warnings": all_warnings,
            "diagnostics": diag,
            "data_quality": {
                "is_chart_available": recommendation.is_chart_available,
                "original_unit": size_chart.get("original_unit", "unknown"),
                "normalized_unit": size_chart.get("normalized_unit", "unknown"),
                "source": extraction_res.get("source", "unknown"),
                "diagnostics": diag
            }
        }
        return JSONResponse(status_code=200, content=res_dict)
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"[FitTwin Recommendation Error]: {e}\n{tb}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": f"FitTwin calculation error: {str(e)}"}
        )

@app.post("/api/fittwin/recommend")
def fittwin_recommend_endpoint(request_data: FitRecommendationRequest):
    return handle_fit_recommendation(request_data)

@app.post("/api/recommend-size")
def api_recommend_size_endpoint(request_data: FitRecommendationRequest):
    return handle_fit_recommendation(request_data)

@app.post("/api/return-guard/evaluate", response_model=ReturnGuardOutput)
def handle_return_guard_evaluation(input_data: ReturnGuardInput):
    """
    Evaluates return risk deterministically consuming FitTwin output, Product Info, Reviews Data, and User Preferences.
    """
    try:
        output = return_guard_service.evaluate_return_risk(input_data)
        return output
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"[ReturnGuard Evaluation Error]: {e}\n{tb}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": f"ReturnGuard evaluation failed: {str(e)}"}
        )

@app.post("/recommend-size")
def recommend_size_endpoint(request_data: FitRecommendationRequest):
    return handle_fit_recommendation(request_data)

class ExtractAndProcessRequest(BaseModel):
    product_url: Optional[str] = None
    url: Optional[str] = None
    category: Optional[str] = None

# 3. Phase 3 Part 1 Garment Processing Endpoint
def handle_process_garment(request_data: ProcessGarmentRequest, req: Request):
    image_url = request_data.image_url.strip() if request_data.image_url else ""
    
    if not image_url:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "image_url cannot be empty."}
        )

    if not p_extractor.is_safe_url(image_url):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Invalid, unsupported, or unsafe image URL provided."}
        )

    result = garment_processor.process_garment(image_url, product_name=request_data.product_name, garment_category=request_data.category)

    if not result.get("success"):
        error_msg = result.get("error", "Unknown garment processing failure.")
        status_code = 400 if ("download" in error_msg.lower() or "image" in error_msg.lower() or "connect" in error_msg.lower()) else 500
        return JSONResponse(
            status_code=status_code,
            content={"success": False, "message": error_msg}
        )

    filename = result.get("filename")
    base_url = str(req.base_url).rstrip("/")
    processed_image_url = f"{base_url}/processed_garments/{filename}"

    return JSONResponse(
        status_code=200,
        content={
            "success": True,
            "original_image": image_url,
            "processed_image": processed_image_url,
            "processing_method": result.get("processing_method", "rembg"),
            "garment_category": result.get("garment_category", "upper clothing"),
            "warning": result.get("warning"),
            "width": result.get("canvas_size", (768, 1024))[0],
            "height": result.get("canvas_size", (768, 1024))[1]
        }
    )

@app.post("/process-garment")
def process_garment_endpoint(request_data: ProcessGarmentRequest, req: Request):
    return handle_process_garment(request_data, req)

@app.post("/api/process-garment")
def api_process_garment_endpoint(request_data: ProcessGarmentRequest, req: Request):
    return handle_process_garment(request_data, req)

# 4. Phase 3 Integrated Pipeline Endpoint (Phase 2 -> Phase 3 Transfer)
def handle_extract_and_process(request_data: ExtractAndProcessRequest, req: Request):
    target_url = (request_data.product_url or request_data.url or "").strip()

    if not target_url:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Product URL cannot be empty."}
        )

    if not p_extractor.is_safe_url(target_url):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Invalid, unsupported, or unsafe product URL provided."}
        )

    # Step 1: Phase 2 Extraction
    extraction_result = p_extractor.extract_product(target_url)

    if not extraction_result.get("success"):
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "message": extraction_result.get("message") or "Phase 2 product extraction failed."
            }
        )

    product_name = extraction_result.get("name")
    extracted_image_url = extraction_result.get("image")
    source = extraction_result.get("source")

    if not extracted_image_url:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "message": "Phase 2 extraction succeeded but returned no valid product image URL."
            }
        )

    # Step 2: Phase 3 Garment Processing using extracted image URL & product_name & category
    processing_result = garment_processor.process_garment(extracted_image_url, product_name=product_name, garment_category=request_data.category)

    if not processing_result.get("success"):
        error_msg = processing_result.get("error", "Unknown garment processing failure.")
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "product_name": product_name,
                "extracted_image_url": extracted_image_url,
                "message": f"Garment processing failed: {error_msg}"
            }
        )

    filename = processing_result.get("filename")
    base_url = str(req.base_url).rstrip("/")
    processed_image_url = f"{base_url}/processed_garments/{filename}"

    return JSONResponse(
        status_code=200,
        content={
            "success": True,
            "product_name": product_name,
            "extracted_image_url": extracted_image_url,
            "processed_image_url": processed_image_url,
            "processing_method": processing_result.get("processing_method", "rembg"),
            "garment_category": processing_result.get("garment_category", "upper clothing"),
            "warning": processing_result.get("warning"),
            "width": processing_result.get("canvas_size", (768, 1024))[0],
            "height": processing_result.get("canvas_size", (768, 1024))[1],
            "filename": filename,
            "source": source,
            "size_chart": extraction_result.get("size_chart")
        }
    )

@app.post("/api/extract-and-process")
def extract_and_process_endpoint(request_data: ExtractAndProcessRequest, req: Request):
    return handle_extract_and_process(request_data, req)

@app.post("/extract-and-process")
def extract_and_process_endpoint_alt(request_data: ExtractAndProcessRequest, req: Request):
    return handle_extract_and_process(request_data, req)

# 5. Phase 4 Person Preprocessing Endpoint
async def handle_process_person(image: UploadFile, req: Request):
    if not image or not image.filename:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Image file is missing."}
        )

    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    file_ext = os.path.splitext(image.filename.lower())[1]
    if file_ext not in allowed_extensions:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": f"Unsupported file format '{file_ext}'. Allowed formats: JPG, JPEG, PNG, WEBP."}
        )

    try:
        content = await image.read()
        result = person_processor.process_person(content)

        if not result.get("success"):
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": result.get("error") or "Person preprocessing failed.",
                    "persons_detected": result.get("persons_detected", 0)
                }
            )

        filename = result.get("filename")
        base_url = str(req.base_url).rstrip("/")
        processed_image_url = f"{base_url}/processed_persons/{filename}"

        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "processed_image": processed_image_url,
                "processed_image_url": processed_image_url,
                "processed_image_path": result.get("processed_image_path"),
                "width": result.get("width", 768),
                "height": result.get("height", 1024),
                "persons_detected": result.get("persons_detected", 1),
                "filename": filename
            }
        )
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": f"Server error during person preprocessing: {str(e)}"}
        )

@app.post("/process-person")
async def process_person_endpoint(req: Request, image: UploadFile = File(...)):
    return await handle_process_person(image, req)

@app.post("/api/process-person")
async def api_process_person_endpoint(req: Request, image: UploadFile = File(...)):
    return await handle_process_person(image, req)

class VirtualTryOnRequest(BaseModel):
    person_image_path: Optional[str] = None
    person_image_url: Optional[str] = None
    person_image: Optional[str] = None
    person_path: Optional[str] = None
    person_url: Optional[str] = None

    garment_image_path: Optional[str] = None
    garment_image_url: Optional[str] = None
    garment_image: Optional[str] = None
    garment_path: Optional[str] = None
    garment_url: Optional[str] = None

    garment_category: Optional[str] = "upper_body"
    garment_description: Optional[str] = None

import urllib.request

# Helper to resolve image path from URL or relative path, downloading remote URLs if needed
def resolve_local_image_path(path_or_url: Optional[str]) -> Optional[str]:
    if not path_or_url:
        return None
    p = path_or_url.strip()
    
    # 1. Direct absolute path
    if os.path.isabs(p) and os.path.exists(p):
        return p
    
    # 2. Check relative to BASE_DIR
    rel_p = os.path.join(BASE_DIR, p.lstrip("/").replace("/", os.sep))
    if os.path.exists(rel_p):
        return rel_p

    # 3. Check filename directly in processed_persons, processed_garments, temp_uploads
    filename = os.path.basename(p.split("?")[0])
    if filename:
        for folder in ["processed_persons", "processed_garments", "temp_uploads"]:
            candidate = os.path.join(BASE_DIR, folder, filename)
            if os.path.exists(candidate):
                return candidate

        # Check static folder
        static_candidate = os.path.join(FRONTEND_DIR, filename)
        if os.path.exists(static_candidate):
            return static_candidate

    # 4. Handle remote HTTP/HTTPS image URLs by downloading to temp_uploads
    if p.startswith("http://") or p.startswith("https://"):
        try:
            url_hash = hashlib.md5(p.encode()).hexdigest()[:10]
            ext = os.path.splitext(p.split("?")[0])[1].lower()
            if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
                ext = ".png"
            downloaded_filename = f"download_{url_hash}{ext}"
            downloaded_path = os.path.join(UPLOAD_DIR, downloaded_filename)

            if not os.path.exists(downloaded_path):
                req = urllib.request.Request(
                    p, 
                    headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
                )
                with urllib.request.urlopen(req, timeout=15) as response, open(downloaded_path, 'wb') as out_file:
                    shutil.copyfileobj(response, out_file)
            
            if os.path.exists(downloaded_path) and os.path.getsize(downloaded_path) > 0:
                return downloaded_path
        except Exception as e:
            print(f"[URL Download Error]: {e} for URL '{p}'")

    return None

# 6. Phase 5 Virtual Try-On Generation Endpoint
def handle_virtual_tryon(data: VirtualTryOnRequest, req: Request):
    try:
        person_raw = (
            data.person_image_path or 
            data.person_image_url or 
            data.person_image or 
            data.person_path or 
            data.person_url
        )
        garment_raw = (
            data.garment_image_path or 
            data.garment_image_url or 
            data.garment_image or 
            data.garment_path or 
            data.garment_url
        )

        person_path = resolve_local_image_path(person_raw)
        garment_path = resolve_local_image_path(garment_raw)

        if not person_path:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False, 
                    "error": f"Valid person image path or URL is required. Received input: '{person_raw}'"
                }
            )

        if not garment_path:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False, 
                    "error": f"Valid garment image path or URL is required. Received input: '{garment_raw}'"
                }
            )

        result = virtual_tryon.generate_tryon(
            person_image_path=person_path,
            garment_image_path=garment_path,
            garment_category=data.garment_category or "upper_body",
            garment_description=data.garment_description
        )

        if not result.get("success"):
            err_detail = result.get("error") or "Virtual Try-On generation failed."
            print(f"[Virtual Try-On Endpoint Error]: {err_detail}")
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "error": err_detail
                }
            )

        filename = result.get("filename")
        base_url = str(req.base_url).rstrip("/")
        generated_image_url = f"{base_url}/generated_tryons/{filename}"

        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "generated_image": generated_image_url,
                "generated_image_url": generated_image_url,
                "processed_image_path": result.get("processed_image_path"),
                "model": result.get("model", "IDM-VTON"),
                "garment_category": result.get("garment_category", "upper_body"),
                "filename": filename
            }
        )
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"[Virtual Try-On Route Exception]: {e}\n{tb}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": f"Server exception during Virtual Try-On: {str(e)}"}
        )

@app.post("/virtual-tryon")
def virtual_tryon_endpoint(data: VirtualTryOnRequest, req: Request):
    return handle_virtual_tryon(data, req)

@app.post("/api/virtual-tryon")
def api_virtual_tryon_endpoint(data: VirtualTryOnRequest, req: Request):
    return handle_virtual_tryon(data, req)

# 4. Local Mock Store Pages for Automated/Manual Testing
@app.get("/mock-store/product-og", response_class=HTMLResponse)
async def mock_product_og():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mock Open Graph Page</title>
        <meta property="og:title" content="Classic Knit Sweater" />
        <meta property="og:image" content="/static/test_image.jpg" />
        <meta property="og:description" content="A warm classic knit sweater mock product." />
    </head>
    <body>
        <h1>Classic Knit Sweater Page</h1>
        <p>Testing metadata extraction via Open Graph tags.</p>
    </body>
    </html>
    """

@app.get("/mock-store/product-jsonld", response_class=HTMLResponse)
async def mock_product_jsonld():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mock JSON-LD Page</title>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org/",
          "@type": "Product",
          "name": "Vintage Denim Jeans",
          "image": [
            "/static/test_image.jpg"
          ],
          "description": "High-quality vintage denim jeans."
        }
        </script>
    </head>
    <body>
        <h1>Vintage Denim Jeans Page</h1>
        <p>Testing metadata extraction via Schema.org JSON-LD.</p>
    </body>
    </html>
    """

@app.get("/mock-store/product-custom", response_class=HTMLResponse)
async def mock_product_custom():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mock Custom Selector Page</title>
    </head>
    <body>
        <div class="product-container">
            <h1 id="mock-product-title">Retro Cotton Hoodie</h1>
            <img id="mock-product-image" src="/static/test_image.jpg" alt="Product image" />
            <p>Testing fallback custom id/class selector parsing rules.</p>
        </div>
    </body>
    </html>
    """

@app.get("/mock-store/product-sizechart", response_class=HTMLResponse)
async def mock_product_sizechart():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mock Size Chart Page</title>
    </head>
    <body>
        <div class="product-container">
            <h1 id="mock-product-title">Tailored Oxford Shirt</h1>
            <img id="mock-product-image" src="/static/test_image.jpg" alt="Product image" />
            <div id="size-guide">
                <h2>Size Guide (in inches)</h2>
                <table class="size-table">
                    <thead>
                        <tr>
                            <th>Size</th>
                            <th>Chest (in)</th>
                            <th>Waist (in)</th>
                            <th>Shoulder (in)</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr><td>S</td><td>34-36</td><td>28-30</td><td>16.5</td></tr>
                        <tr><td>M</td><td>38-40</td><td>32-34</td><td>17.5</td></tr>
                        <tr><td>L</td><td>42-44</td><td>36-38</td><td>18.5</td></tr>
                    </tbody>
                </table>
            </div>
        </div>
    </body>
    </html>
    """

if __name__ == "__main__":
    import uvicorn
    import sys
    sys.path.append(BASE_DIR)
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
