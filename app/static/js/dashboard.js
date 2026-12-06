/**
 * CLOUD MYSQL DBaaS - DASHBOARD SCRIPT
 * Quản lý CSDL, Cấp phát CSDL, Copy URI kết nối, Quản trị Admin.
 * Tuân thủ: FE-01 (Dùng ApiClient), FE-03 (Đủ 4 state), FE-06, FE-08.
 */

let currentDatabases = [];
let targetDeleteDbId = null;
let targetDeleteDbName = null;
let databaseRequestId = 0;

document.addEventListener("DOMContentLoaded", () => {
  loadDatabases();
  setupCreateForm();
  setupDeleteConfirmValidation();
});

function showState(state) {
  const loading = document.getElementById("db-state-loading");
  const empty = document.getElementById("db-state-empty");
  const error = document.getElementById("db-state-error");
  const data = document.getElementById("db-state-data");

  loading.classList.add("d-none");
  empty.classList.add("d-none");
  error.classList.add("d-none");
  data.classList.add("d-none");

  if (state === "loading") loading.classList.remove("d-none");
  if (state === "empty") empty.classList.remove("d-none");
  if (state === "error") error.classList.remove("d-none");
  if (state === "data") data.classList.remove("d-none");
}

function renderTableState(tbody, columnCount, message, state) {
  const icon = state === "loading"
    ? "spinner-border text-primary"
    : state === "error"
      ? "bi-exclamation-triangle text-danger"
      : "bi-inbox text-secondary";
  const content = state === "loading"
    ? `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>${escapeHtml(message)}`
    : `<i class="bi ${icon} me-2" aria-hidden="true"></i>${escapeHtml(message)}`;
  tbody.replaceChildren();
  const row = document.createElement("tr");
  const cell = document.createElement("td");
  cell.colSpan = columnCount;
  cell.className = `text-center py-3 ${state === "error" ? "text-danger" : "text-muted"}`;
  cell.setAttribute(state === "error" ? "role" : "aria-live", state === "error" ? "alert" : "polite");
  cell.innerHTML = content;
  row.append(cell);
  tbody.append(row);
}

/**
 * Nạp danh sách các CSDL từ API.
 */
async function loadDatabases() {
  const requestId = ++databaseRequestId;
  showState("loading");
  try {
    const res = await ApiClient.get("/api/v1/databases");
    if (requestId !== databaseRequestId) return;
    currentDatabases = res.data || [];

    if (currentDatabases.length === 0) {
      showState("empty");
    } else {
      renderDatabases(currentDatabases);
      showState("data");
    }
  } catch (err) {
    if (requestId !== databaseRequestId) return;
    document.getElementById("db-error-message").innerText = err.message || "Không thể nạp dữ liệu";
    showState("error");
  }
}

/**
 * Hiển thị các thẻ CSDL trên giao diện.
 */
function renderDatabases(databases) {
  const container = document.getElementById("db-state-data");
  container.innerHTML = "";

  databases.forEach((db) => {
    const cardHtml = `
      <div class="col-md-6 col-xl-4" id="db-card-${db.id}">
        <div class="dbaas-card p-4 h-100 d-flex flex-column justify-content-between">
          <div>
            <div class="d-flex justify-content-between align-items-start mb-2">
              <div class="d-flex align-items-center gap-2">
                <div class="p-2 rounded bg-light text-primary">
                  <i class="bi bi-database-fill-gear fs-4"></i>
                </div>
                <div>
                  <h5 class="card-db-title mb-0">${escapeHtml(db.display_name)}</h5>
                  <span class="badge bg-light text-muted border font-monospace" style="font-size: 0.72rem;">${escapeHtml(db.physical_db_name)}</span>
                </div>
              </div>
              <span class="badge bg-success-subtle text-success border border-success-subtle">Sẵn sàng</span>
            </div>

            <div class="small text-muted mb-3 mt-2">
              <div><i class="bi bi-person me-1"></i> User: <code class="text-dark">${escapeHtml(db.db_username)}</code></div>
              <div><i class="bi bi-calendar3 me-1"></i> Tạo lúc: <span>${escapeHtml(formatDate(db.created_at))}</span></div>
            </div>

            <!-- Connection URI Box -->
            <div class="mb-3">
              <label class="form-label small fw-semibold text-muted mb-1">Chuỗi kết nối (URI):</label>
              <div class="db-uri-box d-flex justify-content-between align-items-center">
                <span class="text-truncate me-2">${escapeHtml(db.connection_string)}</span>
                <button class="btn btn-sm btn-link p-0 text-primary btn-copy" onclick="ApiClient.copyToClipboard(${inlineJsArg(db.connection_string)})" title="Sao chép URI" aria-label="Sao chép chuỗi kết nối">
                  <i class="bi bi-clipboard fs-6"></i>
                </button>
              </div>
            </div>
          </div>

          <div class="pt-3 border-top d-flex gap-2 justify-content-between align-items-center mt-3">
            <a href="/explorer/${db.id}" class="btn btn-primary btn-sm flex-grow-1">
              <i class="bi bi-terminal me-1"></i> Quản Trị CSDL
            </a>
            <button class="btn btn-outline-secondary btn-sm" onclick="openDetailsModal(${inlineJsArg(db.id)})" title="Xem chi tiết kết nối" aria-label="Xem chi tiết kết nối">
              <i class="bi bi-info-circle"></i>
            </button>
            <button class="btn btn-outline-danger btn-sm" onclick="openDeleteModal(${inlineJsArg(db.id)}, ${inlineJsArg(db.display_name)})" title="Xóa CSDL" aria-label="Xóa cơ sở dữ liệu">
              <i class="bi bi-trash"></i>
            </button>
          </div>
        </div>
      </div>
    `;
    container.insertAdjacentHTML("beforeend", cardHtml);
  });
}

/**
 * Xử lý sự kiện tạo CSDL mới.
 */
function setupCreateForm() {
  const form = document.getElementById("create-db-form");
  const nameInput = document.getElementById("db-display-name");
  const nameErr = document.getElementById("db-name-error");
  const submitBtn = document.getElementById("btn-submit-create-db");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    nameErr.innerText = "";
    const displayName = nameInput.value.trim();

    if (!displayName) {
      nameErr.innerText = "Vui lòng nhập tên cơ sở dữ liệu";
      nameInput.focus();
      return;
    }

    try {
      const res = await ApiClient.post("/api/v1/databases", { display_name: displayName }, submitBtn);
      ApiClient.showToast("Cấp phát CSDL thành công!", "success");

      // Đóng modal và reset form
      const modal = bootstrap.Modal.getInstance(document.getElementById("createDbModal"));
      if (modal) modal.hide();
      form.reset();

      // Nạp lại danh sách
      await loadDatabases();
    } catch (err) {
      if (err.details && err.details.length > 0) {
        nameErr.innerText = err.details[0].issue;
      } else {
        nameErr.innerText = err.message || "Tạo cơ sở dữ liệu thất bại";
      }
      ApiClient.showToast(err.message || "Tạo thất bại", "danger");
    }
  });
}

/**
 * Mở Modal xem chi tiết kết nối.
 */
function openDetailsModal(dbId) {
  const db = currentDatabases.find((d) => d.id === dbId);
  if (!db) return;

  document.getElementById("modal-conn-host").value = db.host || "127.0.0.1";
  document.getElementById("modal-conn-dbname").value = db.physical_db_name;
  document.getElementById("modal-conn-user").value = db.db_username;
  document.getElementById("modal-conn-pass").value = db.db_password;
  document.getElementById("modal-conn-uri").value = db.connection_string;
  document.getElementById("modal-conn-jdbc").value = db.jdbc_uri;

  // Cập nhật bảng hướng dẫn MySQL Workbench
  const wbHost = document.getElementById("guide-wb-host");
  const wbDbname = document.getElementById("guide-wb-dbname");
  const wbUser = document.getElementById("guide-wb-user");
  const wbPass = document.getElementById("guide-wb-pass");
  if (wbHost) wbHost.innerText = db.host || "127.0.0.1";
  if (wbDbname) wbDbname.innerText = db.physical_db_name;
  if (wbUser) wbUser.innerText = db.db_username;
  if (wbPass) wbPass.innerText = db.db_password;

  const modal = new bootstrap.Modal(document.getElementById("connectionModal"));
  modal.show();
}

function copyModalField(fieldId) {
  const input = document.getElementById(fieldId);
  if (input) {
    ApiClient.copyToClipboard(input.value);
  }
}

/**
 * Xử lý xác nhận xóa CSDL.
 */
function openDeleteModal(dbId, dbName) {
  targetDeleteDbId = dbId;
  targetDeleteDbName = dbName;

  document.getElementById("delete-target-name-display").innerText = dbName;
  const confirmInput = document.getElementById("confirm-delete-input");
  confirmInput.value = "";
  document.getElementById("btn-confirm-delete").disabled = true;

  const modal = new bootstrap.Modal(document.getElementById("deleteDbModal"));
  modal.show();
}

function setupDeleteConfirmValidation() {
  const confirmInput = document.getElementById("confirm-delete-input");
  const deleteBtn = document.getElementById("btn-confirm-delete");

  confirmInput.addEventListener("input", () => {
    deleteBtn.disabled = confirmInput.value.trim() !== targetDeleteDbName;
  });
}

async function executeDeleteDatabase() {
  if (!targetDeleteDbId) return;
  const deleteBtn = document.getElementById("btn-confirm-delete");

  try {
    await ApiClient.delete(`/api/v1/databases/${targetDeleteDbId}`, null, deleteBtn);
    ApiClient.showToast("Đã xóa cơ sở dữ liệu thành công.", "success");

    const modal = bootstrap.Modal.getInstance(document.getElementById("deleteDbModal"));
    if (modal) modal.hide();

    await loadDatabases();
  } catch (err) {
    ApiClient.showToast(err.message || "Xóa thất bại", "danger");
  }
}

/**
 * Tải danh sách người dùng cho Admin.
 */
async function loadAdminUsers() {
  const tbody = document.getElementById("admin-users-tbody");
  if (!tbody) return;
  renderTableState(tbody, 6, "Đang tải danh sách người dùng...", "loading");

  try {
    const res = await ApiClient.get("/api/v1/admin/users");
    const users = res.data || [];
    tbody.innerHTML = "";
    if (users.length === 0) {
      renderTableState(tbody, 6, "Chưa có tài khoản nào.", "empty");
      return;
    }

    users.forEach((u) => {
      const statusBadge = u.is_active
        ? `<span class="badge bg-success">Hoạt động</span>`
        : `<span class="badge bg-danger">Đã khóa</span>`;
      const actionBtn = u.is_active
        ? `<button class="btn btn-outline-danger btn-sm" onclick="toggleUserStatus(${u.id}, false)">Khóa</button>`
        : `<button class="btn btn-outline-success btn-sm" onclick="toggleUserStatus(${u.id}, true)">Mở khóa</button>`;

      const tr = `
        <tr>
          <td>${u.id}</td>
          <td><strong>${escapeHtml(u.email)}</strong></td>
          <td><span class="badge bg-secondary text-uppercase">${escapeHtml(u.role)}</span></td>
          <td>${statusBadge}</td>
          <td>${escapeHtml(formatDate(u.created_at))}</td>
          <td>${u.role === "admin" ? '<span class="text-muted small">Cố định</span>' : actionBtn}</td>
        </tr>
      `;
      tbody.insertAdjacentHTML("beforeend", tr);
    });
  } catch (err) {
    renderTableState(tbody, 6, err.message || "Không thể tải danh sách người dùng.", "error");
  }
}

async function toggleUserStatus(userId, isActive) {
  try {
    await ApiClient.patch(`/api/v1/admin/users/${userId}/status`, { is_active: isActive });
    ApiClient.showToast("Cập nhật trạng thái người dùng thành công", "success");
    await loadAdminUsers();
  } catch (err) {
    ApiClient.showToast(err.message || "Cập nhật thất bại", "danger");
  }
}

/**
 * Tải nhật ký kiểm toán (Audit Logs) cho Admin (SE-16).
 */
async function loadAdminAuditLogs() {
  const tbody = document.getElementById("admin-audit-tbody");
  if (!tbody) return;
  renderTableState(tbody, 6, "Đang tải nhật ký kiểm toán...", "loading");

  try {
    const res = await ApiClient.get("/api/v1/admin/audit-logs");
    const logs = res.data || [];
    tbody.innerHTML = "";

    if (logs.length === 0) {
      renderTableState(tbody, 6, "Chưa có bản ghi nhật ký nào.", "empty");
      return;
    }

    logs.forEach((log) => {
      const tr = `
        <tr>
          <td class="small font-monospace">${escapeHtml(formatDate(log.created_at))}</td>
          <td><span class="fw-semibold">${escapeHtml(log.user_email)}</span></td>
          <td><span class="badge bg-dark">${escapeHtml(log.action)}</span></td>
          <td class="font-monospace small">${escapeHtml(log.target_id || log.target_type)}</td>
          <td class="small text-muted">${escapeHtml(log.details || "")}</td>
          <td class="small text-muted">${escapeHtml(log.ip_address || "127.0.0.1")}</td>
        </tr>
      `;
      tbody.insertAdjacentHTML("beforeend", tr);
    });
  } catch (err) {
    renderTableState(tbody, 6, err.message || "Không thể tải nhật ký kiểm toán.", "error");
  }
}

// Helpers
function escapeHtml(str) {
  if (str == null) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function inlineJsArg(value) {
  return escapeHtml(JSON.stringify(value));
}

function formatDate(isoStr) {
  if (!isoStr) return "";
  const date = new Date(isoStr);
  return Number.isNaN(date.getTime()) ? String(isoStr) : date.toLocaleString("vi-VN", { hour12: false });
}
