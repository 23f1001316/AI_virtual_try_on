document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const form = document.getElementById('tryon-form');
    const productUrlInput = document.getElementById('product-url');
    const extractBtn = document.getElementById('extract-btn');
    const extractBtnText = extractBtn.querySelector('.extract-btn-text');
    const extractSpinner = document.getElementById('extract-spinner');
    
    const imageUploadInput = document.getElementById('image-upload');
    const uploadZone = document.getElementById('upload-zone');
    
    // Preview Elements
    const previewsSection = document.getElementById('previews-section');
    
    // 1. User Photo Column
    const userPreviewBox = document.getElementById('user-preview-box');
    const userImagePreview = document.getElementById('user-image-preview');
    const removeUserImgBtn = document.getElementById('remove-user-img');
    const userPlaceholder = userPreviewBox.querySelector('.no-preview-placeholder');
    
    // 2. Original Product Column
    const productPreviewBox = document.getElementById('product-preview-box');
    const productImagePreview = document.getElementById('product-image-preview');
    const productInfoOverlay = document.getElementById('product-info-overlay');
    const productSourceTag = document.getElementById('product-source-tag');
    const productTitleText = document.getElementById('product-title-text');
    const productPlaceholder = document.getElementById('product-placeholder');

    // 3. Processed Garment Column
    const processedPreviewBox = document.getElementById('processed-preview-box');
    const processedPlaceholder = document.getElementById('processed-placeholder');
    const processedPlaceholderText = document.getElementById('processed-placeholder-text');
    const processedSpinner = document.getElementById('processed-spinner');
    const processedImagePreview = document.getElementById('processed-image-preview');
    const processedInfoOverlay = document.getElementById('processed-info-overlay');
    const processedCategoryTag = document.getElementById('processed-category-tag');
    const processedMethodTag = document.getElementById('processed-method-tag');

    const submitBtn = document.getElementById('submit-btn');
    const btnText = submitBtn.querySelector('.btn-text');
    const btnSpinner = document.getElementById('btn-spinner');
    
    const urlError = document.getElementById('url-error');
    const imageError = document.getElementById('image-error');
    
    const statusCard = document.getElementById('status-card');
    const statusTitle = document.getElementById('status-title');
    const statusMessage = document.getElementById('status-message');
    const statusIconWrapper = document.getElementById('status-icon-wrapper');

    // State Variables
    let selectedFile = null;
    let extractedProduct = null; // { name, image, source }
    let processedGarment = null; // { processed_image_url, width, height, filename }
    
    const BASE_API_URL = window.location.origin.includes('http') ? window.location.origin : 'http://127.0.0.1:8000';

    // Helpers to format Category and Processing Method strings
    function formatGarmentCategory(category) {
        if (!category) return 'Upper Clothing';
        const map = {
            't-shirt': 'T-Shirt',
            'shirt': 'Shirt',
            'dress': 'Dress',
            'jacket': 'Jacket',
            'hoodie': 'Hoodie',
            'pants': 'Pants',
            'upper clothing': 'Upper Clothing'
        };
        return map[category.toLowerCase()] || (category.charAt(0).toUpperCase() + category.slice(1));
    }

    function formatProcessingMethod(method) {
        if (method === 'grounded_sam2') {
            return 'Grounded SAM 2';
        }
        return 'Background Removal';
    }

    // Helper: Update Previews Container Visibility
    function updatePreviewsContainer() {
        if (selectedFile || extractedProduct || processedGarment) {
            previewsSection.style.display = 'grid';
        } else {
            previewsSection.style.display = 'none';
        }
    }

    // 1. URL Extract & Process Action
    extractBtn.addEventListener('click', async () => {
        const urlValue = productUrlInput.value.trim();
        hideStatus();
        
        if (!urlValue) {
            showError(productUrlInput, urlError, "Product URL is required for extraction.");
            return;
        }
        clearError(productUrlInput, urlError);

        // Set Loading States
        setExtractLoading(true);
        setProcessedLoading(true);
        clearProductPreview();
        clearProcessedPreview();
        updatePreviewsContainer();

        try {
            showStatus('info', 'Extracting & Processing Garment...', 'Extracting product metadata and segmenting garment image...');

            // Combined Phase 2 Extraction + Phase 3 Garment Processing Endpoint
            const response = await fetch(`${BASE_API_URL}/api/extract-and-process`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ product_url: urlValue })
            });

            const result = await response.json();

            if (response.ok && result.success) {
                // Render Column 2: ORIGINAL PRODUCT
                extractedProduct = {
                    name: result.product_name,
                    image: result.extracted_image_url,
                    source: result.source || 'product'
                };
                productPlaceholder.style.display = 'none';
                productImagePreview.src = result.extracted_image_url;
                productImagePreview.style.display = 'block';
                productSourceTag.textContent = result.source || 'product';
                productTitleText.textContent = result.product_name || 'Extracted Product';
                productInfoOverlay.style.display = 'flex';

                // Render Column 3: PROCESSED GARMENT
                processedGarment = result;
                processedPlaceholder.style.display = 'none';
                processedImagePreview.src = result.processed_image_url;
                processedImagePreview.style.display = 'block';

                // Display Category and Processing Method text labels
                const catLabel = formatGarmentCategory(result.garment_category);
                const methodLabel = formatProcessingMethod(result.processing_method);

                processedCategoryTag.textContent = `Garment: ${catLabel}`;
                processedMethodTag.textContent = `Processing Method: ${methodLabel}`;
                processedInfoOverlay.style.display = 'flex';

                let statusMsg = `Product "${result.product_name || 'Item'}" extracted and garment processed via ${methodLabel}.`;
                if (result.warning) {
                    statusMsg += ` Note: ${result.warning}`;
                }

                showStatus('success', 'Garment Processed Successfully', statusMsg);
            } else {
                const errorMsg = result.message || result.error || 'Garment extraction or processing failed.';
                showStatus('error', 'Processing Failed', errorMsg);
                setProcessedPlaceholderText('Processing Failed');
            }

        } catch (error) {
            console.error('Pipeline error:', error);
            showStatus('error', 'Connection Error', 'Could not reach the backend service. Ensure backend server is running.');
            setProcessedPlaceholderText('Processing Failed');
        } finally {
            setExtractLoading(false);
            setProcessedLoading(false);
            updatePreviewsContainer();
        }
    });

    // Control Extraction Button Loading State
    function setExtractLoading(isLoading) {
        if (isLoading) {
            extractBtn.disabled = true;
            productUrlInput.disabled = true;
            extractBtnText.style.display = 'none';
            extractSpinner.style.display = 'block';
        } else {
            extractBtn.disabled = false;
            productUrlInput.disabled = false;
            extractBtnText.style.display = 'block';
            extractSpinner.style.display = 'none';
        }
    }

    // Control Processed Garment Loading State
    function setProcessedLoading(isLoading) {
        if (isLoading) {
            processedPlaceholder.style.display = 'flex';
            processedPlaceholderText.textContent = 'Processing garment...';
            processedSpinner.style.display = 'block';
            processedImagePreview.style.display = 'none';
            processedInfoOverlay.style.display = 'none';
        } else {
            processedSpinner.style.display = 'none';
        }
    }

    function setProcessedPlaceholderText(text) {
        processedPlaceholder.style.display = 'flex';
        processedPlaceholderText.textContent = text;
        processedSpinner.style.display = 'none';
        processedImagePreview.style.display = 'none';
        processedInfoOverlay.style.display = 'none';
    }

    // Clear Product & Processed Previews
    function clearProductPreview() {
        extractedProduct = null;
        productImagePreview.style.display = 'none';
        productImagePreview.src = '';
        productInfoOverlay.style.display = 'none';
        productPlaceholder.style.display = 'flex';
    }

    function clearProcessedPreview() {
        processedGarment = null;
        processedImagePreview.style.display = 'none';
        processedImagePreview.src = '';
        processedInfoOverlay.style.display = 'none';
        processedSpinner.style.display = 'none';
        processedPlaceholder.style.display = 'flex';
        processedPlaceholderText.textContent = 'Awaiting processing';
    }

    // 2. Upload Zone Events
    uploadZone.addEventListener('click', (e) => {
        if (e.target.closest('#remove-user-img')) return;
        imageUploadInput.click();
    });

    ['dragenter', 'dragover'].forEach(eventName => {
        uploadZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            uploadZone.classList.add('dragover');
        }, false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
        uploadZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            uploadZone.classList.remove('dragover');
        }, false);
    });

    uploadZone.addEventListener('drop', (e) => {
        const dt = e.dataTransfer;
        const files = dt.files;
        if (files.length > 0) {
            handleFileSelection(files[0]);
        }
    });

    imageUploadInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleFileSelection(e.target.files[0]);
        }
    });

    function handleFileSelection(file) {
        clearError(imageUploadInput, imageError);
        const allowedExtensions = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
        
        if (!allowedExtensions.includes(file.type)) {
            showError(imageUploadInput, imageError, "Only JPG, JPEG, PNG, and WEBP formats are supported.");
            removeFile();
            return;
        }

        selectedFile = file;
        
        const reader = new FileReader();
        reader.onload = (event) => {
            userPlaceholder.style.display = 'none';
            userImagePreview.src = event.target.result;
            userImagePreview.style.display = 'block';
            removeUserImgBtn.style.display = 'flex';
            updatePreviewsContainer();
        };
        reader.readAsDataURL(file);
    }

    removeUserImgBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        removeFile();
    });

    function removeFile() {
        selectedFile = null;
        imageUploadInput.value = '';
        userImagePreview.style.display = 'none';
        userImagePreview.src = '';
        removeUserImgBtn.style.display = 'none';
        userPlaceholder.style.display = 'flex';
        updatePreviewsContainer();
    }

    // Error helper functions
    function showError(inputEl, errorEl, message) {
        inputEl.closest('.form-group').classList.add('has-error');
        errorEl.textContent = message;
        errorEl.style.display = 'flex';
    }

    function clearError(inputEl, errorEl) {
        inputEl.closest('.form-group').classList.remove('has-error');
        errorEl.style.display = 'none';
    }

    productUrlInput.addEventListener('input', () => {
        if (productUrlInput.value.trim()) {
            clearError(productUrlInput, urlError);
        }
    });

    // 7. Try It On Form Submission (Phase 1 & End-to-End Submit)
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        let isValid = true;
        hideStatus();

        const urlValue = productUrlInput.value.trim();
        if (!urlValue) {
            showError(productUrlInput, urlError, "Product URL is required.");
            isValid = false;
        } else {
            clearError(productUrlInput, urlError);
        }

        if (!selectedFile) {
            showError(imageUploadInput, imageError, "Please upload your photo to proceed.");
            isValid = false;
        } else {
            clearError(imageUploadInput, imageError);
        }

        if (!isValid) return;

        // Auto trigger extraction/processing if not extracted yet
        if (!extractedProduct || !processedGarment) {
            extractBtn.click();
            return;
        }

        // Start Loading State
        setLoading(true);

        const formData = new FormData();
        formData.append('product_url', urlValue);
        formData.append('image', selectedFile);

        try {
            const response = await fetch(`${BASE_API_URL}/api/tryon`, {
                method: 'POST',
                body: formData
            });

            const result = await response.json();

            if (response.ok) {
                showStatus('success', 'Inputs Ready for Virtual Try-On', `User photo "${selectedFile.name}" and processed garment "${processedGarment.filename}" are ready for AI Virtual Try-On.`);
            } else {
                showStatus('error', 'Request Failed', result.detail || 'The server rejected the inputs.');
            }
        } catch (error) {
            console.error('Tryon error:', error);
            showStatus('error', 'Connection Error', 'Could not connect to backend server.');
        } finally {
            setLoading(false);
        }
    });

    function setLoading(isLoading) {
        if (isLoading) {
            submitBtn.disabled = true;
            productUrlInput.disabled = true;
            extractBtn.disabled = true;
            removeUserImgBtn.style.display = 'none';
            btnText.style.display = 'none';
            btnSpinner.style.display = 'block';
        } else {
            submitBtn.disabled = false;
            productUrlInput.disabled = false;
            extractBtn.disabled = false;
            if (selectedFile) removeUserImgBtn.style.display = 'flex';
            btnText.style.display = 'block';
            btnSpinner.style.display = 'none';
        }
    }

    function showStatus(type, title, message) {
        statusCard.className = `status-card ${type}`;
        statusTitle.textContent = title;
        statusMessage.textContent = message;
        
        if (type === 'success') {
            statusIconWrapper.innerHTML = '<i class="fa-solid fa-circle-check"></i>';
        } else if (type === 'info') {
            statusIconWrapper.innerHTML = '<i class="fa-solid fa-spinner spin"></i>';
        } else {
            statusIconWrapper.innerHTML = '<i class="fa-solid fa-circle-exclamation"></i>';
        }
        
        statusCard.style.display = 'flex';
        statusCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }

    function hideStatus() {
        statusCard.style.display = 'none';
    }
});
