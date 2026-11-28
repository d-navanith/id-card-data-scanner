/**
 * Frontend controller for the Sri Lanka ID Card Data Scanner.
 * Supports both:
 * 1. Front Side ID Cards (Smart NIC, Old NIC Front, Driving Licence) -> Name, Date of Birth, Sex, ID Card No
 * 2. Old NIC Backside ("නම, ස්ත්‍රී / පුරුෂ, උපත, පදිංචිය") -> Name (En + Si), DOB + Birth Place, Sex (En + Si), Serial No, Address (En + Si)
 */

const state = {
  currentFile: null,
  currentSampleId: null,
  rotation: 0,
  rows: [],
  hasEnvKey: false,
};

// DOM Elements
const apiKeyInput = document.getElementById("apiKeyInput");
const apiKeyStatusBadge = document.getElementById("apiKeyStatusBadge");
const dropZone = document.getElementById("dropZone");
const fileInput = document.getElementById("fileInput");
const previewContainer = document.getElementById("previewContainer");
const previewPlaceholder = document.getElementById("previewPlaceholder");
const previewImage = document.getElementById("previewImage");
const fileNameLabel = document.getElementById("fileNameLabel");
const rotateBtn = document.getElementById("rotateBtn");
const rescanBtn = document.getElementById("rescanBtn");
const scanOverlay = document.getElementById("scanOverlay");

const docTypeBadge = document.getElementById("docTypeBadge");
const warningsBox = document.getElementById("warningsBox");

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
const copyAllRowsBtn = document.getElementById("copyAllRowsBtn");
const copyAllWithHeadersBtn = document.getElementById("copyAllWithHeadersBtn");
const downloadCsvBtn = document.getElementById("downloadCsvBtn");
const clearTableBtn = document.getElementById("clearTableBtn");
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
  renderSheetTable();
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
  renderSheetTable();
});

function getCurrentFields() {
  return {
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

function formatTsvRow(f) {
  const displayName = f.name || f.name_native || "";
  const displayAddress = f.address_native || f.address || "";
  if (displayAddress) {
    return `${displayName}\t${f.date_of_birth}\t${f.sex}\t${f.id_card_no}\t${displayAddress}`;
  }
  return `${displayName}\t${f.date_of_birth}\t${f.sex}\t${f.id_card_no}`;
}

function getSelectedTextFormat() {
  const checked = document.querySelector('input[name="textFormat"]:checked');
  return checked ? checked.value : "tsv";
}

function updateTextSummaryBlock() {
  const f = getCurrentFields();
  const mode = getSelectedTextFormat();
  if (!f.name && !f.name_native && !f.date_of_birth && !f.sex && !f.id_card_no && !f.address && !f.address_native) {
    rawTextBlock.value = "";
    return;
  }

  if (mode === "tsv") {
    rawTextBlock.value = formatTsvRow(f);
  } else {
    const lines = [
      `Name (නම)             : ${f.name}${f.name_native ? " | " + f.name_native : ""}`,
      `Date of Birth (උපත)   : ${f.date_of_birth}${f.birth_place ? " (Birth Place: " + f.birth_place + ")" : ""}`,
      `Sex (ස්ත්‍රී / පුරුෂ)      : ${f.sex}`,
      `ID / Serial No        : ${f.id_card_no}${f.date_of_issue ? " (Issued: " + f.date_of_issue + ")" : ""}`,
    ];
    if (f.address || f.address_native) {
      lines.push(`Address (පදිංචිය)      : ${f.address_native || f.address}${f.address && f.address_native ? " | " + f.address : ""}`);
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
  fieldAddress,
  fieldAddressNative,
].forEach((input) => {
  input.addEventListener("input", updateTextSummaryBlock);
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
  copyToClipboard(formatTsvRow(f), "Copied row! Press Ctrl+V in Excel or Google Sheets.");
});

copyTextBlockBtn.addEventListener("click", () => {
  copyToClipboard(rawTextBlock.value, "Copied text summary!");
});

function handleNewImageFile(file, sampleId = null) {
  if (!file) return;
  state.currentFile = file;
  state.currentSampleId = sampleId;
  state.rotation = 0;

  fileNameLabel.textContent = file.name || "NIC image";
  const objectUrl = URL.createObjectURL(file);
  previewImage.src = objectUrl;
  previewImage.style.transform = "rotate(0deg)";
  previewImage.classList.remove("hidden");
  if (previewPlaceholder) {
    previewPlaceholder.classList.add("hidden");
  }
  previewContainer.classList.remove("hidden");

  runFrontScan(true);
}

dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    fileInput.click();
  }
});

fileInput.addEventListener("change", () => {
  if (fileInput.files && fileInput.files[0]) {
    handleNewImageFile(fileInput.files[0], null);
  }
});

dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropZone.classList.add("drag-over");
});

dropZone.addEventListener("dragleave", () => {
  dropZone.classList.remove("drag-over");
});

dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("drag-over");
  if (e.dataTransfer.files && e.dataTransfer.files[0]) {
    handleNewImageFile(e.dataTransfer.files[0], null);
  }
});

window.addEventListener("paste", (e) => {
  const items = e.clipboardData?.items;
  if (!items) return;
  for (const item of items) {
    if (item.type.startsWith("image/")) {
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

async function runFrontScan(autoAddRow = true) {
  if (!state.currentFile) return;

  scanOverlay.classList.remove("hidden");
  docTypeBadge.textContent = "Scanning...";
  docTypeBadge.className = "status-pill status-neutral";
  warningsBox.classList.add("hidden");

  const formData = new FormData();
  formData.append("image", state.currentFile);
  formData.append("rotation", String(state.rotation));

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
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Scan failed (${res.status})`);
    }

    const result = await res.json();
    populateExtractedData(result, autoAddRow);
  } catch (err) {
    warningsBox.textContent = err.message || "Failed to scan ID card image.";
    warningsBox.classList.remove("hidden");
    docTypeBadge.textContent = "Scan Error";
    docTypeBadge.className = "status-pill status-warn";
  } finally {
    scanOverlay.classList.add("hidden");
  }
}

function populateExtractedData(result, autoAddRow) {
  fieldName.value = result.name || "";
  fieldNameNative.value = result.name_native || "";
  fieldDob.value = result.date_of_birth || "";
  fieldBirthPlace.value = result.birth_place || "";
  fieldSex.value = result.sex ? (result.sex_native ? `${result.sex} (${result.sex_native})` : result.sex) : "";
  fieldIdNo.value = result.id_card_no || "";
  if (fieldDateOfIssue) {
    fieldDateOfIssue.value = result.date_of_issue || "";
  }
  fieldAddress.value = result.address || "";
  fieldAddressNative.value = result.address_native || "";

  if (result.sex_native) {
    sexNativeHint.textContent = `Sinhala: ${result.sex_native} (${result.sex === "Male" ? "ස්ත්‍රී crossed out" : "පුරුෂ crossed out"})`;
  } else {
    sexNativeHint.textContent = "";
  }

  cardSideBadge.textContent = result.card_side === "Back" ? `${result.document_type}` : "Front Side";
  cardSideBadge.className = "verify-tag verified";

  docTypeBadge.textContent = `${result.document_type || "ID Card"} (${result.processing_time_ms} ms)`;
  docTypeBadge.className = "status-pill status-ok";

  applyNicDecodeBadges(result.nic_decode, result.card_side);

  if (result.warnings && result.warnings.length > 0) {
    warningsBox.innerHTML = result.warnings.map((w) => `&bull; ${escapeHtml(w)}`).join("<br>");
    warningsBox.classList.remove("hidden");
  } else {
    warningsBox.classList.add("hidden");
  }

  updateTextSummaryBlock();

  if (autoAddRow && (result.name || result.name_native || result.id_card_no || result.date_of_birth || result.address)) {
    addRowToSheetTable(getCurrentFields());
  }
}

function applyNicDecodeBadges(nicDecode, cardSide = "Front") {
  if (cardSide === "Back") {
    dobVerifyBadge.textContent = "උපත Extracted";
    dobVerifyBadge.className = "verify-tag verified";
    sexVerifyBadge.textContent = "ස්ත්‍රී/පුරුෂ Detected";
    sexVerifyBadge.className = "verify-tag verified";
    nicFormatBadge.textContent = fieldIdNo.value.trim() ? "Backside Serial No" : "";
    nicFormatBadge.className = fieldIdNo.value.trim() ? "verify-tag verified" : "verify-tag";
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
    dobVerifyBadge.textContent = "Card Printed DOB";
    dobVerifyBadge.className = "verify-tag verified";
  } else {
    dobVerifyBadge.textContent = "NIC Verified";
    dobVerifyBadge.className = "verify-tag verified";
  }

  sexVerifyBadge.textContent = "Verified";
  sexVerifyBadge.className = "verify-tag verified";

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
      applyNicDecodeBadges(decoded, "Front");
      updateTextSummaryBlock();
      showToast("NIC verified! Date of Birth & Sex updated from NIC number.");
    } else {
      applyNicDecodeBadges(decoded, "Front");
      showToast(decoded.notes?.[0] || "Invalid Sri Lankan NIC format.");
    }
  } catch {
    showToast("Could not verify NIC number.");
  }
});

addToSheetQueueBtn.addEventListener("click", () => {
  const f = getCurrentFields();
  if (!f.name && !f.name_native && !f.id_card_no && !f.date_of_birth) {
    showToast("Scan or enter ID card details before adding to the table.");
    return;
  }
  addRowToSheetTable(f);
  showToast("Added to Scanned ID Cards Sheet List!");
});

function addRowToSheetTable(row) {
  state.rows.push({ ...row });
  renderSheetTable();
}

function renderSheetTable() {
  rowCountLabel.textContent = String(state.rows.length);

  // Render scanned rows + blank placeholder rows up to at least 5 rows (01. to 05.) matching mockup design
  const totalDisplayRows = Math.max(5, state.rows.length);
  const htmlRows = [];

  for (let idx = 0; idx < totalDisplayRows; idx++) {
    const numStr = String(idx + 1).padStart(2, "0") + ".";
    const r = state.rows[idx];
    if (r) {
      const displayName =
        r.name && r.name_native
          ? `${r.name} (${r.name_native})`
          : r.name || r.name_native || "";
      const displayAddress =
        r.address_native && r.address
          ? `${r.address_native} (${r.address})`
          : r.address_native || r.address || "";
      htmlRows.push(`
        <tr>
          <th scope="row">${numStr}</th>
          <td>${escapeHtml(displayName)}</td>
          <td>${escapeHtml(r.date_of_birth)}</td>
          <td>${escapeHtml(r.sex)}</td>
          <td><code>${escapeHtml(r.id_card_no)}</code></td>
          <td>${escapeHtml(displayAddress)}</td>
          <td class="td-actions">
            <button type="button" class="btn-table-copy" onclick="copySingleTableRow(${idx})">COPY ROW</button>
            <button type="button" class="btn-table-remove" onclick="removeTableRow(${idx})">REMOVE</button>
          </td>
        </tr>
      `);
    } else {
      htmlRows.push(`
        <tr>
          <th scope="row">${numStr}</th>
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

  sheetTableBody.innerHTML = htmlRows.join("");
}

window.copySingleTableRow = function (idx) {
  const r = state.rows[idx];
  if (!r) return;
  copyToClipboard(formatTsvRow(r), `Copied Row #${idx + 1} for Excel / Google Sheets!`);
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
  const tsv = state.rows.map((r) => formatTsvRow(r)).join("\n");
  copyToClipboard(tsv, `Copied ${state.rows.length} row(s)! Paste directly into Excel or Google Sheets.`);
});

copyAllWithHeadersBtn.addEventListener("click", () => {
  if (state.rows.length === 0) {
    showToast("No rows in the table to copy yet.");
    return;
  }
  const header = "Name (නම)\tDate of Birth (උපත)\tSex (ස්ත්‍රී/පුරුෂ)\tID Card No\tAddress (පදිංචිය)";
  const body = state.rows
    .map((r) => {
      const displayName = r.name || r.name_native || "";
      const displayAddress = r.address_native || r.address || "";
      return `${displayName}\t${r.date_of_birth}\t${r.sex}\t${r.id_card_no}\t${displayAddress}`;
    })
    .join("\n");
  copyToClipboard(`${header}\n${body}`, `Copied ${state.rows.length} row(s) with headers!`);
});

downloadCsvBtn.addEventListener("click", () => {
  if (state.rows.length === 0) {
    showToast("No rows in the table to download yet.");
    return;
  }
  const csvEscape = (val) => `"${String(val || "").replace(/"/g, '""')}"`;
  const lines = [
    ["Name (English)", "Name (නම)", "Date of Birth (උපත)", "Sex (ස්ත්‍රී/පුරුෂ)", "ID Card No", "Address (පදිංචිය)", "Address (English)"]
      .map(csvEscape)
      .join(","),
    ...state.rows.map((r) =>
      [r.name, r.name_native, r.date_of_birth, r.sex, r.id_card_no, r.address_native, r.address]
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
