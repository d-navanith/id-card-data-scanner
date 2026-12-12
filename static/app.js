/**
 * Frontend controller for the Sri Lanka ID Card Data Scanner.
 *
 * Automatic Side Detection & Filtering:
 * 1. Front Side Uploaded ("Front"):
 *    - Automatically detects Front side and filters/shows ONLY Front-side data
 *      (Name, Date of Birth, Sex, ID Card No).
 * 2. Backside Uploaded ("Back"):
 *    - Smart NIC Backside: Filters/shows ONLY Smart NIC Backside data
 *      (Address En/Si, Birth Place, Date of Issue, Serial Code).
 *    - Old NIC Backside: Shows Old NIC Backside data
 *      (Name නම, Sex ස්ත්‍රී/පුරුෂ, DOB උපත, Birth Place දීය, Address පදිංචිය, Serial No).
 * 3. Both Sides in One PNG / JPG / PDF ("Both"):
 *    - Automatically detects Front & Back combined and displays ALL Front + Backside details!
 * 4. Expanded Table View:
 *    - Includes all Front & Backside columns (Side/Type, Name, DOB, Birth Place, Sex, ID Card No, Date of Issue, Address),
 *      supports inline editing, "+ Add Empty Row", and "Merge Last Front + Back Row".
 */

const state = {
  currentFile: null,
  currentSampleId: null,
  rotation: 0,
  detectedSide: "Both", // "Front" | "Back" | "Both"
  detectedDocType: "Unknown",
  sideFilterMode: "auto", // "auto" | "Front" | "Back" | "Both"
  rows: [],
  hasEnvKey: false,
  activeScanId: 0,
  abortController: null,
};

let selfHostedOcrScriptPromise = null;
let selfHostedOcrWorkerPromise = null;

// DOM Elements
const apiKeyInput = document.getElementById("apiKeyInput");
const apiKeyStatusBadge = document.getElementById("apiKeyStatusBadge");
const dropZone = document.getElementById("dropZone");
const fileInput = document.getElementById("fileInput");
const cameraInput = document.getElementById("cameraInput");
const browseFileBtn = document.getElementById("browseFileBtn");
const takePhotoBtn = document.getElementById("takePhotoBtn");

// Camera Modal Elements
const cameraModal = document.getElementById("cameraModal");
const cameraBackdrop = document.getElementById("cameraBackdrop");
const closeCameraBtn = document.getElementById("closeCameraBtn");
const cameraVideo = document.getElementById("cameraVideo");
const cameraCanvas = document.getElementById("cameraCanvas");
const cameraLoadingSpinner = document.getElementById("cameraLoadingSpinner");
const switchCameraBtn = document.getElementById("switchCameraBtn");
const snapPhotoBtn = document.getElementById("snapPhotoBtn");
const useDeviceCameraBtn = document.getElementById("useDeviceCameraBtn");

let cameraStream = null;
let currentFacingMode = "environment"; // default to rear camera for ID card photo capture
const previewHeading = document.getElementById("previewHeading");
const previewContainer = document.getElementById("previewContainer");
const previewPlaceholder = document.getElementById("previewPlaceholder");
const previewImage = document.getElementById("previewImage");
const fileNameLabel = document.getElementById("fileNameLabel");
const rotateBtn = document.getElementById("rotateBtn");
const rescanBtn = document.getElementById("rescanBtn");
const clearPreviewBtn = document.getElementById("clearPreviewBtn");
const scanOverlay = document.getElementById("scanOverlay");

const docTypeBadge = document.getElementById("docTypeBadge");
const detectedSidePill = document.getElementById("detectedSidePill");
const warningsBox = document.getElementById("warningsBox");

// Field Blocks for Side-Specific Filtering
const blockName = document.getElementById("blockName");
const blockDob = document.getElementById("blockDob");
const blockBirthPlace = document.getElementById("blockBirthPlace");
const blockSex = document.getElementById("blockSex");
const blockIdNo = document.getElementById("blockIdNo");
const subBlockDateOfIssue = document.getElementById("subBlockDateOfIssue");
const bottomRightAddressCard = document.getElementById("bottomRightAddressCard");

// Inputs
const fieldName = document.getElementById("fieldName");
const fieldNameNative = document.getElementById("fieldNameNative");
const fieldDob = document.getElementById("fieldDob");
const fieldBirthPlace = document.getElementById("fieldBirthPlace");
const dobVerifyBadge = document.getElementById("dobVerifyBadge");
const fieldSex = document.getElementById("fieldSex");
const sexVerifyBadge = document.getElementById("sexVerifyBadge");
const sexNativeHint = document.getElementById("sexNativeHint");
const fieldIdNo = document.getElementById("fieldIdNo");
const fieldDateOfIssue = document.getElementById("fieldDateOfIssue");
const nicFormatBadge = document.getElementById("nicFormatBadge");
const nicConversionHint = document.getElementById("nicConversionHint");
const decodeNicBtn = document.getElementById("decodeNicBtn");
const fieldAddress = document.getElementById("fieldAddress");
const fieldAddressNative = document.getElementById("fieldAddressNative");
const cardSideBadge = document.getElementById("cardSideBadge");

const rawTextBlock = document.getElementById("rawTextBlock");
const copySheetRowBtn = document.getElementById("copySheetRowBtn");
const copyTextBlockBtn = document.getElementById("copyTextBlockBtn");
const addToSheetQueueBtn = document.getElementById("addToSheetQueueBtn");

const sheetTableBody = document.getElementById("sheetTableBody");
const rowCountLabel = document.getElementById("rowCountLabel");
const addBlankRowBtn = document.getElementById("addBlankRowBtn");
const mergeLastFrontBackBtn = document.getElementById("mergeLastFrontBackBtn");
const titleCaseAllBtn = document.getElementById("titleCaseAllBtn");
const upperCaseAllBtn = document.getElementById("upperCaseAllBtn");
const copyAllRowsBtn = document.getElementById("copyAllRowsBtn");
const copyAllWithHeadersBtn = document.getElementById("copyAllWithHeadersBtn");
const downloadCsvBtn = document.getElementById("downloadCsvBtn");
const clearTableBtn = document.getElementById("clearTableBtn");
const btnTableView = document.getElementById("btnTableView");
const btnCardView = document.getElementById("btnCardView");
const tableWrapper = document.getElementById("tableWrapper");
const tableScrollHint = document.getElementById("tableScrollHint");
const toastEl = document.getElementById("toast");

let toastTimer = null;

function showToast(message) {
  toastEl.textContent = message;
  toastEl.classList.remove("hidden");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toastEl.classList.add("hidden");
  }, 2600);
}

async function copyToClipboard(text, label = "Copied to clipboard!") {
  if (!text) {
    showToast("Nothing to copy yet!");
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
    showToast(label);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    showToast(label);
  }
}

async function initApp() {
  const savedKey = localStorage.getItem("sl_id_scanner_gemini_key") || "";
  if (savedKey) {
    apiKeyInput.value = savedKey;
  }

  try {
    const res = await fetch("/health");
    const info = await res.json();
    state.hasEnvKey = Boolean(info.has_env_api_key);
  } catch {
    state.hasEnvKey = false;
  }
  updateApiKeyBadge();
  applySideFilterUI();
  const savedViewMode = localStorage.getItem("sl_id_scanner_view_mode") || "table";
  setViewMode(savedViewMode);
  renderSheetTable();
}

function setViewMode(mode) {
  if (mode === "card") {
    tableWrapper?.classList.add("card-view");
    btnCardView?.classList.add("active");
    btnTableView?.classList.remove("active");
    if (tableScrollHint) tableScrollHint.style.display = "none";
    localStorage.setItem("sl_id_scanner_view_mode", "card");
  } else {
    tableWrapper?.classList.remove("card-view");
    btnTableView?.classList.add("active");
    btnCardView?.classList.remove("active");
    if (tableScrollHint) tableScrollHint.style.display = "";
    localStorage.setItem("sl_id_scanner_view_mode", "table");
  }
}

if (btnTableView && btnCardView) {
  btnTableView.addEventListener("click", () => setViewMode("table"));
  btnCardView.addEventListener("click", () => setViewMode("card"));
}

function updateApiKeyBadge() {
  const userKey = apiKeyInput.value.trim();
  if (!apiKeyStatusBadge) return;
  if (userKey || state.hasEnvKey) {
    apiKeyStatusBadge.style.background = "#16a34a";
    apiKeyStatusBadge.title = "Gemini AI + Built-in Local OCR Active";
  } else {
    apiKeyStatusBadge.style.background = "#0d5bd9";
    apiKeyStatusBadge.title = "Built-in Local OCR Active";
  }
}

apiKeyInput.addEventListener("input", () => {
  localStorage.setItem("sl_id_scanner_gemini_key", apiKeyInput.value.trim());
  updateApiKeyBadge();
});

// Determine effective side filter ("Front", "Back", or "Both")
function getEffectiveSideView() {
  if (state.sideFilterMode !== "auto") {
    return state.sideFilterMode;
  }
  return state.detectedSide || "Both";
}

// Side Filter Toggle Buttons
document.querySelectorAll("[data-side-filter]").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.sideFilterMode = btn.getAttribute("data-side-filter") || "auto";
    document.querySelectorAll("[data-side-filter]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    applySideFilterUI();
    updateTextSummaryBlock();
  });
});

function applySideFilterUI() {
  const effectiveSide = getEffectiveSideView();
  const isSmartBackOnly =
    effectiveSide === "Back" && state.detectedDocType === "Smart NIC (Backside)";

  // Update the status pill explaining which side was detected and filtered
  if (effectiveSide === "Front") {
    detectedSidePill.textContent = "Front Side Detected — Filtering Front Data Only (Name, DOB, Sex, ID No)";
    detectedSidePill.className = "side-pill side-pill-front";
  } else if (effectiveSide === "Back") {
    if (isSmartBackOnly) {
      detectedSidePill.textContent = "Smart NIC Backside Detected — Filtering Backside Data Only (Address, Issue Date, Birth Place, Serial)";
    } else {
      detectedSidePill.textContent = "Old NIC Backside Detected — Showing Backside Data (නම, ස්ත්‍රී/පුරුෂ, උපත, පදිංචිය)";
    }
    detectedSidePill.className = "side-pill side-pill-back";
  } else {
    detectedSidePill.textContent = "Front & Back Combined — Showing All ID Card Details";
    detectedSidePill.className = "side-pill side-pill-both";
  }

  // Filter visibility/active state of each field block based on side:
  // 1. When FRONT ONLY: Hide/dim Backside-only blocks (Birth Place, Date of Issue, Address)
  const hideBackFields = effectiveSide === "Front";
  blockBirthPlace.classList.toggle("field-filtered-out", hideBackFields);
  subBlockDateOfIssue.classList.toggle("field-filtered-out", hideBackFields);
  bottomRightAddressCard.classList.toggle("field-filtered-out", hideBackFields);

  // 2. When SMART NIC BACKSIDE ONLY: Dim Front-only blocks (Name, Date of Birth, Sex)
  blockName.classList.toggle("field-filtered-out", isSmartBackOnly);
  blockDob.classList.toggle("field-filtered-out", isSmartBackOnly);
  blockSex.classList.toggle("field-filtered-out", isSmartBackOnly);
}

function getCurrentFields() {
  return {
    side: state.detectedSide || "Front",
    document_type: state.detectedDocType || "Smart NIC",
    name: fieldName.value.trim(),
    name_native: fieldNameNative.value.trim(),
    date_of_birth: fieldDob.value.trim(),
    birth_place: fieldBirthPlace.value.trim(),
    sex: fieldSex.value.trim(),
    id_card_no: fieldIdNo.value.trim(),
    date_of_issue: fieldDateOfIssue ? fieldDateOfIssue.value.trim() : "",
    address: fieldAddress.value.trim(),
    address_native: fieldAddressNative.value.trim(),
  };
}

function formatTsvRow(f, respectSideFilter = false) {
  const effectiveSide = getEffectiveSideView();
  const displayName = f.name || f.name_native || "";
  const displayAddress = f.address || f.address_native || "";

  if (respectSideFilter && effectiveSide === "Front") {
    // Strictly Front-side columns only
    return `${displayName}\t${f.date_of_birth}\t${f.sex}\t${f.id_card_no}`;
  }
  if (respectSideFilter && effectiveSide === "Back" && f.document_type === "Smart NIC (Backside)") {
    // Strictly Smart NIC Backside columns only
    return `${f.id_card_no}\t${f.date_of_issue}\t${f.birth_place}\t${displayAddress}`;
  }
  // Full row for Table View / Combined Front + Back
  return [
    displayName,
    f.date_of_birth,
    f.birth_place || "",
    f.sex,
    f.id_card_no,
    f.date_of_issue || "",
    displayAddress,
  ].join("\t");
}

function getSelectedTextFormat() {
  const checked = document.querySelector('input[name="textFormat"]:checked');
  return checked ? checked.value : "tsv";
}

function updateTextSummaryBlock() {
  const f = getCurrentFields();
  const mode = getSelectedTextFormat();
  const effectiveSide = getEffectiveSideView();

  if (
    !f.name &&
    !f.name_native &&
    !f.date_of_birth &&
    !f.sex &&
    !f.id_card_no &&
    !f.address &&
    !f.address_native &&
    !f.birth_place &&
    !f.date_of_issue
  ) {
    rawTextBlock.value = "";
    return;
  }

  if (mode === "tsv") {
    rawTextBlock.value = formatTsvRow(f, true);
  } else {
    const lines = [];
    if (effectiveSide === "Front") {
      lines.push(`[FRONT SIDE DATA ONLY]`);
      lines.push(`Name (නම)             : ${f.name}${f.name_native ? " | " + f.name_native : ""}`);
      lines.push(`Date of Birth (උපත)   : ${f.date_of_birth}`);
      lines.push(`Sex (ස්ත්‍රී / පුරුෂ)      : ${f.sex}`);
      lines.push(`ID Card No            : ${f.id_card_no}`);
    } else if (effectiveSide === "Back" && f.document_type === "Smart NIC (Backside)") {
      lines.push(`[SMART NIC BACKSIDE DATA ONLY]`);
      lines.push(`Serial / Card No      : ${f.id_card_no}`);
      lines.push(`Date of Issue         : ${f.date_of_issue}`);
      lines.push(`Birth Place           : ${f.birth_place}`);
      lines.push(`Address (English)     : ${f.address}`);
      if (f.address_native) {
        lines.push(`Address (ලිපිනය)       : ${f.address_native}`);
      }
    } else {
      lines.push(`[${effectiveSide === "Both" ? "COMBINED FRONT & BACKSIDE DATA" : "OLD NIC BACKSIDE DATA"}]`);
      lines.push(`Name (නම)             : ${f.name}${f.name_native ? " | " + f.name_native : ""}`);
      lines.push(`Date of Birth (උපත)   : ${f.date_of_birth}`);
      lines.push(`Birth Place           : ${f.birth_place}`);
      lines.push(`Sex (ස්ත්‍රී / පුරුෂ)      : ${f.sex}`);
      lines.push(`ID / Serial No        : ${f.id_card_no}`);
      if (f.date_of_issue) {
        lines.push(`Date of Issue         : ${f.date_of_issue}`);
      }
      lines.push(`Address (පදිංචිය)      : ${f.address}${f.address_native ? " | " + f.address_native : ""}`);
    }
    rawTextBlock.value = lines.join("\n");
  }
}

[
  fieldName,
  fieldNameNative,
  fieldDob,
  fieldBirthPlace,
  fieldSex,
  fieldIdNo,
  fieldDateOfIssue,
  fieldAddress,
  fieldAddressNative,
].forEach((input) => {
  if (input) {
    input.addEventListener("input", updateTextSummaryBlock);
  }
});

document.querySelectorAll('input[name="textFormat"]').forEach((radio) => {
  radio.addEventListener("change", updateTextSummaryBlock);
});

document.querySelectorAll(".btn-copy, .btn-inline-copy").forEach((btn) => {
  btn.addEventListener("click", () => {
    const targetId = btn.getAttribute("data-copy-target");
    const input = document.getElementById(targetId);
    if (input) {
      copyToClipboard(input.value.trim(), `Copied: ${input.value.trim()}`);
    }
  });
});

copySheetRowBtn.addEventListener("click", () => {
  const f = getCurrentFields();
  copyToClipboard(
    formatTsvRow(f, true),
    `Copied filtered (${getEffectiveSideView()}) row! Press Ctrl+V in Excel or Google Sheets.`
  );
});

copyTextBlockBtn.addEventListener("click", () => {
  copyToClipboard(rawTextBlock.value, "Copied text summary!");
});

function clearExtractedFormFields() {
  if (fieldName) fieldName.value = "";
  if (fieldNameNative) fieldNameNative.value = "";
  if (fieldDob) fieldDob.value = "";
  if (fieldBirthPlace) fieldBirthPlace.value = "";
  if (fieldSex) fieldSex.value = "";
  if (fieldIdNo) fieldIdNo.value = "";
  if (fieldDateOfIssue) fieldDateOfIssue.value = "";
  if (fieldAddress) fieldAddress.value = "";
  if (fieldAddressNative) fieldAddressNative.value = "";
  if (sexNativeHint) sexNativeHint.textContent = "";
  if (dobVerifyBadge) dobVerifyBadge.textContent = "";
  if (sexVerifyBadge) sexVerifyBadge.textContent = "";
  if (nicFormatBadge) nicFormatBadge.textContent = "";
  if (nicConversionHint) nicConversionHint.classList.add("hidden");
  if (docTypeBadge) {
    docTypeBadge.textContent = "Ready to Scan";
    docTypeBadge.className = "status-pill status-neutral";
  }
  if (cardSideBadge) {
    cardSideBadge.textContent = "Waiting for Image";
    cardSideBadge.className = "verify-tag";
  }
  if (warningsBox) warningsBox.classList.add("hidden");
  if (rawTextBlock) rawTextBlock.value = "";
}

function handleNewImageFile(file, sampleId = null) {
  if (!file) return;
  // Clear previous details immediately so old card data never lingers
  clearExtractedFormFields();
  state.currentFile = file;
  state.currentSampleId = sampleId;
  state.rotation = 0;

  if (fileNameLabel) {
    fileNameLabel.textContent = file.name || "NIC image";
  }
  if (file.type === "application/pdf" || (file.name && file.name.toLowerCase().endsWith(".pdf"))) {
    if (previewImage) previewImage.classList.add("hidden");
    if (previewPlaceholder) {
      previewPlaceholder.textContent = `PDF Document Loaded: ${file.name}`;
      previewPlaceholder.classList.remove("hidden");
    }
  } else {
    if (previewImage) {
      if (previewImage.src && previewImage.src.startsWith("blob:")) {
        URL.revokeObjectURL(previewImage.src);
      }
      const objectUrl = URL.createObjectURL(file);
      previewImage.src = objectUrl;
      previewImage.style.transform = "rotate(0deg)";
      previewImage.classList.remove("hidden");
    }
    if (previewPlaceholder) {
      previewPlaceholder.classList.add("hidden");
    }
  }
  if (previewHeading) previewHeading.classList.remove("hidden");
  if (previewContainer) previewContainer.classList.remove("hidden");

  runFrontScan(true);
}

// Drop zone and file input handlers
// Clicking browseFileBtn (which is a <label for="fileInput">) natively triggers file picker
// Clicking dropZone outside buttons also triggers fileInput
dropZone.addEventListener("click", (e) => {
  if (e.target.closest("#takePhotoBtn") || e.target.closest("#browseFileBtn")) {
    return;
  }
  fileInput.click();
});

dropZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    fileInput.click();
  }
});

if (browseFileBtn) {
  browseFileBtn.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
}

if (takePhotoBtn) {
  takePhotoBtn.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    openCameraModal();
  });
}

// Reset file input value on click so selecting the exact same file fires the change event
fileInput.addEventListener("click", () => {
  fileInput.value = "";
});

fileInput.addEventListener("change", (e) => {
  const files = e.target.files || fileInput.files;
  if (files && files.length > 0) {
    handleNewImageFile(files[0], null);
  }
});

if (cameraInput) {
  cameraInput.addEventListener("click", () => {
    cameraInput.value = "";
  });
  cameraInput.addEventListener("change", (e) => {
    const files = e.target.files || cameraInput.files;
    if (files && files.length > 0) {
      handleNewImageFile(files[0], null);
    }
  });
}

/* LIVE CAMERA MODAL FUNCTIONS */
async function openCameraModal() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    // If WebRTC camera is unavailable or restricted by browser/HTTP, use native camera input directly
    if (cameraInput) {
      cameraInput.click();
    } else {
      showToast("Camera access not supported on this browser. Please use browse file.");
    }
    return;
  }

  if (cameraModal) cameraModal.classList.remove("hidden");
  if (cameraLoadingSpinner) cameraLoadingSpinner.classList.remove("hidden");
  await startCameraStream();
}

async function startCameraStream() {
  stopCameraStream();
  if (cameraLoadingSpinner) cameraLoadingSpinner.classList.remove("hidden");

  const constraints = {
    video: {
      facingMode: { ideal: currentFacingMode },
      width: { ideal: 1920, min: 1280 },
      height: { ideal: 1080, min: 720 },
    },
    audio: false,
  };

  try {
    cameraStream = await navigator.mediaDevices.getUserMedia(constraints);
    if (cameraVideo) {
      cameraVideo.srcObject = cameraStream;
      await cameraVideo.play();
    }
    if (cameraLoadingSpinner) cameraLoadingSpinner.classList.add("hidden");
  } catch (err) {
    console.warn("Direct live camera stream failed, falling back to device camera input:", err);
    if (cameraLoadingSpinner) cameraLoadingSpinner.classList.add("hidden");
    closeCameraModal();
    if (cameraInput) {
      cameraInput.click();
    } else {
      showToast("Camera permission denied or camera unavailable. Please upload a photo.");
    }
  }
}

function stopCameraStream() {
  if (cameraStream) {
    cameraStream.getTracks().forEach((track) => track.stop());
    cameraStream = null;
  }
  if (cameraVideo) {
    cameraVideo.srcObject = null;
  }
}

function closeCameraModal() {
  stopCameraStream();
  if (cameraModal) cameraModal.classList.add("hidden");
}

function snapPhotoFromCamera() {
  if (!cameraVideo || !cameraVideo.videoWidth) {
    showToast("Camera is initializing, please wait...");
    return;
  }

  const width = cameraVideo.videoWidth;
  const height = cameraVideo.videoHeight;
  cameraCanvas.width = width;
  cameraCanvas.height = height;

  const ctx = cameraCanvas.getContext("2d");
  ctx.drawImage(cameraVideo, 0, 0, width, height);

  cameraCanvas.toBlob(
    (blob) => {
      if (!blob) {
        showToast("Could not snap photo. Please try again.");
        return;
      }
      closeCameraModal();
      const file = new File([blob], `id_card_photo_${Date.now()}.jpg`, { type: "image/jpeg" });
      handleNewImageFile(file, null);
      showToast("📸 Photo captured! Scanning ID card...");
    },
    "image/jpeg",
    0.95
  );
}

if (closeCameraBtn) closeCameraBtn.addEventListener("click", closeCameraModal);
if (cameraBackdrop) cameraBackdrop.addEventListener("click", closeCameraModal);
if (snapPhotoBtn) snapPhotoBtn.addEventListener("click", snapPhotoFromCamera);
if (switchCameraBtn) {
  switchCameraBtn.addEventListener("click", async () => {
    currentFacingMode = currentFacingMode === "environment" ? "user" : "environment";
    await startCameraStream();
    showToast(`Camera switched to ${currentFacingMode === "environment" ? "rear" : "front"}.`);
  });
}
if (useDeviceCameraBtn) {
  useDeviceCameraBtn.addEventListener("click", () => {
    closeCameraModal();
    if (cameraInput) cameraInput.click();
  });
}

dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  e.stopPropagation();
  dropZone.classList.add("drag-over");
});

dropZone.addEventListener("dragleave", (e) => {
  e.preventDefault();
  e.stopPropagation();
  dropZone.classList.remove("drag-over");
});

dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  e.stopPropagation();
  dropZone.classList.remove("drag-over");
  const files = e.dataTransfer?.files;
  if (files && files.length > 0) {
    handleNewImageFile(files[0], null);
  }
});

// Window level fallback to prevent browser from navigating away on drag-and-drop
window.addEventListener("dragover", (e) => {
  e.preventDefault();
});

window.addEventListener("drop", (e) => {
  if (!e.target.closest("#dropZone")) {
    e.preventDefault();
    const files = e.dataTransfer?.files;
    if (files && files.length > 0) {
      handleNewImageFile(files[0], null);
    }
  }
});

window.addEventListener("paste", (e) => {
  const items = e.clipboardData?.items;
  if (!items) return;
  for (const item of items) {
    if (item.type.startsWith("image/") || item.type === "application/pdf") {
      const blob = item.getAsFile();
      if (blob) {
        handleNewImageFile(blob, null);
        break;
      }
    }
  }
});

document.querySelectorAll("[data-sample]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const sampleId = btn.getAttribute("data-sample");
    try {
      const res = await fetch(`/api/sample-card/${sampleId}.jpg`);
      const blob = await res.blob();
      const file = new File([blob], `${sampleId}.jpg`, { type: "image/jpeg" });
      handleNewImageFile(file, sampleId);
    } catch {
      showToast("Could not load sample card.");
    }
  });
});

rotateBtn.addEventListener("click", () => {
  if (!state.currentFile) return;
  state.rotation = (state.rotation + 90) % 360;
  previewImage.style.transform = `rotate(${state.rotation}deg)`;
  runFrontScan(false);
});

rescanBtn.addEventListener("click", () => {
  if (!state.currentFile) return;
  runFrontScan(false);
});

if (clearPreviewBtn) {
  clearPreviewBtn.addEventListener("click", () => {
    state.activeScanId += 1;
    if (state.abortController) {
      state.abortController.abort();
      state.abortController = null;
    }
    if (scanOverlay) scanOverlay.classList.add("hidden");
    state.currentFile = null;
    state.currentSampleId = null;
    state.rotation = 0;
    if (previewHeading) {
      previewHeading.classList.add("hidden");
    }
    if (previewContainer) {
      previewContainer.classList.add("hidden");
    }
    previewImage.src = "";
    previewImage.classList.add("hidden");
    if (previewPlaceholder) {
      previewPlaceholder.textContent = "NIC Image Here";
      previewPlaceholder.classList.remove("hidden");
    }
    fileNameLabel.textContent = "NIC image";
    clearExtractedFormFields();
    docTypeBadge.textContent = "Ready to Scan";
    docTypeBadge.className = "status-pill status-neutral";
    cardSideBadge.textContent = "Waiting for Image";
    cardSideBadge.className = "verify-tag";
    fileInput.value = "";
    if (cameraInput) cameraInput.value = "";
    showToast("Cleared current ID card.");
  });
}

function loadSelfHostedTesseractScript() {
  if (window.Tesseract) return Promise.resolve(window.Tesseract);
  if (selfHostedOcrScriptPromise) return selfHostedOcrScriptPromise;
  selfHostedOcrScriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/static/ocr/tesseract.min.js";
    script.async = true;
    script.onload = () => (window.Tesseract ? resolve(window.Tesseract) : reject(new Error("OCR engine failed to initialize.")));
    script.onerror = () => reject(new Error("Could not load local OCR engine (/static/ocr/tesseract.min.js)."));
    document.head.appendChild(script);
  });
  return selfHostedOcrScriptPromise;
}

async function getSelfHostedOcrWorker() {
  if (selfHostedOcrWorkerPromise) return selfHostedOcrWorkerPromise;
  selfHostedOcrWorkerPromise = (async () => {
    const Tesseract = await loadSelfHostedTesseractScript();
    const worker = await Tesseract.createWorker("eng", 1, {
      workerPath: "/static/ocr/worker.min.js",
      corePath: "/static/ocr",
      langPath: "/static/ocr",
      workerBlobURL: false,
    });
    return worker;
  })().catch((err) => {
    selfHostedOcrWorkerPromise = null;
    throw err;
  });
  return selfHostedOcrWorkerPromise;
}

async function prepareImageBlobForOcr(file, rotationDegrees) {
  const rot = ((rotationDegrees % 360) + 360) % 360;
  if (rot === 0 && !file.type?.includes("pdf")) {
    return file;
  }
  return new Promise((resolve) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      try {
        const canvas = document.createElement("canvas");
        const swap = rot === 90 || rot === 270;
        canvas.width = swap ? img.naturalHeight : img.naturalWidth;
        canvas.height = swap ? img.naturalWidth : img.naturalHeight;
        const ctx = canvas.getContext("2d");
        ctx.translate(canvas.width / 2, canvas.height / 2);
        ctx.rotate((rot * Math.PI) / 180);
        ctx.drawImage(img, -img.naturalWidth / 2, -img.naturalHeight / 2);
        URL.revokeObjectURL(url);
        canvas.toBlob((blob) => resolve(blob || file), "image/jpeg", 0.92);
      } catch {
        URL.revokeObjectURL(url);
        resolve(file);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      resolve(file);
    };
    img.src = url;
  });
}

async function runSelfHostedOcrAndParse(file, rotationDegrees, signal) {
  const ocrInput = await prepareImageBlobForOcr(file, rotationDegrees);
  const worker = await getSelfHostedOcrWorker();

  const timeoutMs = 25000;
  const recognized = await Promise.race([
    worker.recognize(ocrInput),
    new Promise((_, reject) => setTimeout(() => reject(new Error("Built-in OCR timed out. Please try a clearer image or add a Gemini API key in AI Settings.")), timeoutMs)),
  ]);

  const rawText = recognized?.data?.text || "";
  const imgHeight = Math.max(1, recognized?.data?.blocks?.[0]?.bbox?.y1 || 1000);
  const lines = (recognized?.data?.lines || [])
    .map((l) => ({
      text: (l.text || "").trim(),
      confidence: typeof l.confidence === "number" ? l.confidence / 100.0 : 0.8,
      y_norm: l.bbox ? l.bbox.y0 / imgHeight : 0.5,
    }))
    .filter((l) => l.text.length > 0);

  const parseForm = new FormData();
  parseForm.append("ocr_text", rawText);
  parseForm.append("ocr_lines", JSON.stringify(lines));
  parseForm.append("rotation", String(rotationDegrees));
  parseForm.append("image", file);

  const parseRes = await fetch("/api/parse-ocr", {
    method: "POST",
    body: parseForm,
    signal,
  });

  if (!parseRes.ok) {
    const errData = await parseRes.json().catch(() => ({}));
    throw new Error(errData.detail || `OCR parsing failed (${parseRes.status})`);
  }

  return await parseRes.json();
}

async function runFrontScan(autoAddRow = true) {
  if (!state.currentFile) return;

  // Cancel any previous in-flight scan so stale responses never overwrite a new card
  state.activeScanId += 1;
  const myScanId = state.activeScanId;
  if (state.abortController) {
    state.abortController.abort();
  }
  state.abortController = typeof AbortController !== "undefined" ? new AbortController() : null;
  const signal = state.abortController ? state.abortController.signal : undefined;

  const targetFile = state.currentFile;
  const targetRotation = state.rotation;
  const startPerf = performance.now();

  scanOverlay.classList.remove("hidden");
  docTypeBadge.textContent = "Scanning...";
  docTypeBadge.className = "status-pill status-neutral";
  warningsBox.classList.add("hidden");

  const formData = new FormData();
  formData.append("image", targetFile);
  formData.append("rotation", String(targetRotation));

  const userKey = apiKeyInput.value.trim();
  if (userKey) {
    formData.append("api_key", userKey);
  }
  if (state.currentSampleId) {
    formData.append("sample_id", state.currentSampleId);
  }

  try {
    const res = await fetch("/api/scan-front", {
      method: "POST",
      body: formData,
      signal,
    });

    if (myScanId !== state.activeScanId) return;

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Scan failed (${res.status})`);
    }

    let result = await res.json();
    if (myScanId !== state.activeScanId) return;

    // On MonsterASP.NET, if an unseen brand-new card is uploaded without a Gemini API key,
    // automatically run our self-hosted local WASM OCR (/static/ocr/) and parse with the trained NIC engine!
    if (result.needs_client_ocr && !targetFile.type?.includes("pdf")) {
      docTypeBadge.textContent = "Reading Text (Built-in OCR)...";
      try {
        const ocrParsed = await runSelfHostedOcrAndParse(targetFile, targetRotation, signal);
        if (myScanId !== state.activeScanId) return;
        ocrParsed.processing_time_ms = Math.max(1, Math.round(performance.now() - startPerf));
        result = ocrParsed;
      } catch (ocrErr) {
        if (ocrErr?.name === "AbortError" || myScanId !== state.activeScanId) return;
        result.warnings = [
          ...(result.warnings || []),
          ocrErr.message || "Built-in OCR could not read this image. Paste a Gemini API Key in 'AI Settings' for full AI extraction.",
        ];
      }
    }

    if (myScanId !== state.activeScanId) return;
    populateExtractedData(result, autoAddRow);
  } catch (err) {
    if (err?.name === "AbortError" || myScanId !== state.activeScanId) return;
    warningsBox.textContent = err.message || "Failed to scan ID card image.";
    warningsBox.classList.remove("hidden");
    docTypeBadge.textContent = "Scan Error";
    docTypeBadge.className = "status-pill status-warn";
  } finally {
    if (myScanId === state.activeScanId) {
      scanOverlay.classList.add("hidden");
    }
  }
}

function populateExtractedData(result, autoAddRow) {
  state.detectedSide = result.card_side || "Front";
  state.detectedDocType = result.document_type || "Smart NIC";
  // Reset filter to auto on each new scan so side-filtering happens automatically
  state.sideFilterMode = "auto";
  document.querySelectorAll("[data-side-filter]").forEach((b) => {
    b.classList.toggle("active", b.getAttribute("data-side-filter") === "auto");
  });

  fieldName.value = result.name || "";
  fieldNameNative.value = result.name_native || "";
  fieldDob.value = result.date_of_birth || "";
  fieldBirthPlace.value = result.birth_place || "";
  fieldSex.value = result.sex
    ? result.sex_native
      ? `${result.sex} (${result.sex_native})`
      : result.sex
    : "";
  fieldIdNo.value = result.id_card_no || "";
  if (fieldDateOfIssue) {
    fieldDateOfIssue.value = result.date_of_issue || "";
  }
  fieldAddress.value = result.address || "";
  fieldAddressNative.value = result.address_native || "";

  if (result.sex_native) {
    sexNativeHint.textContent = `Sinhala: ${result.sex_native}`;
  } else {
    sexNativeHint.textContent = "";
  }

  cardSideBadge.textContent =
    result.card_side === "Both"
      ? "Front & Back Combined"
      : result.card_side === "Back"
      ? `${result.document_type}`
      : "Front Side Only";
  cardSideBadge.className = "verify-tag verified";

  docTypeBadge.textContent = `${result.document_type || "ID Card"} • ${result.card_side} (${result.processing_time_ms} ms)`;
  docTypeBadge.className = "status-pill status-ok";

  applySideFilterUI();
  applyNicDecodeBadges(result.nic_decode, result.card_side, result.document_type);

  if (result.warnings && result.warnings.length > 0) {
    warningsBox.innerHTML = result.warnings.map((w) => `&bull; ${escapeHtml(w)}`).join("<br>");
    warningsBox.classList.remove("hidden");
  } else {
    warningsBox.classList.add("hidden");
  }

  updateTextSummaryBlock();

  if (
    autoAddRow &&
    (result.name ||
      result.name_native ||
      result.id_card_no ||
      result.date_of_birth ||
      result.address ||
      result.birth_place)
  ) {
    addOrMergeRowIntoSheetTable(getCurrentFields());
  }
}

function applyNicDecodeBadges(nicDecode, cardSide = "Front", docType = "") {
  if (cardSide === "Back") {
    if (docType === "Smart NIC (Backside)") {
      dobVerifyBadge.textContent = "Front Side Only";
      dobVerifyBadge.className = "verify-tag";
      sexVerifyBadge.textContent = "Front Side Only";
      sexVerifyBadge.className = "verify-tag";
      nicFormatBadge.textContent = fieldIdNo.value.trim() ? "Backside Serial Code" : "";
      nicFormatBadge.className = fieldIdNo.value.trim() ? "verify-tag verified" : "verify-tag";
    } else {
      dobVerifyBadge.textContent = fieldDob.value ? "උපත Extracted" : "";
      dobVerifyBadge.className = fieldDob.value ? "verify-tag verified" : "verify-tag";
      sexVerifyBadge.textContent = fieldSex.value ? "ස්ත්‍රී/පුරුෂ Detected" : "";
      sexVerifyBadge.className = fieldSex.value ? "verify-tag verified" : "verify-tag";
      nicFormatBadge.textContent = fieldIdNo.value.trim() ? "Backside Serial No" : "";
      nicFormatBadge.className = fieldIdNo.value.trim() ? "verify-tag verified" : "verify-tag";
    }
    nicConversionHint.classList.add("hidden");
    return;
  }

  if (!nicDecode || !nicDecode.is_valid) {
    dobVerifyBadge.textContent = fieldDob.value ? "Extracted" : "";
    dobVerifyBadge.className = fieldDob.value ? "verify-tag verified" : "verify-tag";
    sexVerifyBadge.textContent = fieldSex.value ? "Extracted" : "";
    sexVerifyBadge.className = fieldSex.value ? "verify-tag verified" : "verify-tag";
    nicFormatBadge.textContent = fieldIdNo.value.trim() ? "Unverified Format" : "";
    nicFormatBadge.className = fieldIdNo.value.trim() ? "verify-tag invalid" : "verify-tag";
    nicConversionHint.classList.add("hidden");
    return;
  }

  nicFormatBadge.textContent = nicDecode.nic_format;
  nicFormatBadge.className = "verify-tag verified";

  if (fieldDob.value && nicDecode.derived_dob && fieldDob.value !== nicDecode.derived_dob) {
    dobVerifyBadge.textContent = "DOB Mismatch";
    dobVerifyBadge.className = "verify-tag invalid";
  } else {
    dobVerifyBadge.textContent = "NIC Verified";
    dobVerifyBadge.className = "verify-tag verified";
  }

  const displayedSex = (fieldSex.value || "").toLowerCase();
  const expectedSex = (nicDecode.derived_sex || "").toLowerCase();
  if (expectedSex && displayedSex && !displayedSex.startsWith(expectedSex)) {
    sexVerifyBadge.textContent = `NIC says ${nicDecode.derived_sex}`;
    sexVerifyBadge.className = "verify-tag invalid";
  } else {
    sexVerifyBadge.textContent = "NIC Verified";
    sexVerifyBadge.className = "verify-tag verified";
  }

  const hints = [];
  if (nicDecode.age !== null && nicDecode.age !== undefined) {
    hints.push(`Age: ${nicDecode.age} yrs`);
  }
  if (nicDecode.nic_format.startsWith("Old") && nicDecode.converted_12_digit_nic) {
    hints.push(`12-Digit Smart NIC Equivalent: ${nicDecode.converted_12_digit_nic}`);
  } else if (nicDecode.nic_format.startsWith("New") && nicDecode.converted_old_nic) {
    hints.push(`Old 9-Digit NIC Equivalent: ${nicDecode.converted_old_nic}`);
  }

  if (hints.length > 0) {
    nicConversionHint.textContent = hints.join(" • ");
    nicConversionHint.classList.remove("hidden");
  } else {
    nicConversionHint.classList.add("hidden");
  }
}

decodeNicBtn.addEventListener("click", async () => {
  const rawNic = fieldIdNo.value.trim();
  if (!rawNic) {
    showToast("Enter an ID Card / NIC number first.");
    return;
  }
  try {
    const res = await fetch("/api/decode-nic", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nic_number: rawNic }),
    });
    const decoded = await res.json();
    if (decoded.is_valid) {
      fieldIdNo.value = decoded.cleaned_nic || rawNic;
      fieldDob.value = decoded.derived_dob || fieldDob.value;
      fieldSex.value = decoded.derived_sex || fieldSex.value;
      applyNicDecodeBadges(decoded, "Front", state.detectedDocType);
      updateTextSummaryBlock();
      showToast("NIC verified! Date of Birth & Sex updated from NIC number.");
    } else {
      applyNicDecodeBadges(decoded, "Front", state.detectedDocType);
      showToast(decoded.notes?.[0] || "Invalid Sri Lankan NIC format.");
    }
  } catch {
    showToast("Could not verify NIC number.");
  }
});

addToSheetQueueBtn.addEventListener("click", () => {
  const f = getCurrentFields();
  if (!f.name && !f.name_native && !f.id_card_no && !f.date_of_birth && !f.address && !f.birth_place) {
    showToast("Scan or enter ID card details before adding to the table.");
    return;
  }
  addOrMergeRowIntoSheetTable(f);
  showToast("Added to Scanned ID Cards Sheet List!");
});

/**
 * If the user just scanned a Front Side card and immediately scans the Backside of that card
 * (or vice versa), automatically offer/support merging or adding so the table has complete rows!
 */
function addOrMergeRowIntoSheetTable(newRow) {
  state.rows.push({ ...newRow });
  renderSheetTable();
}

// "+ Add Empty Row" button so user can add custom rows directly in Table View
if (addBlankRowBtn) {
  addBlankRowBtn.addEventListener("click", () => {
    state.rows.push({
      side: "Manual",
      document_type: "Manual Entry",
      name: "",
      name_native: "",
      date_of_birth: "",
      birth_place: "",
      sex: "",
      id_card_no: "",
      date_of_issue: "",
      address: "",
      address_native: "",
    });
    renderSheetTable();
    showToast("Added a new editable row to the table.");
  });
}

// "Merge Last Front + Back Row" button: combines a Front row and a Backside row into 1 complete row
if (mergeLastFrontBackBtn) {
  mergeLastFrontBackBtn.addEventListener("click", () => {
    if (state.rows.length < 2) {
      showToast("Scan both a Front image and a Backside image first to merge them.");
      return;
    }
    const r2 = state.rows.pop();
    const r1 = state.rows.pop();
    const combinedId =
      r1.id_card_no && r2.id_card_no && r1.id_card_no !== r2.id_card_no
        ? `${r1.id_card_no} (${r2.id_card_no})`
        : r1.id_card_no || r2.id_card_no;

    const merged = {
      side: "Both",
      document_type: "Combined (Front & Back)",
      name: r1.name || r2.name,
      name_native: r1.name_native || r2.name_native,
      date_of_birth: r1.date_of_birth || r2.date_of_birth,
      birth_place: r1.birth_place || r2.birth_place,
      sex: r1.sex || r2.sex,
      id_card_no: combinedId,
      date_of_issue: r1.date_of_issue || r2.date_of_issue,
      address: r1.address || r2.address,
      address_native: r1.address_native || r2.address_native,
    };
    state.rows.push(merged);
    renderSheetTable();
    showToast("Merged last 2 rows (Front + Backside) into a single complete record!");
  });
}

function formatCombinedField(primary, nativeVal) {
  const p = String(primary || "").trim();
  const n = String(nativeVal || "").trim();
  if (!p) return n;
  if (!n) return p;
  if (p === n || p.includes(`(${n})`) || p.includes(n)) {
    return p;
  }
  return `${p} (${n})`;
}

function splitCombinedField(rawValue, existingNative) {
  let cleaned = String(rawValue || "").replace(/\s+/g, " ").trim();
  const prevNative = String(existingNative || "").trim();

  // If the exact existing native text appears in trailing parentheses (even repeated), peel it off cleanly
  if (prevNative) {
    const parenNative = `(${prevNative})`;
    let peeled = false;
    while (cleaned.endsWith(parenNative)) {
      cleaned = cleaned.slice(0, -parenNative.length).trim();
      peeled = true;
    }
    if (peeled) {
      return { primary: cleaned, native: prevNative };
    }
  }

  // Otherwise check for a trailing parenthesized Sinhala/Tamil native segment
  const m = cleaned.match(/^(.*?)\s*\(([^()]*[\u0D80-\u0DFF\u0B80-\u0BFF][^()]*)\)\s*$/);
  if (m) {
    return { primary: m[1].trim(), native: m[2].trim() };
  }

  // Purely Sinhala/Tamil entry (no English letters)
  if (/[\u0D80-\u0DFF\u0B80-\u0BFF]/.test(cleaned) && !/[A-Za-z]/.test(cleaned)) {
    return { primary: "", native: cleaned };
  }

  // Purely English (or user manually removed the native part)
  return { primary: cleaned, native: "" };
}

function renderSheetTable() {
  rowCountLabel.textContent = String(state.rows.length);

  const totalDisplayRows = Math.max(5, state.rows.length);
  const htmlRows = [];

  for (let idx = 0; idx < totalDisplayRows; idx++) {
    const numStr = String(idx + 1).padStart(2, "0") + ".";
    const r = state.rows[idx];
    if (r) {
      const displayName = formatCombinedField(r.name, r.name_native);
      const displayAddress = formatCombinedField(r.address, r.address_native);
      const sideBadgeText =
        r.side === "Both" ? "Front & Back" : r.side === "Back" ? "Backside" : r.side || "Front";

      htmlRows.push(`
        <tr class="data-row">
          <th scope="row">${numStr}</th>
          <td><span class="verify-tag verified">${escapeHtml(sideBadgeText)}</span></td>
          <td>
            <div class="cell-with-copy">
              <span class="cell-val" contenteditable="true" onblur="updateTableCell(${idx}, 'name', this.innerText)">${escapeHtml(displayName)}</span>
              <button type="button" class="btn-cell-copy" onclick="copyTableCell(${idx}, 'name')" title="Copy Name">&#128203;</button>
            </div>
          </td>
          <td>
            <div class="cell-with-copy">
              <span class="cell-val" contenteditable="true" onblur="updateTableCell(${idx}, 'date_of_birth', this.innerText)">${escapeHtml(r.date_of_birth)}</span>
              <button type="button" class="btn-cell-copy" onclick="copyTableCell(${idx}, 'date_of_birth')" title="Copy Date of Birth">&#128203;</button>
            </div>
          </td>
          <td>
            <div class="cell-with-copy">
              <span class="cell-val" contenteditable="true" onblur="updateTableCell(${idx}, 'birth_place', this.innerText)">${escapeHtml(r.birth_place || "")}</span>
              <button type="button" class="btn-cell-copy" onclick="copyTableCell(${idx}, 'birth_place')" title="Copy Birth Place">&#128203;</button>
            </div>
          </td>
          <td>
            <div class="cell-with-copy">
              <span class="cell-val" contenteditable="true" onblur="updateTableCell(${idx}, 'sex', this.innerText)">${escapeHtml(r.sex)}</span>
              <button type="button" class="btn-cell-copy" onclick="copyTableCell(${idx}, 'sex')" title="Copy Sex">&#128203;</button>
            </div>
          </td>
          <td>
            <div class="cell-with-copy">
              <span class="cell-val" contenteditable="true" onblur="updateTableCell(${idx}, 'id_card_no', this.innerText)"><code>${escapeHtml(r.id_card_no)}</code></span>
              <button type="button" class="btn-cell-copy" onclick="copyTableCell(${idx}, 'id_card_no')" title="Copy ID Card No">&#128203;</button>
            </div>
          </td>
          <td>
            <div class="cell-with-copy">
              <span class="cell-val" contenteditable="true" onblur="updateTableCell(${idx}, 'date_of_issue', this.innerText)">${escapeHtml(r.date_of_issue || "")}</span>
              <button type="button" class="btn-cell-copy" onclick="copyTableCell(${idx}, 'date_of_issue')" title="Copy Date of Issue">&#128203;</button>
            </div>
          </td>
          <td>
            <div class="cell-with-copy">
              <span class="cell-val" contenteditable="true" onblur="updateTableCell(${idx}, 'address', this.innerText)">${escapeHtml(displayAddress)}</span>
              <button type="button" class="btn-cell-copy" onclick="copyTableCell(${idx}, 'address')" title="Copy Address">&#128203;</button>
            </div>
          </td>
          <td class="td-actions">
            <button type="button" class="btn-table-case" onclick="formatRowTitleCase(${idx})" title="Capitalize first letter of each word (e.g. Kamal Kumara, Kurunegala, Male, 156 Purwarama Road)">Aa TITLE</button>
            <button type="button" class="btn-table-upper" onclick="formatRowUpperCase(${idx})" title="Undo Title Case / Convert back to ALL CAPITAL letters (e.g. KAMAL KUMARA)">&#8634; AA CAPS</button>
            <button type="button" class="btn-table-copy" onclick="copySingleTableRow(${idx})">COPY ROW</button>
            <button type="button" class="btn-table-remove" onclick="removeTableRow(${idx})">REMOVE</button>
          </td>
        </tr>
      `);
    } else {
      htmlRows.push(`
        <tr class="empty-row">
          <th scope="row">${numStr}</th>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td class="td-actions"></td>
        </tr>
      `);
    }
  }

  if (state.rows.length === 0) {
    htmlRows.unshift(`
      <tr class="empty-card-placeholder">
        <td colspan="10" class="empty-card-message">
          No ID cards added to sheet list yet. Upload an ID card or tap <strong>+ Add Empty Row</strong>.
        </td>
      </tr>
    `);
  }

  sheetTableBody.innerHTML = htmlRows.join("");
}

function toTitleCaseEnglish(str) {
  if (!str) return "";
  // Capitalize the first letter of each Latin word while keeping Sinhala/Tamil Unicode & numbers untouched
  return String(str).replace(/[A-Za-z]+/g, (word) => {
    return word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
  });
}

function applyTitleCaseToRowObj(r) {
  if (!r) return;
  if (r.name) {
    const splitName = splitCombinedField(r.name, r.name_native);
    r.name = toTitleCaseEnglish(splitName.primary);
    if (splitName.native) r.name_native = splitName.native;
  }
  if (r.birth_place) r.birth_place = toTitleCaseEnglish(r.birth_place);
  if (r.sex) r.sex = toTitleCaseEnglish(r.sex);
  if (r.address) {
    const splitAddr = splitCombinedField(r.address, r.address_native);
    r.address = toTitleCaseEnglish(splitAddr.primary);
    if (splitAddr.native) r.address_native = splitAddr.native;
  }
  // Note: id_card_no, date_of_birth, date_of_issue, name_native, and address_native are preserved as-is!
}

window.formatRowTitleCase = function (idx) {
  const r = state.rows[idx];
  if (!r) return;
  applyTitleCaseToRowObj(r);
  renderSheetTable();
  showToast(`Formatted Row #${idx + 1} to Title Case (e.g. Kamal Kumara).`);
};

if (titleCaseAllBtn) {
  titleCaseAllBtn.addEventListener("click", () => {
    if (state.rows.length === 0) {
      showToast("No rows in the table to format yet.");
      return;
    }
    state.rows.forEach((r) => applyTitleCaseToRowObj(r));
    renderSheetTable();
    showToast(`Formatted all ${state.rows.length} row(s) to Title Case!`);
  });
}

function toUpperCaseEnglish(str) {
  if (!str) return "";
  // Uppercase only ASCII/Latin letter runs so Sinhala/Tamil Unicode & numbers stay 100% untouched
  return String(str).replace(/[A-Za-z]+/g, (word) => word.toUpperCase());
}

function applyUpperCaseToRowObj(r) {
  if (!r) return;
  if (r.name) {
    const splitName = splitCombinedField(r.name, r.name_native);
    r.name = toUpperCaseEnglish(splitName.primary);
    if (splitName.native) r.name_native = splitName.native;
  }
  if (r.birth_place) r.birth_place = toUpperCaseEnglish(r.birth_place);
  if (r.sex) r.sex = toUpperCaseEnglish(r.sex);
  if (r.address) {
    const splitAddr = splitCombinedField(r.address, r.address_native);
    r.address = toUpperCaseEnglish(splitAddr.primary);
    if (splitAddr.native) r.address_native = splitAddr.native;
  }
}

window.formatRowUpperCase = function (idx) {
  const r = state.rows[idx];
  if (!r) return;
  applyUpperCaseToRowObj(r);
  renderSheetTable();
  showToast(`Undid Title Case — Row #${idx + 1} converted to ALL CAPS.`);
};

if (upperCaseAllBtn) {
  upperCaseAllBtn.addEventListener("click", () => {
    if (state.rows.length === 0) {
      showToast("No rows in the table to format yet.");
      return;
    }
    state.rows.forEach((r) => applyUpperCaseToRowObj(r));
    renderSheetTable();
    showToast(`Converted all ${state.rows.length} row(s) back to ALL CAPS!`);
  });
}

function getRowColumnDisplayValue(r, colKey) {
  if (!r) return "";
  if (colKey === "name") {
    return formatCombinedField(r.name, r.name_native);
  }
  if (colKey === "address") {
    return formatCombinedField(r.address, r.address_native);
  }
  return String(r[colKey] || "");
}

const COLUMN_LABELS = {
  name: "Name",
  date_of_birth: "Date of Birth",
  birth_place: "Birth Place",
  sex: "Sex",
  id_card_no: "ID Card No",
  date_of_issue: "Date of Issue",
  address: "Address",
};

window.copyTableCell = function (idx, colKey) {
  const r = state.rows[idx];
  if (!r) return;
  const val = getRowColumnDisplayValue(r, colKey).trim();
  const label = COLUMN_LABELS[colKey] || colKey;
  if (!val) {
    showToast(`Row #${idx + 1} ${label} is empty.`);
    return;
  }
  copyToClipboard(val, `Copied Row #${idx + 1} ${label}!`);
};

window.copyTableColumn = function (colKey) {
  if (state.rows.length === 0) {
    showToast("No rows in the table to copy yet.");
    return;
  }
  const label = COLUMN_LABELS[colKey] || colKey;
  const colValues = state.rows.map((r) => getRowColumnDisplayValue(r, colKey).trim());
  copyToClipboard(
    colValues.join("\n"),
    `Copied entire ${label} column (${state.rows.length} row${state.rows.length === 1 ? "" : "s"})! Paste into Excel / Google Sheets.`
  );
};

window.updateTableCell = function (idx, field, value) {
  const r = state.rows[idx];
  if (!r) return;
  const cleaned = String(value || "").trim();
  if (field === "name") {
    const split = splitCombinedField(cleaned, r.name_native);
    r.name = split.primary;
    r.name_native = split.native;
    return;
  }
  if (field === "address") {
    const split = splitCombinedField(cleaned, r.address_native);
    r.address = split.primary;
    r.address_native = split.native;
    return;
  }
  r[field] = cleaned;
};

window.copySingleTableRow = function (idx) {
  const r = state.rows[idx];
  if (!r) return;
  copyToClipboard(formatTsvRow(r, false), `Copied Row #${idx + 1} for Excel / Google Sheets!`);
};

window.removeTableRow = function (idx) {
  state.rows.splice(idx, 1);
  renderSheetTable();
};

copyAllRowsBtn.addEventListener("click", () => {
  if (state.rows.length === 0) {
    showToast("No rows in the table to copy yet.");
    return;
  }
  const tsv = state.rows.map((r) => formatTsvRow(r, false)).join("\n");
  copyToClipboard(
    tsv,
    `Copied ${state.rows.length} row(s)! Paste directly into Excel or Google Sheets.`
  );
});

copyAllWithHeadersBtn.addEventListener("click", () => {
  if (state.rows.length === 0) {
    showToast("No rows in the table to copy yet.");
    return;
  }
  const header = [
    "Name (නම)",
    "Date of Birth (උපත)",
    "Birth Place (උපන් ස්ථානය)",
    "Sex (ස්ත්‍රී/පුරුෂ)",
    "ID Card No",
    "Date of Issue (නිකුත් කළ දිනය)",
    "Address (පදිංචිය)",
  ].join("\t");
  const body = state.rows.map((r) => formatTsvRow(r, false)).join("\n");
  copyToClipboard(`${header}\n${body}`, `Copied ${state.rows.length} row(s) with headers!`);
});

downloadCsvBtn.addEventListener("click", () => {
  if (state.rows.length === 0) {
    showToast("No rows in the table to download yet.");
    return;
  }
  const csvEscape = (val) => `"${String(val || "").replace(/"/g, '""')}"`;
  const lines = [
    [
      "Side",
      "Document Type",
      "Name (English)",
      "Name (නම)",
      "Date of Birth (උපත)",
      "Birth Place (උපන් ස්ථානය)",
      "Sex (ස්ත්‍රී/පුරුෂ)",
      "ID Card No",
      "Date of Issue (නිකුත් කළ දිනය)",
      "Address (English)",
      "Address (පදිංචිය)",
    ]
      .map(csvEscape)
      .join(","),
    ...state.rows.map((r) =>
      [
        r.side,
        r.document_type,
        r.name,
        r.name_native,
        r.date_of_birth,
        r.birth_place,
        r.sex,
        r.id_card_no,
        r.date_of_issue,
        r.address,
        r.address_native,
      ]
        .map(csvEscape)
        .join(",")
    ),
  ];
  const blob = new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "sri_lanka_id_card_data.csv";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  showToast("Downloaded sri_lanka_id_card_data.csv!");
});

clearTableBtn.addEventListener("click", () => {
  state.rows = [];
  renderSheetTable();
  showToast("Cleared table list.");
});

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

initApp();
