const documentList = document.querySelector("#documentList");
const sourceList = document.querySelector("#sourceList");
const chatMessages = document.querySelector("#chatMessages");
const toast = document.querySelector("#toast");
const appShell = document.querySelector("#appShell");
const fileInput = document.querySelector("#fileInput");
const folderPathInput = document.querySelector("#folderPathInput");
const folderScanDialog = document.querySelector("#folderScanDialog");
const folderScanResult = document.querySelector("#folderScanResult");
const folderScanImportBtn = document.querySelector("#folderScanImportBtn");
const cancelImportJobBtn = document.querySelector("#cancelImportJobBtn");
const duplicateDialog = document.querySelector("#duplicateDialog");
const duplicateResult = document.querySelector("#duplicateResult");
const cleanupDuplicatesBtn = document.querySelector("#cleanupDuplicatesBtn");
const questionInput = document.querySelector("#questionInput");
const healthBadge = document.querySelector("#healthBadge");
const settingsDialog = document.querySelector("#settingsDialog");
const settingsForm = document.querySelector("#settingsForm");
const providerSelect = document.querySelector("#providerSelect");
const baseUrlInput = document.querySelector("#baseUrlInput");
const modelInput = document.querySelector("#modelInput");
const apiKeyInput = document.querySelector("#apiKeyInput");
const persistKeyInput = document.querySelector("#persistKeyInput");
const debugPanelInput = document.querySelector("#debugPanelInput");
const llmTestResult = document.querySelector("#llmTestResult");

const providerPresets = {
  openai: { baseUrl: "https://api.openai.com/v1", model: "gpt-4o-mini" },
  deepseek: { baseUrl: "https://api.deepseek.com/v1", model: "deepseek-chat" },
  openrouter: { baseUrl: "https://openrouter.ai/api/v1", model: "openai/gpt-4o-mini" },
  custom: { baseUrl: "", model: "" },
};
const configStorageKey = "learning-rag-llm-config";
const debugStorageKey = "learning-rag-debug-panel";
const conversationStorageKey = "learning-rag-conversation-id";
const conversationId = getOrCreateConversationId();
const chatHistory = [];
let folderScanData = null;
let activeImportJobId = null;

document.querySelector("#uploadBtn").addEventListener("click", uploadSelectedFile);
document.querySelector("#sampleBtn").addEventListener("click", ingestSampleFile);
document.querySelector("#folderImportBtn").addEventListener("click", ingestFolder);
document.querySelector("#closeFolderScanBtn").addEventListener("click", closeFolderScanDialog);
document.querySelector("#cancelFolderScanBtn").addEventListener("click", closeFolderScanDialog);
folderScanImportBtn.addEventListener("click", importSelectedFolderFiles);
cancelImportJobBtn.addEventListener("click", cancelActiveImportJob);
document.querySelector("#refreshBtn").addEventListener("click", loadDocuments);
document.querySelector("#duplicatesBtn").addEventListener("click", openDuplicateManager);
document.querySelector("#closeDuplicateDialogBtn").addEventListener("click", closeDuplicateManager);
document.querySelector("#cancelDuplicateCleanupBtn").addEventListener("click", closeDuplicateManager);
cleanupDuplicatesBtn.addEventListener("click", cleanupDuplicateDocuments);
document.querySelector("#searchBtn").addEventListener("click", runSearchOnly);
document.querySelector("#chatForm").addEventListener("submit", runChat);
document.querySelector("#settingsBtn").addEventListener("click", openSettings);
document.querySelector("#closeSettingsBtn").addEventListener("click", () => settingsDialog.close());
document.querySelector("#clearSettingsBtn").addEventListener("click", clearModelSettings);
document.querySelector("#testLlmBtn").addEventListener("click", testLlmConnection);
providerSelect.addEventListener("change", applyProviderPreset);
settingsForm.addEventListener("submit", saveModelSettings);
debugPanelInput.addEventListener("change", saveDebugPanelPreference);

init();

async function init() {
  loadModelSettings();
  await checkHealth();
  await loadDocuments();
}

async function checkHealth() {
  try {
    const data = await api("/api/health");
    healthBadge.textContent = data.status === "ok" ? "服务正常" : "异常";
  } catch {
    healthBadge.textContent = "服务异常";
  }
}

async function uploadSelectedFile() {
  if (!fileInput.files.length) {
    showToast("Select a txt or docx file first");
    return;
  }
  const formData = new FormData();
  formData.append("file", fileInput.files[0]);
  appendModelConfigToFormData(formData);
  try {
    await api("/api/documents/ingest", { method: "POST", body: formData });
    showToast("Imported");
    await loadDocuments();
  } catch (error) {
    showToast(error.message);
  }
}

async function ingestFolder() {
  await scanFolder();
}

async function scanFolder() {
  const folderPath = folderPathInput.value.trim();
  if (!folderPath) {
    showToast("Enter a D drive folder path first");
    return;
  }
  const button = document.querySelector("#folderImportBtn");
  button.disabled = true;
  button.textContent = "Scanning";
  try {
    folderScanData = await api("/api/documents/scan-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_path: folderPath }),
    });
    renderFolderScanResult(folderScanData);
    openFolderScanDialog();
    button.textContent = "Scan folder";
    showToast(
      `Scan complete: importable ${folderScanData.summary.supported}, stale ${folderScanData.summary.stale_index || 0}, unchanged ${folderScanData.summary.unchanged}, filtered ${folderScanData.summary.filtered}` ,
    );
  } catch (error) {
    folderScanData = null;
    folderScanResult.innerHTML = "";
    button.textContent = "Scan folder";
    showToast(error.message);
  } finally {
    button.disabled = false;
  }
}

async function importSelectedFolderFiles() {
  const selectedFiles = Array.from(folderScanResult.querySelectorAll(".folder-file-check:checked")).map(
    (checkbox) => checkbox.value,
  );
  if (!selectedFiles.length) {
    showToast("Select files to import first");
    return;
  }
  folderScanImportBtn.disabled = true;
  folderScanImportBtn.textContent = "创建任务";
  try {
    const job = await api("/api/documents/import-batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        folder_path: folderScanData.folder_path,
        files: selectedFiles,
        llm_config: getModelConfigForRequest(),
      }),
    });
    activeImportJobId = job.job_id;
    cancelImportJobBtn.hidden = false;
    cancelImportJobBtn.disabled = false;
    renderImportJob(job);
    folderScanImportBtn.textContent = "Importing";
    const finalJob = await pollImportJob(job.job_id);
    folderScanImportBtn.textContent = finalJob?.status === "failed" ? "Failed" : finalJob?.status === "cancelled" ? "Cancelled" : "Completed";
    await loadDocuments();
  } catch (error) {
    showToast(error.message);
  } finally {
    activeImportJobId = null;
    folderScanData = null;
    cancelImportJobBtn.hidden = true;
    cancelImportJobBtn.disabled = true;
    folderScanImportBtn.disabled = true;
  }
}

async function pollImportJob(jobId) {
  while (activeImportJobId === jobId) {
    const job = await api(`/api/documents/import-jobs/${jobId}`);
    renderImportJob(job);
    if (job.status === "completed" || job.status === "failed" || job.status === "cancelled") {
      const { imported, skipped, failed, cancelled = 0 } = job.summary;
      showToast(`Import finished: success ${imported}, skipped ${skipped}, failed ${failed}, cancelled ${cancelled}`);
      return job;
    }
    await wait(900);
  }
}

async function cancelActiveImportJob() {
  if (!activeImportJobId) return;
  if (!window.confirm("Cancel this import task? Completed files will be kept.")) return;
  cancelImportJobBtn.disabled = true;
  try {
    const job = await api(`/api/documents/import-jobs/${activeImportJobId}/cancel`, { method: "POST" });
    renderImportJob(job);
    showToast("Cancel requested");
  } catch (error) {
    cancelImportJobBtn.disabled = false;
    showToast(error.message);
  }
}

function renderFolderScanResult(data) {
  if (!data.files.length) {
    folderScanResult.innerHTML = '<p class="empty">No importable txt/docx files found.</p>';
    folderScanImportBtn.disabled = true;
    return;
  }
  folderScanImportBtn.disabled = false;
  folderScanImportBtn.textContent = "导入选中";
  folderScanResult.innerHTML = `
    <div class="scan-summary">
      <span>Importable ${data.summary.supported}</span>
      <span>New ${data.summary.new}</span>
      <span>Modified ${data.summary.modified}</span>
      <span>索引过期 ${data.summary.stale_index || 0}</span>
      <span>Unchanged ${data.summary.unchanged}</span>
    </div>
    <div class="folder-file-list">
      ${data.files.map(renderFolderScanItem).join("")}
    </div>
  `;
}

function openFolderScanDialog() {
  if (typeof folderScanDialog.showModal === "function") {
    folderScanDialog.showModal();
  } else {
    folderScanDialog.setAttribute("open", "");
  }
}

function closeFolderScanDialog() {
  if (activeImportJobId) {
    showToast("Import task is still running. Close it after completion.");
    return;
  }
  if (typeof folderScanDialog.close === "function") {
    folderScanDialog.close();
  } else {
    folderScanDialog.removeAttribute("open");
  }
}

function renderFolderScanItem(item) {
  const checked = item.import_status === "unchanged" ? "" : "checked";
  return `
    <label class="folder-file-row">
      <input class="folder-file-check" type="checkbox" value="${escapeHtml(item.path)}" ${checked} />
      <span>
        <strong>${escapeHtml(item.name)}</strong>
        <small>${formatImportStatus(item.import_status)} · ${formatBytes(item.size)}</small>
      </span>
    </label>
  `;
}

function renderImportJob(job) {
  folderScanResult.innerHTML = `
    <div class="scan-summary">
      <span>任务 ${formatJobStatus(job.status)}</span>
      <span>成功 ${job.summary.imported}</span>
      <span>跳过 ${job.summary.skipped}</span>
      <span>失败 ${job.summary.failed}</span>
      <span>取消 ${job.summary.cancelled || 0}</span>
    </div>
    <div class="folder-file-list">
      ${job.items
        .map(
          (item) => `
          <div class="folder-file-row">
            <span>
              <strong>${escapeHtml(item.name)}</strong>
              <small>${formatJobItemStatus(item.status)} · ${escapeHtml(item.stage || "-")}${formatJobItemReason(item)}</small>
            </span>
          </div>
        `,
        )
        .join("")}
    </div>
  `;
}

async function ingestSampleFile() {
  try {
    await api("/api/documents/ingest-local", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: "\u5b66\u4e60\u7684\u77e5\u8bc6.txt", llm_config: getModelConfigForRequest() }),
    });
    showToast("Imported sample document");
    await loadDocuments();
  } catch (error) {
    showToast(error.message);
  }
}

async function loadDocuments() {
  const data = await api("/api/documents");
  if (!data.documents.length) {
    documentList.innerHTML = '<p class="empty">No documents imported yet.</p>';
    return;
  }
  documentList.innerHTML = data.documents
    .map(
      (doc) => `
      <article class="document-card">
        <p class="document-name">${escapeHtml(doc.name)}</p>
        <p class="document-meta">Status: ${formatDocumentStatus(doc.status)} - ${doc.chunk_count} chunks</p>
        <p class="document-meta">${formatProfileStatus(doc.profile)}</p>
        <p class="document-meta">MD5 ${escapeHtml(doc.md5.slice(0, 10))}</p>
        <div class="document-actions">
          <button class="reindex-doc-btn" type="button" data-document-id="${doc.id}">重新构建索引</button>
          <button class="regen-profile-btn" type="button" data-document-id="${doc.id}">Regenerate profile</button>
          <button class="delete-doc-btn" type="button" data-document-id="${doc.id}">删除</button>
        </div>
      </article>
    `,
    )
    .join("");
  document.querySelectorAll(".regen-profile-btn").forEach((button) => {
    button.addEventListener("click", regenerateDocumentProfile);
  });
  document.querySelectorAll(".reindex-doc-btn").forEach((button) => {
    button.addEventListener("click", reindexDocument);
  });
  document.querySelectorAll(".delete-doc-btn").forEach((button) => {
    button.addEventListener("click", deleteDocument);
  });
}

async function reindexDocument(event) {
  const documentId = event.currentTarget.dataset.documentId;
  if (!window.confirm("Rebuild this document index from the source file?")) return;
  event.currentTarget.disabled = true;
  event.currentTarget.textContent = "Rebuilding";
  try {
    const result = await api(`/api/documents/${documentId}/reindex`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ llm_config: getModelConfigForRequest() }),
    });
    showToast(`索引已重建：${result.chunk_count} 段`);
    await loadDocuments();
  } catch (error) {
    showToast(error.message);
  } finally {
    event.currentTarget.disabled = false;
    event.currentTarget.textContent = "重新构建索引";
  }
}

async function regenerateDocumentProfile(event) {
  const documentId = event.currentTarget.dataset.documentId;
  event.currentTarget.disabled = true;
  event.currentTarget.textContent = "Generating";
  try {
    await api(`/api/documents/${documentId}/profile/regenerate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ llm_config: getModelConfigForRequest() }),
    });
    showToast("Profile regeneration started");
    await loadDocuments();
  } catch (error) {
    showToast(error.message);
  } finally {
    event.currentTarget.disabled = false;
    event.currentTarget.textContent = "Regenerate profile";
  }
}

async function deleteDocument(event) {
  const documentId = event.currentTarget.dataset.documentId;
  if (!window.confirm("Delete this document and its chunks from the knowledge base?")) return;
  try {
    await api(`/api/documents/${documentId}`, { method: "DELETE" });
    showToast("Document deleted");
    await loadDocuments();
  } catch (error) {
    showToast(error.message);
  }
}

async function openDuplicateManager() {
  cleanupDuplicatesBtn.disabled = true;
  duplicateResult.innerHTML = '<p class="empty">Scanning duplicate documents...</p>';
  if (!duplicateDialog.open && typeof duplicateDialog.showModal === "function") {
    duplicateDialog.showModal();
  } else if (!duplicateDialog.open) {
    duplicateDialog.setAttribute("open", "");
  }
  try {
    const data = await api("/api/documents/duplicates");
    renderDuplicateGroups(data);
  } catch (error) {
    duplicateResult.innerHTML = `<p class="empty">${escapeHtml(error.message)}</p>`;
    showToast(error.message);
  }
}

function closeDuplicateManager() {
  if (typeof duplicateDialog.close === "function") {
    duplicateDialog.close();
  } else {
    duplicateDialog.removeAttribute("open");
  }
}

function renderDuplicateGroups(data) {
  if (!data.groups.length) {
    duplicateResult.innerHTML = '<p class="empty">No duplicate documents found.</p>';
    cleanupDuplicatesBtn.disabled = true;
    return;
  }
  cleanupDuplicatesBtn.disabled = false;
  duplicateResult.innerHTML = `
    <div class="scan-summary">
      <span>Groups ${data.summary.groups}</span>
      <span>涉及文档 ${data.summary.documents}</span>
    </div>
    <div class="folder-file-list">
      ${data.groups
        .map(
          (group, groupIndex) => `
          <section class="duplicate-group">
            <p class="document-meta">${formatDuplicateType(group.duplicate_type)}: ${escapeHtml(group.key)}</p>
            ${group.documents.map((doc, index) => renderDuplicateDocument(doc, groupIndex, index)).join("")}
          </section>
        `,
        )
        .join("")}
    </div>
  `;
}

function renderDuplicateDocument(doc, groupIndex, index) {
  const checked = index === 0 ? "" : "checked";
  const keepText = index === 0 ? "Keep by default" : "Suggested cleanup";
  return `
    <label class="folder-file-row">
      <input class="duplicate-doc-check" type="checkbox" value="${doc.id}" data-group-index="${groupIndex}" ${checked} />
      <span>
        <strong>${escapeHtml(doc.name)}</strong>
        <small>${keepText} - ${formatDocumentStatus(doc.status)} - ${doc.chunk_count} chunks - MD5 ${escapeHtml(String(doc.md5).slice(0, 10))}</small>
        <small>${escapeHtml(doc.source_path)}</small>
      </span>
    </label>
  `;
}

async function cleanupDuplicateDocuments() {
  const ids = Array.from(duplicateResult.querySelectorAll(".duplicate-doc-check:checked")).map((checkbox) =>
    Number(checkbox.value),
  );
  if (!ids.length) {
    showToast("Select duplicate documents to clean first");
    return;
  }
  if (!window.confirm(`Delete ${ids.length} duplicate documents and their chunks/profiles?`)) return;
  cleanupDuplicatesBtn.disabled = true;
  try {
    const data = await api("/api/documents/duplicates/cleanup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_ids: ids, confirm: true }),
    });
    showToast(`Cleaned ${data.deleted.length} duplicate documents`);
    await loadDocuments();
    await openDuplicateManager();
  } catch (error) {
    showToast(error.message);
  } finally {
    cleanupDuplicatesBtn.disabled = false;
  }
}

async function runSearchOnly() {
  const query = questionInput.value.trim();
  if (!query) {
    showToast("Enter a question first");
    return;
  }
  try {
    const data = await api("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: 5 }),
    });
    renderSources(data.results);
    showToast("Search completed");
  } catch (error) {
    showToast(error.message);
  }
}

async function runChat(event) {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) {
    showToast("Enter a question first");
    return;
  }
  const historyForRequest = chatHistory.slice(-8);
  appendMessage("user", question);
  chatHistory.push({ role: "user", content: question });
  questionInput.value = "";
  const pendingMessage = appendProcessingMessage();
  try {
    const data = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        top_k: 5,
        answer_mode: getAnswerModeForRequest(),
        history: historyForRequest,
        llm_config: getModelConfigForRequest(),
        conversation_id: conversationId,
      }),
    });
    renderAssistantResult(pendingMessage, data);
    chatHistory.push({ role: "assistant", content: data.answer || "" });
  } catch (error) {
    renderAssistantError(pendingMessage, error.message);
    showToast(error.message);
  }
}

function openSettings() {
  loadModelSettings();
  loadDebugPanelPreference();
  hideLlmTestResult();
  settingsDialog.showModal();
}

function applyProviderPreset() {
  const preset = providerPresets[providerSelect.value];
  if (!preset) return;
  if (providerSelect.value !== "custom") {
    baseUrlInput.value = preset.baseUrl;
    modelInput.value = preset.model;
  }
}

function saveModelSettings(event) {
  event.preventDefault();
  const config = {
    provider: providerSelect.value,
    baseUrl: baseUrlInput.value.trim(),
    model: modelInput.value.trim(),
    apiKey: apiKeyInput.value.trim(),
    persist: persistKeyInput.checked,
  };
  if (persistKeyInput.checked) {
    localStorage.setItem(configStorageKey, JSON.stringify(config));
    sessionStorage.removeItem(configStorageKey);
  } else {
    sessionStorage.setItem(configStorageKey, JSON.stringify(config));
    localStorage.removeItem(configStorageKey);
  }
  saveDebugPanelPreference();
  settingsDialog.close();
  showToast(persistKeyInput.checked ? "Model settings saved in this browser" : "Model settings saved for this session");
}

async function testLlmConnection() {
  const button = document.querySelector("#testLlmBtn");
  const config = getModelConfigFromInputs();
  button.disabled = true;
  button.textContent = "Testing";
  renderLlmTestResult("pending", "正在连接模型服务...");
  try {
    const data = await api("/api/llm/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base_url: config.baseUrl,
        model: config.model,
        api_key: config.apiKey,
      }),
    });
    if (data.ok) {
      renderLlmTestResult(
        "success",
        `${data.message} Model: ${data.model}, elapsed ${data.elapsed_ms} ms. Reply: ${data.reply_preview || "OK"}` ,
      );
      return;
    }
    renderLlmTestResult("error", `${data.message} elapsed ${data.elapsed_ms ?? 0} ms.`);
  } catch (error) {
    renderLlmTestResult("error", error.message);
  } finally {
    button.disabled = false;
    button.textContent = "测试连接";
  }
}

function getModelConfigFromInputs() {
  return {
    baseUrl: baseUrlInput.value.trim(),
    model: modelInput.value.trim(),
    apiKey: apiKeyInput.value.trim(),
  };
}

function renderLlmTestResult(type, message) {
  llmTestResult.hidden = false;
  llmTestResult.className = `test-result ${type}`;
  llmTestResult.textContent = message;
}

function hideLlmTestResult() {
  llmTestResult.hidden = true;
  llmTestResult.textContent = "";
}

function clearModelSettings() {
  sessionStorage.removeItem(configStorageKey);
  localStorage.removeItem(configStorageKey);
  providerSelect.value = "openai";
  baseUrlInput.value = providerPresets.openai.baseUrl;
  modelInput.value = providerPresets.openai.model;
  apiKeyInput.value = "";
  persistKeyInput.checked = false;
  hideLlmTestResult();
  showToast("Model settings cleared");
}

function loadModelSettings() {
  const raw = localStorage.getItem(configStorageKey) || sessionStorage.getItem(configStorageKey);
  const config = raw ? JSON.parse(raw) : { provider: "openai", ...providerPresets.openai, apiKey: "" };
  providerSelect.value = config.provider || "custom";
  baseUrlInput.value = config.baseUrl || "";
  modelInput.value = config.model || "";
  apiKeyInput.value = config.apiKey || "";
  persistKeyInput.checked = Boolean(localStorage.getItem(configStorageKey) || config.persist);
  loadDebugPanelPreference();
}

function getModelConfigForRequest() {
  const raw = localStorage.getItem(configStorageKey) || sessionStorage.getItem(configStorageKey);
  if (!raw) return null;
  const config = JSON.parse(raw);
  if (!config.baseUrl || !config.model || !config.apiKey) return null;
  return {
    base_url: config.baseUrl,
    model: config.model,
    api_key: config.apiKey,
  };
}

function appendModelConfigToFormData(formData) {
  const config = getModelConfigForRequest();
  if (!config) return;
  formData.append("base_url", config.base_url);
  formData.append("model", config.model);
  formData.append("api_key", config.api_key);
}

function getAnswerModeForRequest() {
  return "learning_assistant";
}

function saveDebugPanelPreference() {
  localStorage.setItem(debugStorageKey, debugPanelInput.checked ? "1" : "0");
  applyDebugPanelPreference();
}

function loadDebugPanelPreference() {
  debugPanelInput.checked = localStorage.getItem(debugStorageKey) === "1";
  applyDebugPanelPreference();
}

function applyDebugPanelPreference() {
  appShell.classList.toggle("debug-enabled", debugPanelInput.checked);
}

function renderSources(results) {
  if (!results.length) {
    sourceList.innerHTML = '<p class="empty">No matched sources.</p>';
    return;
  }
  sourceList.innerHTML = results
    .map(
      (item, index) => `
      <article class="source-card">
        <p class="source-meta">[${index + 1}] ${escapeHtml(item.location || formatSourceLocation(item))}</p>
      </article>
    `,
    )
    .join("");
}

function appendMessage(role, content) {
  const article = document.createElement("article");
  article.className = role === "user" ? "user-message" : "assistant-message";
  const pre = document.createElement("pre");
  pre.textContent = content;
  article.appendChild(pre);
  chatMessages.appendChild(article);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return article;
}

function appendProcessingMessage() {
  const article = document.createElement("article");
  article.className = "assistant-message processing-message";
  article.innerHTML = `
    <div class="processing-header">
      <span class="spinner" aria-hidden="true"></span>
      <strong>正在处理</strong>
    </div>
    <ol class="processing-steps">
      <li>Searching learning materials</li>
      <li>Composing answer</li>
      <li>Preparing source locations</li>
    </ol>
  `;
  chatMessages.appendChild(article);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return article;
}

function renderAssistantResult(article, data) {
  article.className = "assistant-message";
  article.innerHTML = "";
  const pre = document.createElement("pre");
  pre.textContent = withCitationMarkers(data.answer, data.sources);
  article.appendChild(pre);
  article.appendChild(createSourcesDetails(data.sources, data.trace));
  article.appendChild(createTraceDetails(data.trace));
  renderSources(data.sources);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function renderAssistantError(article, message) {
  article.className = "assistant-message error-message";
  article.innerHTML = "";
  const pre = document.createElement("pre");
  pre.textContent = `Request failed: ${message}`;
  article.appendChild(pre);
}

function withCitationMarkers(answer, sources) {
  return answer;
}

function createSourcesDetails(sources, trace) {
  if (trace?.profile_used) {
    return createProfileSourceDetails(trace);
  }
  const details = document.createElement("details");
  details.className = "answer-details";
  details.open = true;
  const count = sources?.length || 0;
  details.innerHTML = `<summary>来源位置${count ? ` ${count} 条` : ""}</summary>`;
  if (!count) {
    details.insertAdjacentHTML("beforeend", '<p class="empty">没有可引用的来源位置。</p>');
    return details;
  }
  const list = document.createElement("div");
  list.className = "inline-source-list";
  sources.forEach((source, index) => {
    const item = document.createElement("article");
    item.className = "inline-source-card";
    item.innerHTML = `
      <p class="source-meta">[${index + 1}] ${escapeHtml(source.location || formatSourceLocation(source))}</p>
    `;
    list.appendChild(item);
  });
  details.appendChild(list);
  const originalDetails = document.createElement("details");
  originalDetails.className = "answer-details source-snippet-details";
  originalDetails.innerHTML = "<summary>查看原文片段</summary>";
  const originalList = document.createElement("div");
  originalList.className = "inline-source-list";
  sources.forEach((source, index) => {
    const originalText = getSourceOriginalText(source);
    if (!originalText) return;
    const item = document.createElement("article");
    item.className = "inline-source-card";
    item.innerHTML = `
      <p class="source-meta">[${index + 1}] ${escapeHtml(source.location || formatSourceLocation(source))}</p>
      <p>${escapeHtml(originalText)}</p>
    `;
    originalList.appendChild(item);
  });
  if (originalList.children.length) {
    originalDetails.appendChild(originalList);
    details.appendChild(originalDetails);
  }
  return details;
}

function createProfileSourceDetails(trace) {
  const details = document.createElement("details");
  details.className = "answer-details";
  details.open = true;
  const name = trace.profile_document_name || "当前资料";
  details.innerHTML = `
    <summary>Generated from document profile</summary>
    <p class="empty">Source: ${escapeHtml(name)}</p>
  `;
  return details;
}

function createTraceDetails(trace) {
  const details = document.createElement("details");
  details.className = "answer-details trace-details";
  details.innerHTML = `
    <summary>处理过程</summary>
    <dl class="trace-grid">
      <div><dt>top_k</dt><dd>${trace?.top_k ?? "-"}</dd></div>
      <div><dt>回答模式</dt><dd>${formatAnswerMode(trace?.mode)}</dd></div>
      <div><dt>Route</dt><dd>${formatRoute(trace?.route)}</dd></div>
      <div><dt>生成方式</dt><dd>${formatAnswerGeneration(trace?.answer_generation)}</dd></div>
      <div><dt>Retrieval</dt><dd>${formatRetrievalAction(trace?.retrieval_action)}</dd></div>
      <div><dt>Normalized query</dt><dd>${escapeHtml(trace?.normalized_query || "None")}</dd></div>
      <div><dt>Is follow-up</dt><dd>${trace?.is_followup ? "Yes" : "No"}</dd></div>
      <div><dt>Inherited document</dt><dd>${escapeHtml(trace?.inherited_document || "None")}</dd></div>
      <div><dt>Selected document</dt><dd>${escapeHtml(trace?.selected_document || "None")}</dd></div>
      <div><dt>Strong terms</dt><dd>${formatMatchedTerms(trace?.strong_term_hits || [])}</dd></div>
      <div><dt>Profile used</dt><dd>${trace?.profile_used ? "Yes" : "No"}</dd></div>
      <div><dt>Profile document</dt><dd>${escapeHtml(trace?.profile_document_name || "None")}</dd></div>
      <div><dt>Profile source</dt><dd>${escapeHtml(trace?.profile_source || "None")}</dd></div>
      <div><dt>Grounding</dt><dd>${formatGroundingType(trace?.grounding_type)}</dd></div>
      <div><dt>证据质量</dt><dd>${formatEvidenceQuality(trace?.evidence_quality)}</dd></div>
      <div><dt>回答策略</dt><dd>${formatPolicyAction(trace?.policy_action)}</dd></div>
      <div><dt>Retrieved</dt><dd>${trace?.retrieved_count ?? 0}</dd></div>
      <div><dt>Used LLM</dt><dd>${trace?.used_llm ? "Yes" : "No"}</dd></div>
      <div><dt>LLM call</dt><dd>${trace?.llm_used ? "Yes" : "No"}</dd></div>
      <div><dt>Fallback</dt><dd>${trace?.fallback ? "Yes" : "No"}</dd></div>
      <div><dt>降级原因</dt><dd>${formatFallbackReason(trace?.fallback_reason)}</dd></div>
      <div><dt>耗时</dt><dd>${trace?.elapsed_ms ?? 0} ms</dd></div>
    </dl>
    <p class="route-reason">${escapeHtml(trace?.selection_reason || "")}</p>
    <p class="route-reason">${escapeHtml(trace?.route_reason || "None")}</p>
    <p class="route-reason">${escapeHtml(trace?.grounding_reason || "")}</p>
    ${createRewriteSummary(trace)}
    ${createTraceSourceSummary(trace?.sources || [])}
  `;
  return details;
}

function createRewriteSummary(trace) {
  if (!trace?.original_query && !trace?.rewritten_query && !trace?.rewrite_reason) return "";
  return `
    <div class="trace-rewrite">
      ${trace.original_query ? `<p><strong>Original query</strong>: ${escapeHtml(trace.original_query)}</p>` : ""}
      ${trace.rewritten_query ? `<p><strong>Search query</strong>: ${escapeHtml(trace.rewritten_query)}</p>` : ""}
      ${trace.rewrite_reason ? `<p><strong>Rewrite reason</strong>: ${escapeHtml(trace.rewrite_reason)}</p>` : ""}
    </div>
  `;
}

function createTraceSourceSummary(sources) {
  if (!sources.length) return "";
  return `
    <div class="trace-source-list">
      ${sources
        .map(
          (source, index) => `
          <p>[${index + 1}] ${escapeHtml(source.location || formatSourceLocation(source))}</p>
        `,
        )
        .join("")}
    </div>
  `;
}

function formatFallbackReason(reason) {
  const labels = {
    no_sources: "No sources",
    llm_not_configured: "Model not configured",
    llm_connection_failed: "模型连接失败",
    profile_not_ready: "Profile not ready",
  };
  return labels[reason] || "None";
}

function formatImportStatus(status) {
  const labels = {
    new: "New",
    modified: "Modified",
    stale_index: "索引过期，将重建",
    unchanged: "Unchanged, skip",
  };
  return labels[status] || status || "Unknown";
}

function formatJobStatus(status) {
  const labels = {
    queued: "Queued",
    running: "Running",
    completed: "Completed",
    failed: "Failed",
    cancelled: "Cancelled",
  };
  return labels[status] || status || "Unknown";
}

function formatJobItemStatus(status) {
  const labels = {
    pending: "Pending",
    completed: "完成",
    skipped: "跳过",
    failed: "失败",
    cancelled: "Cancelled",
  };
  return labels[status] || status || "Unknown";
}

function formatJobItemReason(item) {
  if (!item.error) return "";
  const labels = {
    duplicate_content: "Duplicate content",
    file_unchanged: "File unchanged",
    unsupported_file_type: "Unsupported file type",
    empty_file: "文件为空",
    cancelled: "用户取消",
  };
  const reason = labels[item.error] || item.error;
  if (item.status === "skipped") return ` - Skipped: ${escapeHtml(reason)}`;
  if (item.status === "failed") return ` - Failed: ${escapeHtml(reason)}`;
  if (item.status === "cancelled") return ` · ${escapeHtml(reason)}`;
  return ` · ${escapeHtml(reason)}`;
}

function formatDocumentStatus(status) {
  const labels = {
    processing: "Processing",
    ready: "Ready",
    failed: "失败",
  };
  return labels[status] || status || "Unknown";
}

function formatBytes(size) {
  if (!Number.isFinite(size)) return "-";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function formatProfileStatus(profile) {
  const status = profile?.status || "pending";
  const labels = {
    ready: "Profile: ready",
    generating: "Profile: generating",
    pending: "Profile: pending",
    failed: "Profile: failed",
  };
  return labels[status] || "Profile: pending";
}

function formatDuplicateType(type) {
  const labels = {
    content_hash: "Duplicate content",
    filename: "Duplicate filename",
  };
  return labels[type] || "Duplicate document";
}

function formatAnswerMode(mode) {
  const labels = {
    learning_assistant: "学习助手",
    strict_knowledge: "Strict knowledge",
    open_chat: "Open chat",
  };
  return labels[mode] || "学习助手";
}

function formatRoute(route) {
  const labels = {
    profile_answer: "Profile",
    profile_overview: "Profile",
    profile_generation: "资料生成",
    rag: "RAG",
    clarify: "Clarify",
    multi_question_clarify: "拆分提醒",
    system_question: "System",
    utility_question: "Utility",
    general_chat: "Open chat",
  };
  return labels[route] || "RAG";
}

function formatAnswerGeneration(generation) {
  const labels = {
    profile_overview: "Profile overview",
    llm_from_document_profile: "Profile + LLM",
    local_template_from_document_profile: "Profile + local template",
    rag_with_llm: "RAG + LLM",
    rag_local_fallback: "RAG local fallback",
    general_chat_with_llm: "Open chat + LLM",
    general_chat_local_fallback: "Open chat local fallback",
    multi_question_clarify: "Multi-question reminder",
    clarify: "Clarify",
    system_local: "System local answer",
    utility_local: "Utility local answer",
  };
  return labels[generation] || generation || "Unknown";
}

function formatRetrievalAction(action) {
  const labels = {
    direct_search: "Direct search",
    rewrite_and_search: "Rewrite and search",
    ask_clarification: "Ask clarification first",
    no_retrieval: "No retrieval",
  };
  return labels[action] || "No retrieval";
}

function formatGroundingType(type) {
  const labels = {
    profile: "Profile",
    rag_direct: "Direct evidence",
    rag_inferred: "Inferred from sources",
    weak_context: "Weak context",
    unsupported: "Unsupported",
  };
  return labels[type] || "None";
}

function formatEvidenceQuality(quality) {
  const labels = {
    high: "High",
    medium: "Medium",
    low: "Low",
    none: "None",
  };
  return labels[quality] || "None";
}

function formatPolicyAction(action) {
  const labels = {
    answer_from_profile: "Profile answer",
    profile_not_ready: "Profile not ready",
    answer_with_sources: "资料回答",
    answer_weak_context: "Weak-context answer",
    answer_general: "General answer",
    answer_unsupported: "资料不足",
    ask_clarification: "请求澄清",
  };
  return labels[action] || "None";
}

function formatSourceLocation(source) {
  if (source.location) return source.location;
  const metadata = source.metadata || {};
  const parts = [source.document_name];
  if (metadata.page) parts.push(`Page ${metadata.page}`);
  if (metadata.slide) parts.push(`Slide ${metadata.slide}`);
  if (metadata.section_title) parts.push(metadata.section_title);
  if (metadata.element_type === "table_row") {
    parts.push(`表格${toChineseOrdinal(metadata.table_index_in_section || 1)}`);
    if (metadata.row_index) parts.push(`Row ${metadata.row_index}`);
  } else if (metadata.element_type === "list_block") {
    parts.push("列表");
  } else if (metadata.element_type === "link_text") {
    parts.push("链接");
  } else {
    parts.push("正文");
  }
  return parts.filter(Boolean).join(" · ");
}

function getSourceOriginalText(source) {
  return source?.source_snippet || source?.metadata?.source_snippet || source?.metadata?.reference_text || source?.content || "";
}

function toChineseOrdinal(value) {
  const map = {
    1: "1",
    2: "2",
    3: "3",
    4: "4",
    5: "5",
    6: "6",
    7: "7",
    8: "8",
    9: "9",
    10: "10",
  };
  return map[Number(value)] || value;
}

function formatMatchedTerms(terms) {
  if (!terms || !terms.length) return "None";
  return terms.slice(0, 5).join(", ");
}

async function api(path, options = {}) {
  const { timeoutMs, ...fetchOptions } = options;
  const controller = typeof timeoutMs === "number" ? new AbortController() : null;
  const timeoutId = controller
    ? window.setTimeout(() => controller.abort(), timeoutMs)
    : null;
  try {
    const response = await fetch(path, {
      ...fetchOptions,
      signal: controller ? controller.signal : fetchOptions.signal,
    });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `Request failed: ${response.status}`);
    }
    return response.json();
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error("Import request timed out. The background task may still be running; refresh the knowledge base later.");
    }
    throw error;
  } finally {
    if (timeoutId) window.clearTimeout(timeoutId);
  }
}

function showToast(message) {
  toast.textContent = message;
  toast.hidden = false;
  window.setTimeout(() => {
    toast.hidden = true;
  }, 2400);
}

function wait(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function getOrCreateConversationId() {
  let value = localStorage.getItem(conversationStorageKey);
  if (value) {
    return value;
  }
  if (crypto?.randomUUID) {
    value = crypto.randomUUID();
  } else {
    value = `conv-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  }
  localStorage.setItem(conversationStorageKey, value);
  return value;
}
