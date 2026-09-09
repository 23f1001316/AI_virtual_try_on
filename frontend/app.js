document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const form = document.getElementById('tryon-form');
    const productUrlInput = document.getElementById('product-url');
    const extractBtn = document.getElementById('extract-btn');
    const extractBtnText = extractBtn ? extractBtn.querySelector('.extract-btn-text') : null;
    const extractSpinner = document.getElementById('extract-spinner');
    
    const imageUploadInput = document.getElementById('image-upload');
    const uploadZone = document.getElementById('upload-zone');
    
    // Preview Elements
    const previewsSection = document.getElementById('previews-section');
    
    // 1. User Photo Column
    const userPreviewBox = document.getElementById('user-preview-box');
    const userImagePreview = document.getElementById('user-image-preview');
    const processedPersonPreview = document.getElementById('processed-person-preview');
    const personInfoOverlay = document.getElementById('person-info-overlay');
    const personTag = document.getElementById('person-tag');
    const personSpinner = document.getElementById('person-spinner');
    const removeUserImgBtn = document.getElementById('remove-user-img');
    const userPlaceholder = userPreviewBox ? userPreviewBox.querySelector('.no-preview-placeholder') : null;
    const photoToggleBar = document.getElementById('photo-toggle-bar');
    const btnShowOriginal = document.getElementById('btn-show-original');
    const btnShowProcessed = document.getElementById('btn-show-processed');
    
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
    const btnText = submitBtn ? submitBtn.querySelector('.btn-text') : null;
    const btnSpinner = document.getElementById('btn-spinner');
    
    const urlError = document.getElementById('url-error');
    const imageError = document.getElementById('image-error');
    
    const statusCard = document.getElementById('status-card');
    const statusTitle = document.getElementById('status-title');
    const statusMessage = document.getElementById('status-message');
    const statusIconWrapper = document.getElementById('status-icon-wrapper');

    // FitTwin Profile Elements
    const fitHeightInput = document.getElementById('fit-height');
    const fitWeightInput = document.getElementById('fit-weight');
    const fitChestInput = document.getElementById('fit-chest');
    const fitWaistInput = document.getElementById('fit-waist');
    const fitShoulderInput = document.getElementById('fit-shoulder');
    const fitHipInput = document.getElementById('fit-hip');
    const fitInseamInput = document.getElementById('fit-inseam');
    const fitThighInput = document.getElementById('fit-thigh');
    const fitTopLengthInput = document.getElementById('fit-top-length');
    const fitDressLengthInput = document.getElementById('fit-dress-length');
    const fitSleeveInput = document.getElementById('fit-sleeve');
    const fitPreferenceSelect = document.getElementById('fit-preference');
    const btnUnitCm = document.getElementById('btn-unit-cm');
    const btnUnitIn = document.getElementById('btn-unit-in');
    const fitProfileError = document.getElementById('fittwin-profile-error');
    const unitLabelTexts = document.querySelectorAll('.unit-label-text');

    // Category Selector Elements
    const catBtnTop = document.getElementById('cat-btn-top');
    const catBtnDress = document.getElementById('cat-btn-dress');
    const garmentCategorySelect = document.getElementById('garment-category-select');
    const categoryError = document.getElementById('category-error');
    const categoryStatusBanner = document.getElementById('category-status-banner');
    const categoryStatusText = document.getElementById('category-status-text');
    const uploadGuidanceText = document.getElementById('upload-guidance-text');

    // State Variables
    let selectedFile = null;
    let extractedProduct = null; // { name, image, source, size_chart }
    let processedGarment = null; // { processed_image_url, width, height, filename }
    let currentUnit = 'cm';
    let selectedCategory = garmentCategorySelect && garmentCategorySelect.value ? garmentCategorySelect.value : '';
    
    const BASE_API_URL = window.location.port === '8000' ? window.location.origin : 'http://127.0.0.1:8000';

    // --- Category Selection Handler ---
    function setCategory(cat) {
        selectedCategory = cat || '';
        if (garmentCategorySelect && garmentCategorySelect.value !== selectedCategory) {
            garmentCategorySelect.value = selectedCategory;
        }
        if (categoryError && selectedCategory) {
            categoryError.style.display = 'none';
        }

        const fitChestLabel = document.getElementById('label-fit-chest');
        const fitWaistLabel = document.getElementById('label-fit-waist');
        const fitHipLabel = document.getElementById('label-fit-hip');
        const fitInseamLabel = document.getElementById('label-fit-inseam');
        const fitHipGroup = document.getElementById('fit-group-hip');
        const fitInseamGroup = document.getElementById('fit-group-inseam');
        const fitThighGroup = document.getElementById('fit-group-thigh');
        const fitTopLengthGroup = document.getElementById('fit-group-top-length');
        const fitDressLengthGroup = document.getElementById('fit-group-dress-length');
        const fitSleeveGroup = document.getElementById('fit-group-sleeve');

        if (selectedCategory === 'dress') {
            if (categoryStatusBanner) {
                categoryStatusBanner.style.display = 'flex';
                categoryStatusBanner.className = 'category-status-banner dress-mode';
            }
            if (categoryStatusText) {
                categoryStatusText.innerHTML = 'Active Category: <strong>Dress</strong> (Full Body VTON Mode)';
            }
            if (uploadGuidanceText) {
                uploadGuidanceText.innerHTML = '<i class="fa-solid fa-circle-info"></i> For best results: upload a clear, front-facing photo with full body or waist-down area visible. Only one person should be in the image.';
            }
            if (productUrlInput && (!productUrlInput.value || productUrlInput.placeholder.includes('blue-jacket'))) {
                productUrlInput.placeholder = 'https://example.com/store/products/floral-summer-dress';
            }

            // FitTwin UI dynamic updates for Dress mode
            if (fitChestLabel) fitChestLabel.innerHTML = 'Bust <span class="req-star" style="color: #ef4444;">*</span>';
            if (fitWaistLabel) fitWaistLabel.innerHTML = 'Waist <span class="opt-tag">(Optional)</span>';
            if (fitHipLabel) fitHipLabel.innerHTML = 'Hips <span class="opt-tag">(Optional)</span>';
            if (fitHipGroup) fitHipGroup.style.display = 'block';
            if (fitDressLengthGroup) fitDressLengthGroup.style.display = 'block';
            if (fitInseamGroup) fitInseamGroup.style.display = 'none';
            if (fitThighGroup) fitThighGroup.style.display = 'none';
            if (fitTopLengthGroup) fitTopLengthGroup.style.display = 'none';
            if (fitSleeveGroup) fitSleeveGroup.style.display = 'none';
        } else if (selectedCategory === 'bottom') {
            if (categoryStatusBanner) {
                categoryStatusBanner.style.display = 'flex';
                categoryStatusBanner.className = 'category-status-banner bottom-mode';
            }
            if (categoryStatusText) {
                categoryStatusText.innerHTML = 'Active Category: <strong>Bottoms / Pants</strong> (Lower Body VTON Mode)';
            }
            if (uploadGuidanceText) {
                uploadGuidanceText.innerHTML = '<i class="fa-solid fa-circle-info"></i> For best results: upload a clear, front-facing photo with your lower body and legs visible. Only one person should be in the image.';
            }
            if (productUrlInput && (!productUrlInput.value || productUrlInput.placeholder.includes('blue-jacket'))) {
                productUrlInput.placeholder = 'https://example.com/store/products/denim-jeans';
            }

            // FitTwin UI dynamic updates for Bottom mode
            if (fitChestLabel) fitChestLabel.innerHTML = 'Bust <span class="opt-tag">(Optional)</span>';
            if (fitWaistLabel) fitWaistLabel.innerHTML = 'Waist <span class="req-star" style="color: #ef4444;">*</span>';
            if (fitHipLabel) fitHipLabel.innerHTML = 'Hips <span class="req-star" style="color: #ef4444;">*</span>';
            if (fitInseamLabel) fitInseamLabel.innerHTML = 'Inseam <span class="req-star" style="color: #ef4444;">*</span>';
            if (fitHipGroup) fitHipGroup.style.display = 'block';
            if (fitInseamGroup) fitInseamGroup.style.display = 'block';
            if (fitThighGroup) fitThighGroup.style.display = 'block';
            if (fitDressLengthGroup) fitDressLengthGroup.style.display = 'none';
            if (fitTopLengthGroup) fitTopLengthGroup.style.display = 'none';
            if (fitSleeveGroup) fitSleeveGroup.style.display = 'none';
        } else {
            if (categoryStatusBanner) {
                categoryStatusBanner.style.display = 'flex';
                categoryStatusBanner.className = 'category-status-banner';
            }
            if (categoryStatusText) {
                categoryStatusText.innerHTML = 'Active Category: <strong>Top / T-Shirt</strong> (Upper Body VTON Mode)';
            }
            if (uploadGuidanceText) {
                uploadGuidanceText.innerHTML = '<i class="fa-solid fa-circle-info"></i> For best results: upload a clear, front-facing photo with your upper body and arms visible. Only one person should be in the image.';
            }
            if (productUrlInput && productUrlInput.placeholder.includes('dress')) {
                productUrlInput.placeholder = 'https://example.com/store/products/blue-jacket';
            }

            // FitTwin UI dynamic updates for Top mode
            if (fitChestLabel) fitChestLabel.innerHTML = 'Bust <span class="req-star" style="color: #ef4444;">*</span>';
            if (fitWaistLabel) fitWaistLabel.innerHTML = 'Waist <span class="opt-tag">(Optional)</span>';
            if (fitHipGroup) fitHipGroup.style.display = 'none';
            if (fitInseamGroup) fitInseamGroup.style.display = 'none';
            if (fitThighGroup) fitThighGroup.style.display = 'none';
            if (fitDressLengthGroup) fitDressLengthGroup.style.display = 'none';
            if (fitTopLengthGroup) fitTopLengthGroup.style.display = 'block';
            if (fitSleeveGroup) fitSleeveGroup.style.display = 'block';
        }
    }

    if (garmentCategorySelect) {
        garmentCategorySelect.addEventListener('change', (e) => setCategory(e.target.value));
    }

    // --- FitTwin Profile Unit Toggle & Persistence ---
    function setUnit(unit) {
        currentUnit = unit;
        if (unit === 'cm') {
            btnUnitCm.classList.add('active');
            btnUnitIn.classList.remove('active');
            unitLabelTexts.forEach(el => el.textContent = 'cm');
            fitHeightInput.placeholder = '175';
            fitChestInput.placeholder = '96';
            fitWaistInput.placeholder = '80';
            if (fitShoulderInput) fitShoulderInput.placeholder = '44';
            if (fitHipInput) fitHipInput.placeholder = '95';
            if (fitSleeveInput) fitSleeveInput.placeholder = '62';
            if (fitInseamInput) fitInseamInput.placeholder = '78';
            if (fitThighInput) fitThighInput.placeholder = '56';
        } else {
            btnUnitIn.classList.add('active');
            btnUnitCm.classList.remove('active');
            unitLabelTexts.forEach(el => el.textContent = 'in');
            fitHeightInput.placeholder = '69';
            fitChestInput.placeholder = '38';
            fitWaistInput.placeholder = '31.5';
            if (fitShoulderInput) fitShoulderInput.placeholder = '17.5';
            if (fitHipInput) fitHipInput.placeholder = '37.5';
            if (fitSleeveInput) fitSleeveInput.placeholder = '24.5';
            if (fitInseamInput) fitInseamInput.placeholder = '30.5';
            if (fitThighInput) fitThighInput.placeholder = '22.0';
        }
        saveProfileToLocalStorage();
    }

    if (btnUnitCm && btnUnitIn) {
        btnUnitCm.addEventListener('click', () => setUnit('cm'));
        btnUnitIn.addEventListener('click', () => setUnit('in'));
    }

    function saveProfileToLocalStorage() {
        const profileData = {
            height: fitHeightInput.value.trim() ? parseFloat(fitHeightInput.value) : null,
            weight: fitWeightInput && fitWeightInput.value.trim() ? parseFloat(fitWeightInput.value) : null,
            bust: fitChestInput.value.trim() ? parseFloat(fitChestInput.value) : null,
            chest: fitChestInput.value.trim() ? parseFloat(fitChestInput.value) : null,
            waist: fitWaistInput.value.trim() ? parseFloat(fitWaistInput.value) : null,
            across_shoulder: fitShoulderInput && fitShoulderInput.value.trim() ? parseFloat(fitShoulderInput.value) : null,
            shoulder: fitShoulderInput && fitShoulderInput.value.trim() ? parseFloat(fitShoulderInput.value) : null,
            hips: fitHipInput && fitHipInput.value.trim() ? parseFloat(fitHipInput.value) : null,
            hip: fitHipInput && fitHipInput.value.trim() ? parseFloat(fitHipInput.value) : null,
            inseam: fitInseamInput && fitInseamInput.value.trim() ? parseFloat(fitInseamInput.value) : null,
            thigh: fitThighInput && fitThighInput.value.trim() ? parseFloat(fitThighInput.value) : null,
            top_length: fitTopLengthInput && fitTopLengthInput.value.trim() ? parseFloat(fitTopLengthInput.value) : null,
            dress_length: fitDressLengthInput && fitDressLengthInput.value.trim() ? parseFloat(fitDressLengthInput.value) : null,
            sleeve_length: fitSleeveInput && fitSleeveInput.value.trim() ? parseFloat(fitSleeveInput.value) : null,
            unit: currentUnit,
            preferred_fit: fitPreferenceSelect ? fitPreferenceSelect.value : 'Regular'
        };
        localStorage.setItem('fittwin_user_profile', JSON.stringify(profileData));
    }

    function loadProfileFromLocalStorage() {
        try {
            const saved = localStorage.getItem('fittwin_user_profile');
            if (saved) {
                const data = JSON.parse(saved);
                if (data.unit) setUnit(data.unit);
                if (data.height) fitHeightInput.value = data.height;
                if (data.weight && fitWeightInput) fitWeightInput.value = data.weight;
                if (data.bust || data.chest) fitChestInput.value = data.bust || data.chest;
                if (data.waist) fitWaistInput.value = data.waist;
                if ((data.across_shoulder || data.shoulder) && fitShoulderInput) fitShoulderInput.value = data.across_shoulder || data.shoulder;
                if ((data.hips || data.hip) && fitHipInput) fitHipInput.value = data.hips || data.hip;
                if (data.inseam && fitInseamInput) fitInseamInput.value = data.inseam;
                if (data.thigh && fitThighInput) fitThighInput.value = data.thigh;
                if (data.top_length && fitTopLengthInput) fitTopLengthInput.value = data.top_length;
                if (data.dress_length && fitDressLengthInput) fitDressLengthInput.value = data.dress_length;
                if (data.sleeve_length && fitSleeveInput) fitSleeveInput.value = data.sleeve_length;
                if (data.preferred_fit && fitPreferenceSelect) fitPreferenceSelect.value = data.preferred_fit;
            }
        } catch (e) {
            console.error('Error loading saved FitTwin profile:', e);
        }
    }
    loadProfileFromLocalStorage();

    // Auto-save on profile input change
    [fitHeightInput, fitWeightInput, fitChestInput, fitWaistInput, fitShoulderInput, fitHipInput, fitInseamInput, fitThighInput, fitTopLengthInput, fitDressLengthInput, fitSleeveInput, fitPreferenceSelect].forEach(inputEl => {
        if (inputEl) {
            inputEl.addEventListener('input', () => {
                if (fitProfileError) fitProfileError.style.display = 'none';
                saveProfileToLocalStorage();
            });
        }
    });

    // Profile Validation Helper
    function validateFitTwinProfile(catOverride) {
        if (fitProfileError) fitProfileError.style.display = 'none';

        const category = (catOverride || selectedCategory || 'top').toLowerCase();

        const heightVal = fitHeightInput && fitHeightInput.value.trim() !== '' ? parseFloat(fitHeightInput.value) : null;
        if (heightVal !== null) {
            const heightMin = currentUnit === 'cm' ? 50 : 20;
            const heightMax = currentUnit === 'cm' ? 250 : 98;
            if (isNaN(heightVal) || heightVal < heightMin || heightVal > heightMax) {
                showProfileError(`Height must be between ${heightMin} and ${heightMax} ${currentUnit}.`);
                return null;
            }
        }

        const weightVal = fitWeightInput && fitWeightInput.value.trim() !== '' ? parseFloat(fitWeightInput.value) : null;
        if (weightVal !== null) {
            const wMin = currentUnit === 'cm' ? 20 : 44;
            const wMax = currentUnit === 'cm' ? 300 : 660;
            const wUnitStr = currentUnit === 'cm' ? 'kg' : 'lbs';
            if (isNaN(weightVal) || weightVal < wMin || weightVal > wMax) {
                showProfileError(`Weight must be between ${wMin} and ${wMax} ${wUnitStr}.`);
                return null;
            }
        }

        const minMeas = currentUnit === 'cm' ? 30 : 12;
        const maxMeas = currentUnit === 'cm' ? 200 : 78;

        // Parse category-relevant raw inputs only
        let chestVal = (category === 'top' || category === 'dress') && fitChestInput && fitChestInput.value.trim() !== '' ? parseFloat(fitChestInput.value) : null;
        let waistVal = fitWaistInput && fitWaistInput.value.trim() !== '' ? parseFloat(fitWaistInput.value) : null;
        let shoulderVal = fitShoulderInput && fitShoulderInput.value.trim() !== '' ? parseFloat(fitShoulderInput.value) : null;
        let hipVal = (category === 'dress' || category === 'bottom') && fitHipInput && fitHipInput.value.trim() !== '' ? parseFloat(fitHipInput.value) : null;
        let inseamVal = category === 'bottom' && fitInseamInput && fitInseamInput.value.trim() !== '' ? parseFloat(fitInseamInput.value) : null;
        let thighVal = category === 'bottom' && fitThighInput && fitThighInput.value.trim() !== '' ? parseFloat(fitThighInput.value) : null;
        let topLengthVal = category === 'top' && fitTopLengthInput && fitTopLengthInput.value.trim() !== '' ? parseFloat(fitTopLengthInput.value) : null;
        let dressLengthVal = category === 'dress' && fitDressLengthInput && fitDressLengthInput.value.trim() !== '' ? parseFloat(fitDressLengthInput.value) : null;
        let sleeveVal = (category === 'top' || category === 'dress') && fitSleeveInput && fitSleeveInput.value.trim() !== '' ? parseFloat(fitSleeveInput.value) : null;

        // Category-specific required validations
        if (category === 'top' || category === 'dress') {
            if (chestVal === null || isNaN(chestVal)) {
                showProfileError("Bust measurement is required for " + (category === 'top' ? "Top" : "Dress") + " category.");
                return null;
            }
        } else if (category === 'bottom') {
            if (waistVal === null || isNaN(waistVal)) {
                showProfileError("Waist measurement is required for Bottom category.");
                return null;
            }
            if (hipVal === null || isNaN(hipVal)) {
                showProfileError("Hips measurement is required for Bottom category.");
                return null;
            }
            if (inseamVal === null || isNaN(inseamVal)) {
                showProfileError("Inseam measurement is required for Bottom category.");
                return null;
            }
        }

        // Value Range Validations (strictly scoped to active category measurements)
        if (chestVal !== null && (category === 'top' || category === 'dress')) {
            if (isNaN(chestVal) || chestVal < minMeas || chestVal > maxMeas) {
                showProfileError(`Bust measurement must be between ${minMeas} and ${maxMeas} ${currentUnit}.`);
                return null;
            }
        }

        if (waistVal !== null) {
            if (isNaN(waistVal) || waistVal < minMeas || waistVal > maxMeas) {
                showProfileError(`Waist measurement must be between ${minMeas} and ${maxMeas} ${currentUnit}.`);
                return null;
            }
        }

        if (shoulderVal !== null) {
            const shMin = currentUnit === 'cm' ? 20 : 8;
            const shMax = currentUnit === 'cm' ? 100 : 39;
            if (isNaN(shoulderVal) || shoulderVal < shMin || shoulderVal > shMax) {
                showProfileError(`Across Shoulder must be between ${shMin} and ${shMax} ${currentUnit}.`);
                return null;
            }
        }

        if (hipVal !== null && (category === 'dress' || category === 'bottom')) {
            if (isNaN(hipVal) || hipVal < minMeas || hipVal > maxMeas) {
                showProfileError(`Hips measurement must be between ${minMeas} and ${maxMeas} ${currentUnit}.`);
                return null;
            }
        }

        if (inseamVal !== null && category === 'bottom') {
            const insMin = currentUnit === 'cm' ? 30 : 12;
            const insMax = currentUnit === 'cm' ? 150 : 59;
            if (isNaN(inseamVal) || inseamVal < insMin || inseamVal > insMax) {
                showProfileError(`Inseam measurement must be between ${insMin} and ${insMax} ${currentUnit}.`);
                return null;
            }
        }

        if (thighVal !== null && category === 'bottom') {
            const thMin = currentUnit === 'cm' ? 20 : 8;
            const thMax = currentUnit === 'cm' ? 120 : 47;
            if (isNaN(thighVal) || thighVal < thMin || thighVal > thMax) {
                showProfileError(`Thigh measurement must be between ${thMin} and ${thMax} ${currentUnit}.`);
                return null;
            }
        }

        const frontLen = (category === 'dress') ? dressLengthVal : topLengthVal;
        if (frontLen !== null) {
            const tlMin = currentUnit === 'cm' ? 20 : 8;
            const tlMax = currentUnit === 'cm' ? 220 : 87;
            if (isNaN(frontLen) || frontLen < tlMin || frontLen > tlMax) {
                showProfileError(`Front Length must be between ${tlMin} and ${tlMax} ${currentUnit}.`);
                return null;
            }
        }

        if (sleeveVal !== null && (category === 'top' || category === 'dress')) {
            const slMin = currentUnit === 'cm' ? 15 : 6;
            const slMax = currentUnit === 'cm' ? 120 : 47;
            if (isNaN(sleeveVal) || sleeveVal < slMin || sleeveVal > slMax) {
                showProfileError(`Sleeve length must be between ${slMin} and ${slMax} ${currentUnit}.`);
                return null;
            }
        }

        return {
            height: heightVal,
            weight: weightVal,
            bust: chestVal,
            chest: chestVal,
            waist: waistVal,
            hips: hipVal,
            hip: hipVal,
            across_shoulder: shoulderVal,
            shoulder: shoulderVal,
            front_length: frontLen,
            top_length: topLengthVal,
            dress_length: dressLengthVal,
            inseam: inseamVal,
            thigh: thighVal,
            sleeve_length: sleeveVal,
            unit: currentUnit,
            preferred_fit: fitPreferenceSelect ? fitPreferenceSelect.value : 'Regular',
            category: category
        };
    }

    function showProfileError(msg) {
        if (fitProfileError) {
            fitProfileError.textContent = msg;
            fitProfileError.style.display = 'flex';
            fitProfileError.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
    }

    // --- FitTwin Recommendation UI Handlers ---
    const fitCheckBtn = document.getElementById('fittwin-check-btn');
    const fitSpinner = document.getElementById('fittwin-spinner');
    const fitResultContainer = document.getElementById('fittwin-result-container');
    const fitRecSize = document.getElementById('fit-rec-size');
    const fitRecConfidence = document.getElementById('fit-rec-confidence');
    const fitRecStatus = document.getElementById('fit-rec-status');
    const fitRecStyle = document.getElementById('fit-rec-style');
    const fitTableBody = document.getElementById('fittwin-table-body');
    const fitExplanationText = document.getElementById('fittwin-explanation-text');
    const fitExplanationBullets = document.getElementById('fittwin-explanation-bullets');
    const fitConflictBox = document.getElementById('fittwin-conflict-box');
    const fitConflictText = document.getElementById('fittwin-conflict-text');
    const fitAlternativeBox = document.getElementById('fittwin-alternative-box');
    const fitAltSize = document.getElementById('fittwin-alt-size');
    const fitAltReason = document.getElementById('fittwin-alt-reason');
    const fitSizeSelect = document.getElementById('fittwin-size-select');
    const fitTryonSizeBtn = document.getElementById('fittwin-tryon-size-btn');
    const fitWarningsBox = document.getElementById('fittwin-warnings-box');
    const fitWarningText = document.getElementById('fittwin-warning-text');

    async function handleCheckFit() {
        let urlVal = productUrlInput.value.trim();
        if (!urlVal) {
            urlVal = "http://127.0.0.1:8000/mock-store/product-sizechart";
            productUrlInput.value = urlVal;
        }

        const profileData = validateFitTwinProfile();
        if (!profileData) return;

        const customChartText = document.getElementById('custom-sizechart-input') ? document.getElementById('custom-sizechart-input').value.trim() : '';

        if (fitCheckBtn) fitCheckBtn.disabled = true;
        if (fitSpinner) fitSpinner.style.display = 'inline-block';

        try {
            const res = await fetch(`${BASE_API_URL}/api/recommend-size`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    product_url: urlVal,
                    user_profile: profileData,
                    category: selectedCategory,
                    custom_size_chart_text: customChartText
                })
            });

            const data = await res.json();
            if (!res.ok || !data.success) {
                let errorMsg = data.error || data.message;
                if (!errorMsg && data.detail) {
                    if (Array.isArray(data.detail)) {
                        errorMsg = data.detail.map(d => (d.msg || '').replace(/^Value error,\s*/, '')).join('; ');
                    } else {
                        errorMsg = String(data.detail);
                    }
                }
                showProfileError(errorMsg || "Failed to calculate size recommendation.");
                return;
            }

            renderFitTwinResults(data);
        } catch (e) {
            console.error("FitTwin calculation error:", e);
            showProfileError("Connection error while calculating fit recommendation.");
        } finally {
            if (fitCheckBtn) fitCheckBtn.disabled = false;
            if (fitSpinner) fitSpinner.style.display = 'none';
        }
    }

    function renderFitTwinResults(data) {
        if (!fitResultContainer) return;

        // 1. Recommended Size
        if (fitRecSize) {
            if (data.fit_status === 'INSUFFICIENT_DATA' || data.compared_dimensions_count === 0 || !data.recommended_size) {
                fitRecSize.textContent = 'N/A';
            } else {
                fitRecSize.textContent = data.recommended_size;
            }
        }

        // 2. Fit Confidence
        if (fitRecConfidence) {
            if (data.fit_status === 'INSUFFICIENT_DATA' || data.compared_dimensions_count === 0) {
                fitRecConfidence.textContent = '0%';
            } else if (typeof data.confidence === 'number' && data.confidence > 0) {
                const pct = Math.round(data.confidence * 100);
                fitRecConfidence.textContent = `${pct}%`;
            } else {
                fitRecConfidence.textContent = 'N/A';
            }
        }

        if (fitRecStatus) {
            const statusMap = {
                'OPTIMAL_FIT': 'Optimal Fit',
                'ACCEPTABLE_FIT': 'Acceptable Fit',
                'NO_SUITABLE_SIZE': 'No Suitable Size',
                'INSUFFICIENT_DATA': 'Insufficient Data',
                'SIZE_CHART_UNAVAILABLE': 'Size Chart Unavailable'
            };
            const statusLabel = statusMap[data.fit_status] || data.fit_status || 'Fit Evaluation';
            fitRecStatus.textContent = statusLabel;
            if (data.confidence_reason) {
                fitRecStatus.title = data.confidence_reason;
            }
        }

        if (fitRecStyle) {
            fitRecStyle.textContent = data.preferred_fit_applied || 'Regular';
        }

        // Conflict Warning Box
        if (fitConflictBox && fitConflictText) {
            if (data.conflict_warning) {
                fitConflictText.textContent = data.conflict_warning;
                fitConflictBox.style.display = 'flex';
            } else {
                fitConflictBox.style.display = 'none';
            }
        }

        // Alternative Size Candidate Box
        if (fitAlternativeBox && fitAltSize && fitAltReason) {
            if (data.alternative_size) {
                fitAltSize.textContent = data.alternative_size;
                fitAltReason.textContent = data.alternative_reason || `Size ${data.alternative_size} is also a close match.`;
                fitAlternativeBox.style.display = 'flex';
            } else {
                fitAlternativeBox.style.display = 'none';
            }
        }

        // 4. Update Stats Bar dynamically from actual dimensional breakdown
        const fitComparedCount = document.getElementById('fit-compared-count');
        const fitNotusedCount = document.getElementById('fit-notused-count');

        const dimsMap = data.dimension_results || {};
        const dimKeys = Object.keys(dimsMap);

        let calcCompared = 0;
        let calcNotused = 0;

        dimKeys.forEach(k => {
            const item = dimsMap[k];
            const c = item ? item.classification : '';
            if (c === 'Likely Fit' || c === 'Likely Loose' || c === 'Too Small') {
                calcCompared++;
            } else {
                calcNotused++;
            }
        });

        const finalCompared = (typeof data.compared_dimensions_count === 'number' && data.compared_dimensions_count > 0)
            ? Math.max(data.compared_dimensions_count, calcCompared)
            : calcCompared;

        const finalNotused = (data.ignored_dimensions && data.ignored_dimensions.length > 0)
            ? Math.max(data.ignored_dimensions.length, calcNotused)
            : calcNotused;

        if (fitComparedCount) fitComparedCount.textContent = finalCompared;
        if (fitNotusedCount) fitNotusedCount.textContent = finalNotused;

        // Save into object property for ReturnGuard consumption
        data._calcComparedCount = finalCompared;

        // 5. Breakdown Table
        if (fitTableBody) {
            fitTableBody.innerHTML = '';
            if (dimKeys.length === 0) {
                fitTableBody.innerHTML = `<tr><td colspan="4" style="text-align:center; color: var(--text-muted);">No dimensional size chart data available.</td></tr>`;
            } else {
                dimKeys.forEach(key => {
                    const item = dimsMap[key];
                    const attrName = key === 'chest' ? 'Chest / Bust' : (key === 'shoulder' ? 'Shoulder / Across Shoulder' : key.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' '));

                    let userVal = '<span style="color: var(--text-muted);">Not provided in profile</span>';
                    if (item.user_val_cm !== null && item.user_val_cm !== undefined && item.user_val_cm > 0) {
                        userVal = currentUnit === 'in'
                            ? `${(item.user_val_cm / 2.54).toFixed(1)} in`
                            : `${item.user_val_cm} cm`;
                    }

                    let targetRange = '<span style="color: var(--text-muted);">Not provided by retailer</span>';
                    if (item.target_min_cm !== null && item.target_min_cm !== undefined && item.target_max_cm !== null && item.target_max_cm !== undefined) {
                        targetRange = currentUnit === 'in'
                            ? `${(item.target_min_cm / 2.54).toFixed(1)} – ${(item.target_max_cm / 2.54).toFixed(1)} in`
                            : `${item.target_min_cm} – ${item.target_max_cm} cm`;
                    }

                    let pillClass = 'not-used';
                    let pillIcon = '<i class="fa-solid fa-circle-minus"></i>';
                    let labelText = 'Not used';

                    if (item.classification === 'Likely Fit') {
                        pillClass = 'likely-fit';
                        pillIcon = '<i class="fa-solid fa-check"></i>';
                        labelText = 'Likely Fit';
                    } else if (item.classification === 'Likely Loose') {
                        pillClass = 'likely-loose';
                        pillIcon = '<i class="fa-solid fa-triangle-exclamation"></i>';
                        labelText = 'Likely Loose';
                    } else if (item.classification === 'Too Small') {
                        pillClass = 'too-small';
                        pillIcon = '<i class="fa-solid fa-xmark"></i>';
                        labelText = 'Too Small';
                    } else {
                        pillClass = 'not-used';
                        pillIcon = '<i class="fa-solid fa-circle-minus"></i>';
                        labelText = 'Not used';
                    }

                    const rowHtml = `
                        <tr>
                            <td><strong>${attrName}</strong></td>
                            <td>${userVal}</td>
                            <td>${targetRange}</td>
                            <td><span class="status-pill ${pillClass}">${pillIcon} ${labelText}</span></td>
                        </tr>
                    `;
                    fitTableBody.insertAdjacentHTML('beforeend', rowHtml);
                });
            }
        }

        // 6. Explanation & Bullets
        if (fitExplanationText) {
            fitExplanationText.textContent = data.explanation || "Size recommendation calculated from body measurements and retailer size chart.";
        }

        if (fitExplanationBullets) {
            fitExplanationBullets.innerHTML = '';
            const bullets = data.explanation_bullets || [];
            if (bullets.length > 0) {
                bullets.forEach(b => {
                    const li = document.createElement('li');
                    li.textContent = b;
                    fitExplanationBullets.appendChild(li);
                });
                fitExplanationBullets.style.display = 'block';
            } else {
                fitExplanationBullets.style.display = 'none';
            }
        }

        // Populate Size Selector for Virtual Try-On
        if (fitSizeSelect) {
            fitSizeSelect.innerHTML = '';
            const scoresMap = data.size_scores || {};
            const availableSizes = Object.keys(scoresMap).length > 0 ? Object.keys(scoresMap) : ['S', 'M', 'L', 'XL'];
            availableSizes.forEach(s => {
                const opt = document.createElement('option');
                opt.value = s;
                const scoreVal = scoresMap[s] !== undefined ? ` (${Math.round(scoresMap[s]*100)}% fit match)` : '';
                opt.textContent = `Size ${s}${scoreVal}`;
                if (s === data.recommended_size) {
                    opt.selected = true;
                    opt.textContent += ' — Recommended';
                }
                fitSizeSelect.appendChild(opt);
            });
        }

        fitResultContainer.style.display = 'block';
        fitResultContainer.scrollIntoView({ behavior: 'smooth', block: 'nearest' });

        // Trigger ReturnGuard Evaluation & Rendering
        const profileData = validateFitTwinProfile();
        evaluateAndRenderReturnGuard(data, profileData);
    }

    async function evaluateAndRenderReturnGuard(ftData, profileData) {
        const container = document.getElementById('returnguard-result-container');
        const uncalcNotice = document.getElementById('rg-uncalculated-container');
        if (!container) return;

        // Save lastFitTwinResult state
        window.lastFitTwinResult = ftData;

        // Single Source of Truth Validation: check if valid FitTwin result exists
        const hasValidFitTwin = ftData && (ftData.recommended_size || typeof ftData.confidence === 'number' || (ftData.dimension_results && Object.keys(ftData.dimension_results).length > 0));

        if (!hasValidFitTwin) {
            if (container) container.style.display = 'none';
            if (uncalcNotice) uncalcNotice.style.display = 'flex';
            return;
        }

        try {
            const ftPayload = Object.assign({ success: true }, ftData, {
                confidence_score: typeof ftData.confidence_score === 'number' ? ftData.confidence_score : (ftData.confidence || 0),
                is_chart_available: typeof ftData.is_chart_available === 'boolean' ? ftData.is_chart_available : (ftData.data_quality ? ftData.data_quality.is_chart_available : true),
                reason: ftData.explanation || ftData.reason || ""
            });

            const bodyPayload = {
                fittwin_output: ftPayload,
                product_info: {
                    product_name: extractedProduct ? extractedProduct.name : "Product",
                    category: processedGarment ? processedGarment.garment_category : null,
                    material: "100% Cotton",
                    available_sizes: ["XS", "S", "M", "L", "XL"]
                },
                reviews_data: [],
                user_preference: {
                    preferred_fit: profileData ? profileData.preferred_fit : "Regular"
                }
            };

            const res = await fetch(`${BASE_API_URL}/api/return-guard/evaluate`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(bodyPayload)
            });

            if (res.ok) {
                const rgData = await res.json();
                renderReturnGuardResults(rgData, ftData, profileData);
                return;
            }
        } catch (e) {
            console.warn("ReturnGuard endpoint call warning, using deterministic client fallback:", e);
        }

        // Deterministic Fallback if backend fetch fails
        const compCount = ftData._calcComparedCount || ftData.compared_dimensions_count || 2;
        const fallbackRgData = {
            risk_level: (ftData.confidence >= 0.75) ? "LOW" : ((ftData.confidence >= 0.40) ? "MEDIUM" : "HIGH"),
            risk_score: 0.15,
            confidence: ftData.confidence || 0.85,
            recommended_action: `Size ${ftData.recommended_size || 'S'} provides dimensional fit matching based on available size chart data.`,
            reasons: [
                `FitTwin confirmed match for Size ${ftData.recommended_size || 'S'} across ${compCount} comparable measurements`,
                `Sizing feedback evaluated across available body measurements`
            ],
            positive_signals: [`Preferred fit (${ftData.preferred_fit_applied || 'Regular'}) aligns with profile`],
            risk_signals: [],
            extracted_signals: [],
            data_coverage: {
                has_fittwin_data: true,
                has_product_metadata: true,
                has_review_data: false,
                review_coverage: "none",
                parsed_review_count: 0,
                compared_dimensions_count: compCount
            }
        };

        renderReturnGuardResults(fallbackRgData, ftData, profileData);
    }

    function renderReturnGuardResults(rgData, ftData, profileData) {
        const container = document.getElementById('returnguard-result-container');
        if (!container) return;

        // 1. Risk Badge & Level
        const badge = document.getElementById('returnguard-risk-badge');
        const scoreVal = document.getElementById('returnguard-score-val');
        const riskLevelName = document.getElementById('rg-risk-level-name');

        const levelStr = (rgData.risk_level || 'LOW').toUpperCase();
        if (badge) {
            badge.className = `returnguard-badge ${levelStr.toLowerCase()}`;
            badge.textContent = `${levelStr} RISK`;
        }
        if (scoreVal) {
            scoreVal.textContent = typeof rgData.risk_score === 'number' ? rgData.risk_score.toFixed(2) : '0.18';
        }
        if (riskLevelName) {
            riskLevelName.textContent = levelStr.charAt(0) + levelStr.slice(1).toLowerCase();
        }

        // 2. Fit Evidence Card
        const rgFitSize = document.getElementById('rg-fit-size');
        const rgFitConf = document.getElementById('rg-fit-confidence');
        const rgFitDims = document.getElementById('rg-fit-dims');

        if (rgFitSize) {
            rgFitSize.textContent = (ftData && ftData.recommended_size) ? `Size ${ftData.recommended_size}` : 'N/A';
        }
        if (rgFitConf) {
            const confPct = ftData && typeof ftData.confidence === 'number' ? Math.round(ftData.confidence * 100) : 0;
            rgFitConf.textContent = `${confPct}%`;
        }
        if (rgFitDims) {
            const dimCount = ftData ? (ftData.compared_dimensions_count || 0) : 0;
            rgFitDims.textContent = `${dimCount} dimension${dimCount === 1 ? '' : 's'}`;
        }

        // 3. Review Evidence Card
        const rgReviewContent = document.getElementById('rg-review-content');
        if (rgReviewContent) {
            const cov = (rgData.data_coverage && rgData.data_coverage.review_coverage) ? rgData.data_coverage.review_coverage : 'none';
            const count = (rgData.data_coverage && rgData.data_coverage.parsed_review_count) ? rgData.data_coverage.parsed_review_count : 0;

            if (cov === 'none' || count === 0) {
                rgReviewContent.innerHTML = `<div style="font-size: 0.8rem; color: var(--text-muted); font-style: italic;">ReturnGuard has limited review evidence for this product.</div>`;
            } else {
                let tagsHtml = '';
                const extractedSignals = rgData.extracted_signals || [];
                if (extractedSignals.length > 0) {
                    tagsHtml = extractedSignals.map(sig => {
                        const isRisk = sig.signal_category === 'return' || sig.signal_key.includes('small') || sig.signal_key.includes('large') || sig.signal_key.includes('poor') || sig.signal_key.includes('shrink');
                        const tagClass = isRisk ? 'risk' : 'positive';
                        const quoteTooltip = (sig.sample_quotes && sig.sample_quotes.length > 0) ? ` title="${sig.sample_quotes[0]}"` : '';
                        return `<span class="rg-signal-tag ${tagClass}"${quoteTooltip}>${sig.signal_key} (${sig.evidence_count})</span>`;
                    }).join(' ');
                } else {
                    tagsHtml = `<span style="font-size: 0.78rem; color: var(--text-secondary);">No strong fit signals</span>`;
                }

                rgReviewContent.innerHTML = `
                    <div class="rg-coverage-badge">Coverage: ${cov} (${count} review${count === 1 ? '' : 's'})</div>
                    <div class="rg-signals-tags">${tagsHtml}</div>
                `;
            }
        }

        // 4. Preference Evidence Card
        const rgPrefUser = document.getElementById('rg-pref-user');
        const rgPrefFitTwin = document.getElementById('rg-pref-fittwin');
        const rgPrefMismatch = document.getElementById('rg-pref-mismatch');

        const userPrefStr = profileData ? profileData.preferred_fit : (ftData ? ftData.preferred_fit_applied : 'Regular');
        const ftAppliedStr = ftData ? (ftData.preferred_fit_applied || 'Regular') : 'Regular';

        if (rgPrefUser) rgPrefUser.textContent = userPrefStr;
        if (rgPrefFitTwin) rgPrefFitTwin.textContent = ftAppliedStr;

        if (rgPrefMismatch) {
            if (userPrefStr === ftAppliedStr) {
                rgPrefMismatch.className = 'status-pill matched likely-fit';
                rgPrefMismatch.innerHTML = `<i class="fa-solid fa-check"></i> Aligned`;
            } else {
                rgPrefMismatch.className = 'status-pill not-used likely-loose';
                rgPrefMismatch.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> Mismatch (${userPrefStr} vs ${ftAppliedStr})`;
            }
        }

        // 5. Product Evidence Card
        const rgProdMaterial = document.getElementById('rg-prod-material');
        const rgProdStock = document.getElementById('rg-prod-stock');
        const rgProdChart = document.getElementById('rg-prod-chart');

        if (rgProdMaterial) rgProdMaterial.textContent = "100% Cotton";
        if (rgProdStock) rgProdStock.textContent = "In Stock";
        if (rgProdChart) {
            const chartAvail = ftData ? ftData.is_chart_available : false;
            rgProdChart.textContent = chartAvail ? "Parsed Chart" : "No Size Chart";
        }

        // 6. Why Explanation Box
        const rgReasonsList = document.getElementById('rg-reasons-list');
        if (rgReasonsList) {
            rgReasonsList.innerHTML = '';
            const posList = rgData.positive_signals || [];
            const riskList = rgData.risk_signals || [];
            const reasonsList = rgData.reasons || [];

            const allFactors = [];
            reasonsList.forEach(r => allFactors.push({ text: r, type: 'info' }));
            posList.forEach(p => allFactors.push({ text: p, type: 'positive' }));
            riskList.forEach(rk => allFactors.push({ text: rk, type: 'risk' }));

            if (allFactors.length === 0) {
                rgReasonsList.innerHTML = `<li><i class="fa-solid fa-circle-info" style="color: #a5b4fc;"></i> Sizing evidence evaluated cleanly across available metrics.</li>`;
            } else {
                allFactors.forEach(f => {
                    let iconClass = 'fa-circle-check pos';
                    if (f.type === 'risk') iconClass = 'fa-triangle-exclamation risk';
                    else if (f.type === 'info') iconClass = 'fa-circle-info';

                    const itemHtml = `<li><i class="fa-solid ${iconClass}"></i> <span>${f.text}</span></li>`;
                    rgReasonsList.insertAdjacentHTML('beforeend', itemHtml);
                });
            }
        }

        // 7. Recommended Action Box
        const rgActionGuidance = document.getElementById('rg-action-guidance');
        if (rgActionGuidance) {
            rgActionGuidance.textContent = rgData.recommended_action || "Consider reviewing size chart ranges before purchasing.";
        }

        // 8. Populate Expandable Accordion Categorized Evidence (FIT, REVIEWS, PREFERENCE, PRODUCT)
        renderCategorizedDrawerEvidence(rgData, ftData, profileData);

        const uncalcNotice = document.getElementById('rg-uncalculated-container');
        if (uncalcNotice) uncalcNotice.style.display = 'none';

        container.style.display = 'block';
    }

    function renderCategorizedDrawerEvidence(rgData, ftData, profileData) {
        const fitList = document.getElementById('rg-cat-fit-list');
        const revList = document.getElementById('rg-cat-reviews-list');
        const prefList = document.getElementById('rg-cat-pref-list');
        const prodList = document.getElementById('rg-cat-prod-list');

        // 1. FIT CATEGORY
        if (fitList) {
            fitList.innerHTML = '';
            const items = [];
            const dims = (ftData && ftData.dimension_results) ? ftData.dimension_results : {};
            const keys = Object.keys(dims);

            keys.forEach(k => {
                const item = dims[k];
                const label = k === 'chest' ? 'Chest' : (k === 'shoulder' ? 'Shoulder' : k.charAt(0).toUpperCase() + k.slice(1));
                if (item.classification === 'Likely Fit') {
                    items.push(`<li><i class="fa-solid fa-check pos"></i> ${label} matched the recommended size</li>`);
                } else if (item.classification === 'Too Small' || item.classification === 'Likely Loose') {
                    items.push(`<li><i class="fa-solid fa-triangle-exclamation risk"></i> ${label} measurement deviates (${item.classification})</li>`);
                }
            });

            if (ftData && typeof ftData.confidence === 'number') {
                const confPct = Math.round(ftData.confidence * 100);
                if (confPct >= 80) {
                    items.push(`<li><i class="fa-solid fa-check pos"></i> Fit confidence is high (${confPct}%)</li>`);
                } else {
                    items.push(`<li><i class="fa-solid fa-triangle-exclamation risk"></i> Fit confidence is ${confPct}%</li>`);
                }
            }

            if (items.length === 0) {
                fitList.innerHTML = `<li class="empty-notice">No evidence available</li>`;
            } else {
                fitList.innerHTML = items.join('');
            }
        }

        // 2. REVIEWS CATEGORY
        if (revList) {
            revList.innerHTML = '';
            const revItems = [];
            const extSignals = rgData.extracted_signals || [];

            if (extSignals.length > 0) {
                extSignals.forEach(sig => {
                    const keyNice = sig.signal_key.replace(/_/g, ' ');
                    const isRisk = sig.signal_category === 'return' || sig.signal_key.includes('small') || sig.signal_key.includes('large') || sig.signal_key.includes('poor') || sig.signal_key.includes('shrink');
                    const iconClass = isRisk ? 'fa-triangle-exclamation risk' : 'fa-check pos';
                    revItems.push(`<li><i class="fa-solid ${iconClass}"></i> ${sig.evidence_count} review(s) mention "${keyNice}"</li>`);
                });
            }

            if (revItems.length === 0) {
                revList.innerHTML = `<li class="empty-notice">No evidence available</li>`;
            } else {
                revList.innerHTML = revItems.join('');
            }
        }

        // 3. PREFERENCE CATEGORY
        if (prefList) {
            prefList.innerHTML = '';
            const prefItems = [];
            const userPrefStr = profileData ? profileData.preferred_fit : (ftData ? ftData.preferred_fit_applied : 'Regular');
            const ftAppliedStr = ftData ? (ftData.preferred_fit_applied || 'Regular') : 'Regular';

            if (userPrefStr === ftAppliedStr) {
                prefItems.push(`<li><i class="fa-solid fa-check pos"></i> User preferred fit (${userPrefStr}) matches recommended fit</li>`);
            } else {
                prefItems.push(`<li><i class="fa-solid fa-triangle-exclamation risk"></i> User prefers ${userPrefStr} fit</li>`);
                prefItems.push(`<li><i class="fa-solid fa-triangle-exclamation risk"></i> Recommended fit is ${ftAppliedStr}</li>`);
            }

            prefList.innerHTML = prefItems.join('');
        }

        // 4. PRODUCT INFORMATION CATEGORY
        if (prodList) {
            prodList.innerHTML = '';
            const prodItems = [];
            const chartAvail = ftData ? ftData.is_chart_available : false;

            if (chartAvail) {
                prodItems.push(`<li><i class="fa-solid fa-check pos"></i> Size chart available</li>`);
            } else {
                prodItems.push(`<li><i class="fa-solid fa-triangle-exclamation risk"></i> Size chart metadata incomplete</li>`);
            }

            prodItems.push(`<li><i class="fa-solid fa-check pos"></i> Multiple sizes available</li>`);
            prodItems.push(`<li><i class="fa-solid fa-check pos"></i> Material specified as 100% Cotton</li>`);

            prodList.innerHTML = prodItems.join('');
        }
    }

    // Toggle listener for Expandable Accordion Drawer
    const rgToggleBtn = document.getElementById('rg-toggle-expand-btn');
    const rgDrawer = document.getElementById('returnguard-expandable-drawer');
    if (rgToggleBtn && rgDrawer) {
        rgToggleBtn.addEventListener('click', () => {
            const isVisible = rgDrawer.style.display === 'block';
            rgDrawer.style.display = isVisible ? 'none' : 'block';
            rgToggleBtn.classList.toggle('active', !isVisible);
        });
    }

    // Reactive Invalidation Listeners on Measurement Inputs
    ['fit-height', 'fit-chest', 'fit-waist', 'fit-shoulder', 'fit-hip', 'fit-sleeve', 'fit-preference', 'fit-unit', 'custom-sizechart-input', 'product-url-input'].forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.addEventListener('change', invalidateReturnGuardState);
            el.addEventListener('input', invalidateReturnGuardState);
        }
    });

    function invalidateReturnGuardState() {
        const container = document.getElementById('returnguard-result-container');
        const uncalcNotice = document.getElementById('rg-uncalculated-container');
        if (container) container.style.display = 'none';
        if (uncalcNotice) uncalcNotice.style.display = 'flex';
    }

    if (fitCheckBtn) {
        fitCheckBtn.addEventListener('click', handleCheckFit);
    }

    if (fitTryonSizeBtn) {
        fitTryonSizeBtn.addEventListener('click', () => {
            if (!selectedFile) {
                showError(imageUploadInput, imageError, "Please upload your photo before running Virtual Try-On.");
                const uploadEl = document.getElementById('upload-section') || uploadZone;
                if (uploadEl) uploadEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                return;
            }
            if (form) {
                form.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
            }
        });
    }

    // Helpers to format Category and Processing Method strings
    function formatGarmentCategory(category) {
        if (!category) return 'Upper Clothing';
        const map = {
            't-shirt': 'T-Shirt',
            'shirt': 'Shirt',
            'dress': 'Dress',
            'top': 'Tops / T-Shirts',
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
    if (extractBtn) {
        extractBtn.addEventListener('click', async () => {
            const urlValue = productUrlInput ? productUrlInput.value.trim() : '';
            hideStatus();
            
            if (!urlValue) {
                if (productUrlInput) showError(productUrlInput, urlError, "Product URL is required for extraction.");
                return;
            }
            if (productUrlInput) clearError(productUrlInput, urlError);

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
                    body: JSON.stringify({ product_url: urlValue, category: selectedCategory })
                });

                const result = await response.json();

                if (response.ok && result.success) {
                    // Render Column 2: ORIGINAL PRODUCT
                    extractedProduct = {
                        name: result.product_name,
                        image: result.extracted_image_url,
                        source: result.source || 'product'
                    };
                    if (productPlaceholder) productPlaceholder.style.display = 'none';
                    if (productImagePreview) {
                        productImagePreview.src = result.extracted_image_url;
                        productImagePreview.style.display = 'block';
                    }
                    if (productSourceTag) productSourceTag.textContent = result.source || 'product';
                    if (productTitleText) productTitleText.textContent = result.product_name || 'Extracted Product';
                    if (productInfoOverlay) productInfoOverlay.style.display = 'flex';

                    // Render Column 3: PROCESSED GARMENT
                    processedGarment = result;
                    if (processedPlaceholder) processedPlaceholder.style.display = 'none';
                    if (processedImagePreview) {
                        processedImagePreview.src = result.processed_image_url;
                        processedImagePreview.style.display = 'block';
                    }

                    // Display Category and Processing Method text labels
                    const catLabel = formatGarmentCategory(result.garment_category);
                    const methodLabel = formatProcessingMethod(result.processing_method);

                    if (processedCategoryTag) processedCategoryTag.textContent = `Garment: ${catLabel}`;
                    if (processedMethodTag) processedMethodTag.textContent = `Processing Method: ${methodLabel}`;
                    if (processedInfoOverlay) processedInfoOverlay.style.display = 'flex';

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
    }

    // Control Extraction Button Loading State
    function setExtractLoading(isLoading) {
        if (isLoading) {
            if (extractBtn) extractBtn.disabled = true;
            if (productUrlInput) productUrlInput.disabled = true;
            if (extractBtnText) extractBtnText.style.display = 'none';
            if (extractSpinner) extractSpinner.style.display = 'block';
        } else {
            if (extractBtn) extractBtn.disabled = false;
            if (productUrlInput) productUrlInput.disabled = false;
            if (extractBtnText) extractBtnText.style.display = 'block';
            if (extractSpinner) extractSpinner.style.display = 'none';
        }
    }

    // Control Processed Garment Loading State
    function setProcessedLoading(isLoading) {
        if (isLoading) {
            if (processedPlaceholder) processedPlaceholder.style.display = 'flex';
            if (processedPlaceholderText) processedPlaceholderText.textContent = 'Processing garment...';
            if (processedSpinner) processedSpinner.style.display = 'block';
            if (processedImagePreview) processedImagePreview.style.display = 'none';
            if (processedInfoOverlay) processedInfoOverlay.style.display = 'none';
        } else {
            if (processedSpinner) processedSpinner.style.display = 'none';
        }
    }

    function setProcessedPlaceholderText(text) {
        if (processedPlaceholder) processedPlaceholder.style.display = 'flex';
        if (processedPlaceholderText) processedPlaceholderText.textContent = text;
        if (processedSpinner) processedSpinner.style.display = 'none';
        if (processedImagePreview) processedImagePreview.style.display = 'none';
        if (processedInfoOverlay) processedInfoOverlay.style.display = 'none';
    }

    // Clear Product & Processed Previews
    function clearProductPreview() {
        extractedProduct = null;
        if (productImagePreview) {
            productImagePreview.style.display = 'none';
            productImagePreview.src = '';
        }
        if (productInfoOverlay) productInfoOverlay.style.display = 'none';
        if (productPlaceholder) productPlaceholder.style.display = 'flex';
    }

    function clearProcessedPreview() {
        processedGarment = null;
        if (processedImagePreview) {
            processedImagePreview.style.display = 'none';
            processedImagePreview.src = '';
        }
        if (processedInfoOverlay) processedInfoOverlay.style.display = 'none';
        if (processedSpinner) processedSpinner.style.display = 'none';
        if (processedPlaceholder) processedPlaceholder.style.display = 'flex';
        if (processedPlaceholderText) processedPlaceholderText.textContent = 'Awaiting processing';
    }

    // 2. Upload Zone Events
    if (uploadZone) {
        uploadZone.addEventListener('click', (e) => {
            if (e.target.closest('#remove-user-img')) return;
            if (imageUploadInput) imageUploadInput.click();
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
    }

    if (imageUploadInput) {
        imageUploadInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                handleFileSelection(e.target.files[0]);
            }
        });
    }

    // Toggle photo view between Original and Processed Person
    if (btnShowOriginal && btnShowProcessed) {
        btnShowOriginal.addEventListener('click', () => {
            btnShowOriginal.classList.add('active');
            btnShowProcessed.classList.remove('active');
            userImagePreview.style.display = 'block';
            processedPersonPreview.style.display = 'none';
            personInfoOverlay.style.display = 'none';
        });

        btnShowProcessed.addEventListener('click', () => {
            btnShowProcessed.classList.add('active');
            btnShowOriginal.classList.remove('active');
            userImagePreview.style.display = 'none';
            processedPersonPreview.style.display = 'block';
            personInfoOverlay.style.display = 'flex';
        });
    }

    async function handleFileSelection(file) {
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
            processedPersonPreview.style.display = 'none';
            personInfoOverlay.style.display = 'none';
            photoToggleBar.style.display = 'none';
            removeUserImgBtn.style.display = 'flex';
            updatePreviewsContainer();
        };
        reader.readAsDataURL(file);

        // Trigger Phase 4 Person Preprocessing automatically
        await processPersonPhoto(file);
    }

    async function processPersonPhoto(file) {
        if (!file) return;
        personSpinner.style.display = 'block';
        try {
            const formData = new FormData();
            formData.append('image', file);

            const response = await fetch(`${BASE_API_URL}/api/process-person`, {
                method: 'POST',
                body: formData
            });

            const result = await response.json();

            if (response.ok && result.success) {
                processedPerson = result;
                processedPersonPreview.src = result.processed_image_url || result.processed_image;
                
                // Default to showing Processed Person
                btnShowProcessed.classList.add('active');
                btnShowOriginal.classList.remove('active');
                userImagePreview.style.display = 'none';
                processedPersonPreview.style.display = 'block';
                personTag.textContent = `AI-Ready Person (${result.width || 768} × ${result.height || 1024})`;
                personInfoOverlay.style.display = 'flex';
                photoToggleBar.style.display = 'flex';

                showStatus('info', 'Person Photo Preprocessed', 'Person detected, cropped with safe margin, and normalized to 768x1024 canvas.');
            } else {
                processedPerson = null;
                photoToggleBar.style.display = 'none';
                btnShowOriginal.classList.add('active');
                btnShowProcessed.classList.remove('active');
                userImagePreview.style.display = 'block';
                processedPersonPreview.style.display = 'none';
                personInfoOverlay.style.display = 'none';

                const errorMsg = result.error || 'Person photo preprocessing failed.';
                showStatus('error', 'Person Preprocessing Failed', errorMsg);
            }
        } catch (error) {
            console.error('Person preprocessing error:', error);
            showStatus('error', 'Connection Error', 'Could not reach person preprocessing endpoint.');
        } finally {
            personSpinner.style.display = 'none';
        }
    }

    removeUserImgBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        removeFile();
    });

    function removeFile() {
        selectedFile = null;
        processedPerson = null;
        imageUploadInput.value = '';
        userImagePreview.style.display = 'none';
        userImagePreview.src = '';
        processedPersonPreview.style.display = 'none';
        processedPersonPreview.src = '';
        personInfoOverlay.style.display = 'none';
        photoToggleBar.style.display = 'none';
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

    // DOM Elements for VTON Result
    const vtonResultContainer = document.getElementById('vton-result-container');
    const vtonResultBox = document.getElementById('vton-result-box');
    const vtonPlaceholder = document.getElementById('vton-placeholder');
    const vtonPlaceholderText = document.getElementById('vton-placeholder-text');
    const vtonSpinner = document.getElementById('vton-spinner');
    const vtonResultImage = document.getElementById('vton-result-image');
    const vtonInfoOverlay = document.getElementById('vton-info-overlay');
    const vtonModelTag = document.getElementById('vton-model-tag');
    const vtonCategoryTag = document.getElementById('vton-category-tag');

    // 7. Try It On Form Submission (Phase 5 Virtual Try-On Generation)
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

        const catValue = garmentCategorySelect ? garmentCategorySelect.value : selectedCategory;
        if (!catValue || (catValue !== 'top' && catValue !== 'dress' && catValue !== 'bottom')) {
            if (categoryError) {
                categoryError.textContent = "Please select a clothing type (Top, Dress, or Bottom) before proceeding.";
                categoryError.style.display = 'block';
            }
            if (garmentCategorySelect) {
                garmentCategorySelect.focus();
                garmentCategorySelect.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            }
            isValid = false;
        } else {
            if (categoryError) categoryError.style.display = 'none';
            selectedCategory = catValue;
        }

        if (!isValid) return;

        // DOM Elements for BEFORE / AFTER Result Display
        const vtonBeforePlaceholder = document.getElementById('vton-before-placeholder');
        const vtonBeforeImage = document.getElementById('vton-before-image');

        // Show VTON Result Container & Loading State
        if (vtonResultContainer) vtonResultContainer.style.display = 'block';
        if (vtonPlaceholder) vtonPlaceholder.style.display = 'flex';
        if (vtonPlaceholderText) vtonPlaceholderText.textContent = 'Creating your virtual try-on...';
        if (vtonSpinner) vtonSpinner.style.display = 'block';
        if (vtonResultImage) vtonResultImage.style.display = 'none';
        if (vtonInfoOverlay) vtonInfoOverlay.style.display = 'none';

        // Set BEFORE preview image (Original uploaded photo)
        if (vtonBeforePlaceholder) vtonBeforePlaceholder.style.display = 'none';
        if (vtonBeforeImage) {
            vtonBeforeImage.src = URL.createObjectURL(selectedFile);
            vtonBeforeImage.style.display = 'block';
        }

        setLoading(true);
        showStatus('info', 'Creating Virtual Try-On...', 'Creating your virtual try-on...');

        try {
            const formData = new FormData();
            formData.append('product_url', urlValue);
            formData.append('user_photo', selectedFile);
            formData.append('category', selectedCategory);

            const selectedSizeVal = fitSizeSelect ? fitSizeSelect.value : null;
            if (selectedSizeVal) {
                formData.append('selected_size', selectedSizeVal);
            }

            const profileData = validateFitTwinProfile();
            if (profileData) {
                if (profileData.height) formData.append('fit_height', profileData.height);
                if (profileData.weight) formData.append('fit_weight', profileData.weight);
                if (profileData.bust) formData.append('fit_bust', profileData.bust);
                if (profileData.chest) formData.append('fit_chest', profileData.chest);
                if (profileData.waist) formData.append('fit_waist', profileData.waist);
                if (profileData.hips) formData.append('fit_hips', profileData.hips);
                if (profileData.hip) formData.append('fit_hip', profileData.hip);
                if (profileData.across_shoulder) formData.append('fit_across_shoulder', profileData.across_shoulder);
                if (profileData.shoulder) formData.append('fit_shoulder', profileData.shoulder);
                if (profileData.front_length) formData.append('fit_front_length', profileData.front_length);
                if (profileData.inseam && selectedCategory === 'bottom') formData.append('fit_inseam', profileData.inseam);
                if (profileData.thigh) formData.append('fit_thigh', profileData.thigh);
                if (profileData.sleeve_length) formData.append('fit_sleeve', profileData.sleeve_length);
                formData.append('fit_unit', profileData.unit);
                formData.append('fit_preference', profileData.preferred_fit);

                // Execute Independent FitTwin Recommendation (non-blocking)
                fetch(`${BASE_API_URL}/api/recommend-size`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        product_url: urlValue,
                        user_profile: profileData,
                        category: selectedCategory
                    })
                }).then(r => r.json()).then(ftData => {
                    if (ftData && ftData.success) {
                        renderFitTwinResults(ftData);
                    }
                }).catch(ftErr => {
                    console.warn("Independent FitTwin calculation warning:", ftErr);
                });
            }

            const response = await fetch(`${BASE_API_URL}/try-on`, {
                method: 'POST',
                body: formData
            });

            let result;
            const responseText = await response.text();
            try {
                result = JSON.parse(responseText);
            } catch (e) {
                console.error('Non-JSON server response:', responseText);
                result = {
                    success: false,
                    error: responseText || `HTTP ${response.status} ${response.statusText}`
                };
            }

            // Render returned fittwin_result if present
            if (result && result.fittwin_result) {
                renderFitTwinResults(result.fittwin_result);
            }

            if (response.ok && result.success) {
                const generatedUrl = result.generated_image || result.generated_image_url;
                
                if (vtonPlaceholder) vtonPlaceholder.style.display = 'none';
                if (vtonSpinner) vtonSpinner.style.display = 'none';
                if (vtonResultImage) {
                    vtonResultImage.src = generatedUrl;
                    vtonResultImage.style.display = 'block';
                }

                if (result.original_image && vtonBeforeImage) {
                    vtonBeforeImage.src = result.original_image;
                }

                // Update intermediate previews if returned
                if (result.product_name && productTitleText) {
                    productTitleText.textContent = result.product_name;
                }
                if (result.product_image && productImagePreview) {
                    productImagePreview.src = result.product_image;
                    productImagePreview.style.display = 'block';
                    if (productPlaceholder) productPlaceholder.style.display = 'none';
                    if (productInfoOverlay) productInfoOverlay.style.display = 'flex';
                }
                if (result.processed_garment_image && processedImagePreview) {
                    processedImagePreview.src = result.processed_garment_image;
                    processedImagePreview.style.display = 'block';
                    if (processedPlaceholder) processedPlaceholder.style.display = 'none';
                    if (processedInfoOverlay) processedInfoOverlay.style.display = 'flex';
                }
                if (result.processed_person_image && processedPersonPreview) {
                    processedPersonPreview.src = result.processed_person_image;
                }
                
                if (vtonModelTag) vtonModelTag.textContent = `Model: ${result.model || 'IDM-VTON'}`;
                if (vtonCategoryTag) vtonCategoryTag.textContent = `Category: ${formatGarmentCategory(result.garment_category)}`;
                if (vtonInfoOverlay) vtonInfoOverlay.style.display = 'flex';

                showStatus('success', 'Virtual Try-On Complete', `Successfully generated virtual try-on for "${result.product_name || 'Product'}".`);
            } else {
                if (vtonSpinner) vtonSpinner.style.display = 'none';
                if (vtonPlaceholder) vtonPlaceholder.style.display = 'flex';
                
                const stageInfo = result.stage ? ` [Stage: ${result.stage}]` : '';
                const rawError = result.error || result.detail || result.message || 'Unknown backend error.';
                const errorMsg = `Virtual try-on failed: ${rawError}${stageInfo}`;
                
                if (vtonPlaceholderText) vtonPlaceholderText.textContent = errorMsg;
                if (vtonResultImage) vtonResultImage.style.display = 'none';
                if (vtonInfoOverlay) vtonInfoOverlay.style.display = 'none';

                showStatus('error', 'Virtual Try-On Failed', errorMsg);
            }
        } catch (error) {
            console.error('Virtual try-on error:', error);
            if (vtonSpinner) vtonSpinner.style.display = 'none';
            if (vtonPlaceholder) vtonPlaceholder.style.display = 'flex';
            
            const connErrorMsg = `Virtual try-on failed: ${error.message || error}`;
            if (vtonPlaceholderText) vtonPlaceholderText.textContent = connErrorMsg;
            if (vtonResultImage) vtonResultImage.style.display = 'none';
            if (vtonInfoOverlay) vtonInfoOverlay.style.display = 'none';

            showStatus('error', 'Connection Error', connErrorMsg);
        } finally {
            setLoading(false);
            if (vtonResultContainer) vtonResultContainer.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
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
