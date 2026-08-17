import os
import shutil
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from services.product_extractor import p_extractor
from services.garment_processor import garment_processor

app = FastAPI(title="AI Virtual Try-On Assistant Backend")

# Enable CORS for frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For development, allow all origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Directory to save temporary uploads and processed garments
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "temp_uploads")
PROCESSED_DIR = os.path.join(BASE_DIR, "processed_garments")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)

# Mount static directories for frontend resources and processed garments
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")
if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

app.mount("/processed_garments", StaticFiles(directory=PROCESSED_DIR), name="processed_garments")

class ExtractProductRequest(BaseModel):
    url: str

class ProcessGarmentRequest(BaseModel):
    image_url: str
    product_name: Optional[str] = None

# 1. Existing Phase 1 Try-On Endpoint
@app.post("/api/tryon")
async def tryon_endpoint(
    product_url: str = Form(...),
    image: UploadFile = File(...)
):
    if not product_url.strip():
        raise HTTPException(status_code=400, detail="Product URL cannot be empty.")
    
    if not image or not image.filename:
        raise HTTPException(status_code=400, detail="Image file is missing.")
    
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    file_ext = os.path.splitext(image.filename.lower())[1]
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400, 
            detail=f"Unsupported file format '{file_ext}'. Allowed formats: JPG, JPEG, PNG, WEBP."
        )

    try:
        safe_filename = f"user_{image.filename}"
        file_path = os.path.join(UPLOAD_DIR, safe_filename)
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
            
        return JSONResponse(
            status_code=200,
            content={
                "status": "success",
                "message": "Product URL and image received successfully.",
                "data": {
                    "product_url": product_url,
                    "saved_filename": safe_filename,
                    "content_type": image.content_type
                }
            }
        )
    except Exception as e:
        print(f"Error handling request: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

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
                    "source": result.get("source")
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

class ExtractAndProcessRequest(BaseModel):
    product_url: Optional[str] = None
    url: Optional[str] = None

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

    result = garment_processor.process_garment(image_url, product_name=request_data.product_name)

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

    # Step 2: Phase 3 Garment Processing using extracted image URL & product_name
    processing_result = garment_processor.process_garment(extracted_image_url, product_name=product_name)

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
            "source": source
        }
    )

@app.post("/api/extract-and-process")
def extract_and_process_endpoint(request_data: ExtractAndProcessRequest, req: Request):
    return handle_extract_and_process(request_data, req)

@app.post("/extract-and-process")
def extract_and_process_endpoint_alt(request_data: ExtractAndProcessRequest, req: Request):
    return handle_extract_and_process(request_data, req)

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

if __name__ == "__main__":
    import uvicorn
    import sys
    sys.path.append(BASE_DIR)
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
