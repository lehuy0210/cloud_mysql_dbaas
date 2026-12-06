/**
 * CLOUD MYSQL DBaaS - DATA EXPLORER & SQL STUDIO SCRIPT
 * Quản lý Bảng (DDL), Trình chạy SQL Console, Xem & Thao tác Dữ liệu CRUD.
 * Tuân thủ: FE-01 (ApiClient), FE-03 (4 states), FE-06, FE-08 (Disable button lúc gửi).
 */

let CURRENT_DB_ID = 0;
let CURRENT_DB_NAME = "";
let CURRENT_PHYSICAL_DB = "";

let allTables = [];
let currentTable = null;
let currentTableColumns = [];
let currentTableRows = [];
let currentPage = 1;
let currentPageSize = 25;
let currentTotalRows = 0;
let currentViewMode = "grid"; // 'grid' hoặc 'json'
let tableDataRequestId = 0;
let schemaRequestId = 0;
let nextColumnRowIndex = 2;
let targetDropTableName = null;

function initDatabaseContext() {
  const dbConfigElem = document.getElementById("explorer-db-config");
  if (dbConfigElem) {
    CURRENT_DB_ID = parseInt(dbConfigElem.getAttribute("data-db-id"), 10) || 0;
    CURRENT_DB_NAME = dbConfigElem.getAttribute("data-display-name") || "";
    CURRENT_PHYSICAL_DB = dbConfigElem.getAttribute("data-physical-name") || "";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initDatabaseContext();
  document.getElementById("dropTableModal").addEventListener("hidden.bs.modal", () => {
    targetDropTableName = null;
  });
  loadTables();
  setupTableFilter();
  setupCreateTableForm();
  setupAddColumnForm();
  setupRenameTableForm();
  setupInsertRowForm();
  setupUpdateRowForm();
  setupSqlKeyboardShortcuts();
  syncLineNumbers();
});

// ==================== QUẢN LÝ DANH SÁCH BẢNG (SIDEBAR) ====================

async function loadTables() {
  const loading = document.getElementById("tables-loading-indicator");
  const listContainer = document.getElementById("tables-list");
  const emptyState = document.getElementById("tables-state-empty");
  const errorState = document.getElementById("tables-state-error");
  loading.classList.remove("d-none");
  emptyState.classList.add("d-none");
  errorState.classList.add("d-none");
  listContainer.innerHTML = "";

  try {
    const res = await ApiClient.get(`/api/v1/databases/${CURRENT_DB_ID}/tables`);
    allTables = res.data || [];
    document.getElementById("total-tables-count").innerText = allTables.length;
    renderTablesList(allTables);

    if (allTables.length === 0) {
      currentTable = null;
      currentTableColumns = [];
      currentTableRows = [];
      tableDataRequestId++;
      schemaRequestId++;
      emptyState.classList.remove("d-none");
      document.getElementById("current-table-title").innerText = "Chưa có bảng dữ liệu";
      document.getElementById("current-table-badge").classList.add("d-none");
      document.getElementById("btn-open-insert-row").disabled = true;
      document.getElementById("btn-open-add-column").disabled = true;
      document.getElementById("btn-refresh-data").disabled = true;
      document.getElementById("data-state-empty").innerHTML =
        `<i class="bi bi-database-x fs-1 text-secondary mb-2"></i>
         <h5>Cơ sở dữ liệu chưa có bảng</h5>
         <p class="text-muted small">Tạo bảng mới ở thanh bên để bắt đầu quản lý dữ liệu.</p>`;
      showDataState("empty");
      document.getElementById("schema-tbody").innerHTML =
        `<tr><td colspan="7" class="text-center text-muted py-3">Chưa có bảng để hiển thị cấu trúc.</td></tr>`;
    } else if (!allTables.some((table) => table.name === currentTable)) {
      selectCurrentTable(allTables[0].name);
    }
  } catch (err) {
    document.getElementById("tables-error-message").innerText =
      err.message || "Không thể tải danh sách bảng.";
    errorState.classList.remove("d-none");
  } finally {
    loading.classList.add("d-none");
  }
}

function renderTablesList(tables) {
  const listContainer = document.getElementById("tables-list");
  listContainer.innerHTML = "";

  if (tables.length === 0) {
    listContainer.innerHTML = `<div class="text-muted small ps-2 py-1" style="font-size: 11px;">${
      allTables.length === 0 ? "(Không có bảng nào)" : "(Không tìm thấy)"
    }</div>`;
    return;
  }

  tables.forEach((tbl) => {
    const isActive = tbl.name === currentTable;
    const itemHtml = `
      <div class="wb-tree-node ${isActive ? "active" : ""}" id="tbl-item-${escapeHtml(tbl.name)}" onclick="selectCurrentTable(${inlineJsArg(tbl.name)})">
        <i class="bi bi-table ${isActive ? "text-primary" : "text-secondary"}" style="font-size: 11px;"></i>
        <span class="text-truncate flex-grow-1" style="font-size: 12px;">${escapeHtml(tbl.name)}</span>
        <span class="badge bg-light text-muted border py-0 px-1" style="font-size: 10px;">${escapeHtml(tbl.row_count)}</span>
        <div class="dropdown" onclick="event.stopPropagation()">
          <button class="btn btn-sm btn-link p-0 text-muted" type="button" data-bs-toggle="dropdown" style="font-size: 11px;">
            <i class="bi bi-three-dots-vertical"></i>
          </button>
          <ul class="dropdown-menu dropdown-menu-end shadow-sm" style="font-size: 0.85rem;">
            <li><button class="dropdown-item" type="button" onclick="openRenameModal(${inlineJsArg(tbl.name)})"><i class="bi bi-pencil me-2"></i>Đổi tên bảng</button></li>
            <li><hr class="dropdown-divider"></li>
            <li><button class="dropdown-item text-danger" type="button" onclick="dropTable(${inlineJsArg(tbl.name)})"><i class="bi bi-trash me-2"></i>Xóa bảng</button></li>
          </ul>
        </div>
      </div>
    `;
    listContainer.insertAdjacentHTML("beforeend", itemHtml);
  });
}

function renderTableMessage(tbody, columnCount, message, state) {
  const row = document.createElement("tr");
  const cell = document.createElement("td");
  cell.colSpan = columnCount;
  cell.className = `text-center py-3 ${state === "error" ? "text-danger" : "text-muted"}`;
  if (state === "error") {
    cell.setAttribute("role", "alert");
    cell.textContent = message;
  } else {
    cell.setAttribute("role", "status");
    cell.setAttribute("aria-live", "polite");
    if (state === "loading") {
      const spinner = document.createElement("span");
      spinner.className = "spinner-border spinner-border-sm text-primary me-2";
      spinner.setAttribute("aria-hidden", "true");
      cell.append(spinner);
    }
    cell.append(document.createTextNode(message));
  }
  row.append(cell);
  tbody.replaceChildren(row);
}

function setupTableFilter() {
  const searchInput = document.getElementById("search-tables-input");
  searchInput.addEventListener("input", () => {
    const query = searchInput.value.trim().toLowerCase();
    const filtered = allTables.filter((t) => t.name.toLowerCase().includes(query));
    renderTablesList(filtered);
  });
}

function selectCurrentTable(tableName) {
  currentTable = tableName;
  currentPage = 1;
  document.getElementById("data-state-empty").innerHTML =
    `<i class="bi bi-inbox fs-1 text-secondary mb-2"></i>
     <h5>Bảng này hiện chưa có dòng dữ liệu nào</h5>
     <p class="text-muted small">Hãy nhấn nút bên dưới để chèn dòng dữ liệu đầu tiên vào MySQL.</p>
     <button class="btn btn-primary btn-sm" onclick="openInsertRowModal()">
       <i class="bi bi-plus-circle me-1"></i> Thêm Dòng Đầu Tiên
     </button>`;

  // Cập nhật giao diện tree node
  document.querySelectorAll(".wb-tree-node").forEach((el) => el.classList.remove("active"));
  const activeItem = document.getElementById(`tbl-item-${tableName}`);
  if (activeItem) {
    activeItem.classList.add("active");
  }

  const titleEl = document.getElementById("current-table-title");
  if (titleEl) titleEl.innerText = tableName;
  const tabDataTitle = document.getElementById("tab-data-title");
  if (tabDataTitle) tabDataTitle.innerText = `${tableName} (Grid)`;
  const infoTableName = document.getElementById("info-table-name");
  if (infoTableName) infoTableName.innerText = tableName;

  const badge = document.getElementById("current-table-badge");
  if (badge) {
    badge.classList.remove("d-none");
    badge.innerText = `CSDL: ${CURRENT_DB_NAME}`;
  }

  // Bật các nút chức năng
  document.getElementById("btn-open-insert-row").disabled = false;
  document.getElementById("btn-open-add-column").disabled = false;
  document.getElementById("btn-refresh-data").disabled = false;

  // Nạp dữ liệu và cấu trúc
  loadTableData();
  loadTableSchema();
}

// ==================== XEM VÀ CRUD DỮ LIỆU BẢNG (TAB 1) ====================

function showDataState(state) {
  const selectTable = document.getElementById("data-state-select-table");
  const loading = document.getElementById("data-state-loading");
  const empty = document.getElementById("data-state-empty");
  const error = document.getElementById("data-state-error");
  const grid = document.getElementById("grid-view-container");
  const jsonView = document.getElementById("json-view-container");
  const paginationBar = document.getElementById("pagination-bar");

  selectTable.classList.add("d-none");
  loading.classList.add("d-none");
  empty.classList.add("d-none");
  error.classList.add("d-none");
  grid.classList.add("d-none");
  jsonView.classList.add("d-none");
  paginationBar.classList.add("d-none");

  if (state === "select") selectTable.classList.remove("d-none");
  if (state === "loading") loading.classList.remove("d-none");
  if (state === "empty") empty.classList.remove("d-none");
  if (state === "error") error.classList.remove("d-none");
  if (state === "data") {
    if (currentViewMode === "grid") grid.classList.remove("d-none");
    else jsonView.classList.remove("d-none");
    paginationBar.classList.remove("d-none");
  }
}

async function loadTableData(page = 1) {
  if (!currentTable) return;
  const requestedTable = currentTable;
  const requestId = ++tableDataRequestId;
  currentPage = page;
  showDataState("loading");

  try {
    const res = await ApiClient.get(
      `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(requestedTable)}/data?page=${currentPage}&pageSize=${currentPageSize}`
    );
    if (requestId !== tableDataRequestId || requestedTable !== currentTable) return;

    currentTableColumns = res.columns || [];
    currentTableRows = res.rows || [];
    currentTotalRows = res.total || 0;

    const lastPage = Math.max(1, Math.ceil(currentTotalRows / currentPageSize));
    if (currentPage > lastPage) {
      loadTableData(lastPage);
      return;
    }

    if (currentTotalRows === 0) {
      showDataState("empty");
    } else {
      renderTableGrid(currentTableColumns, currentTableRows);
      renderJsonView(currentTableRows);
      updatePagination(currentTotalRows, currentPage, currentPageSize);
      showDataState("data");
    }
  } catch (err) {
    if (requestId !== tableDataRequestId || requestedTable !== currentTable) return;
    document.getElementById("data-error-msg").innerText = err.message || "Lỗi tải dữ liệu";
    showDataState("error");
  }
}

function reloadCurrentTableData() {
  loadTableData(currentPage);
}

function renderTableGrid(columns, rows) {
  const thead = document.getElementById("main-data-thead");
  const tbody = document.getElementById("main-data-tbody");
  thead.innerHTML = "";
  tbody.innerHTML = "";

  // Render Cột tiêu đề
  let headerHtml = "<tr><th class='row-number-column'>#</th>";
  columns.forEach((col) => {
    headerHtml += `
      <th>
        <span>${escapeHtml(col.name)}</span>
        <span class="col-type-badge">${escapeHtml(col.type).toUpperCase()}</span>
      </th>
    `;
  });
  headerHtml += "<th class='row-actions-column text-end'>Thao tác</th></tr>";
  thead.innerHTML = headerHtml;

  // Tìm khóa chính
  const pkCol = columns.find((c) => c.key === "PRI")?.name || (columns.length > 0 ? columns[0].name : "id");

  // Render các Dòng dữ liệu
  rows.forEach((row, index) => {
    const rowNum = (currentPage - 1) * currentPageSize + index + 1;
    const pkVal = row[pkCol];

    let rowHtml = `<tr><td class="text-muted small">${rowNum}</td>`;
    columns.forEach((col) => {
      const val = row[col.name];
      const displayVal = val === null ? "<span class='badge bg-light text-muted border'>NULL</span>" : escapeHtml(val);
      rowHtml += `<td class="font-monospace small">${displayVal}</td>`;
    });

    rowHtml += `
      <td class="text-end">
        <button class="btn btn-outline-primary btn-sm py-0 px-1 me-1" onclick="openUpdateRowModal(${inlineJsArg(pkCol)}, ${inlineJsArg(pkVal)})" title="Sửa dòng" aria-label="Sửa dòng ${rowNum}">
          <i class="bi bi-pencil"></i>
        </button>
        <button class="btn btn-outline-danger btn-sm py-0 px-1" onclick="deleteTableRow(${inlineJsArg(pkCol)}, ${inlineJsArg(pkVal)})" title="Xóa dòng" aria-label="Xóa dòng ${rowNum}">
          <i class="bi bi-trash"></i>
        </button>
      </td>
    </tr>`;
    tbody.insertAdjacentHTML("beforeend", rowHtml);
  });
}

function renderJsonView(rows) {
  const pre = document.getElementById("json-viewer-content");
  pre.innerText = JSON.stringify(rows, null, 2);
}

function switchDataView(mode) {
  if (!["grid", "json"].includes(mode)) return;
  currentViewMode = mode;
  const btnGrid = document.getElementById("btn-view-grid");
  const btnJson = document.getElementById("btn-view-json");
  const gridView = document.getElementById("grid-view-container");
  const jsonView = document.getElementById("json-view-container");

  if (mode === "grid") {
    btnGrid.classList.add("active");
    btnJson.classList.remove("active");
    gridView.classList.remove("d-none");
    jsonView.classList.add("d-none");
  } else {
    btnJson.classList.add("active");
    btnGrid.classList.remove("active");
    jsonView.classList.remove("d-none");
    gridView.classList.add("d-none");
  }
}

function updatePagination(total, page, pageSize) {
  const start = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = Math.min(page * pageSize, total);
  document.getElementById("pagination-info").innerText = `Hiển thị ${start} - ${end} của ${total} dòng`;

  const btnPrev = document.getElementById("btn-prev-page");
  const btnNext = document.getElementById("btn-next-page");

  btnPrev.disabled = page <= 1;
  btnNext.disabled = end >= total;
}

function goToPrevPage() {
  if (currentPage > 1) loadTableData(currentPage - 1);
}

function goToNextPage() {
  loadTableData(currentPage + 1);
}

function changePageSize() {
  const select = document.getElementById("select-page-size");
  currentPageSize = parseInt(select.value, 10);
  loadTableData(1);
}

// ==================== CẤU TRÚC BẢNG SCHEMA (TAB 3) ====================

async function loadTableSchema() {
  if (!currentTable) return;
  const requestedTable = currentTable;
  const requestId = ++schemaRequestId;
  const tbody = document.getElementById("schema-tbody");
  renderTableMessage(tbody, 7, "Đang tải cấu trúc bảng...", "loading");

  try {
    const res = await ApiClient.get(
      `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(requestedTable)}/schema`
    );
    if (requestId !== schemaRequestId || requestedTable !== currentTable) return;
    const schema = res.data || [];
    tbody.innerHTML = "";
    if (schema.length === 0) {
      renderTableMessage(tbody, 7, "Bảng chưa có thông tin cột.", "empty");
      return;
    }

    schema.forEach((col) => {
      const isPk = col.Key === "PRI";
      const keyBadge = isPk ? `<span class="badge bg-warning text-dark"><i class="bi bi-key-fill"></i> PRIMARY</span>` : "";
      const extraBadge = col.Extra
        ? `<span class="badge bg-secondary font-monospace">${escapeHtml(col.Extra)}</span>`
        : "";

      const tr = `
        <tr>
          <td class="fw-semibold font-monospace">${escapeHtml(col.Field)}</td>
          <td><span class="badge bg-info-subtle text-info-emphasis border">${escapeHtml(col.Type)}</span></td>
          <td>${col.Null === "YES" ? '<span class="text-success small">Có</span>' : '<span class="text-danger small">Không</span>'}</td>
          <td>${keyBadge}</td>
          <td class="font-monospace small text-muted">${col.Default !== null ? escapeHtml(col.Default) : "NULL"}</td>
          <td>${extraBadge}</td>
          <td>
            ${
              isPk
                ? '<span class="text-muted small">Cố định</span>'
                : `<button class="btn btn-outline-danger btn-sm py-0 px-2" onclick="dropColumn(${inlineJsArg(col.Field)})" title="Xóa cột" aria-label="Xóa cột ${escapeHtml(col.Field)}"><i class="bi bi-trash"></i></button>`
            }
          </td>
        </tr>
      `;
      tbody.insertAdjacentHTML("beforeend", tr);
    });

    // Cập nhật Information Pane bên Navigator (Screenshot 2)
    const infoColumnsList = document.getElementById("info-columns-list");
    if (infoColumnsList) {
      let colText = "";
      schema.forEach((col) => {
        let flags = "";
        if (col.Extra && col.Extra.toLowerCase().includes("auto_increment")) flags += " AI";
        if (col.Key === "PRI") flags += " PK";
        colText += `  <strong>${escapeHtml(col.Field)}</strong>\t${escapeHtml(col.Type)}${flags}\n`;
      });
      infoColumnsList.innerHTML = colText || "<em>(không có cột)</em>";
    }
  } catch (err) {
    if (requestId !== schemaRequestId || requestedTable !== currentTable) return;
    renderTableMessage(tbody, 7, err.message || "Không thể tải cấu trúc bảng.", "error");
  }
}

// ==================== TRÌNH THỰC THI SQL CONSOLE (TAB 2) ====================

function setupSqlKeyboardShortcuts() {
  const textarea = document.getElementById("sql-console-input");
  textarea.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      executeCustomSql();
    }
  });
}

function insertSqlSnippet(type) {
  const textarea = document.getElementById("sql-console-input");
  const targetTbl = currentTable || "welcome_notes";
  const safeTable = String(targetTbl).replace(/`/g, "``");

  if (type === "SELECT") textarea.value = `SELECT * FROM \`${safeTable}\` LIMIT 20;`;
  if (type === "WHERE") textarea.value = `SELECT * FROM \`${safeTable}\` WHERE \`id\` = 1;`;
  if (type === "ORDER_BY") textarea.value = `SELECT * FROM \`${safeTable}\` ORDER BY \`id\` DESC LIMIT 10;`;
  if (type === "COUNT") textarea.value = `SELECT COUNT(*) AS total_records FROM \`${safeTable}\`;`;
  textarea.focus();
}

async function executeCustomSql() {
  const textarea = document.getElementById("sql-console-input");
  const runBtn = document.getElementById("btn-run-sql");
  const resultsPanel = document.getElementById("sql-results-panel");
  const errorBox = document.getElementById("sql-result-error");
  const thead = document.getElementById("sql-result-thead");
  const tbody = document.getElementById("sql-result-tbody");
  const statBadge = document.getElementById("sql-stat-badge");

  const sql = textarea.value.trim();
  if (!sql) {
    ApiClient.showToast("Vui lòng nhập câu lệnh SQL cần thực thi", "warning");
    textarea.focus();
    return;
  }

  resultsPanel.classList.remove("d-none");
  errorBox.classList.add("d-none");
  statBadge.replaceChildren();
  thead.innerHTML = "";
  tbody.innerHTML = `<tr><td class="text-center py-3" role="status" aria-live="polite"><div class="spinner-border spinner-border-sm text-success" aria-hidden="true"></div> Đang thực thi câu lệnh SQL...</td></tr>`;

  try {
    const res = await ApiClient.post(
      `/api/v1/databases/${CURRENT_DB_ID}/sql/execute`,
      { sql },
      runBtn
    );

    const data = res.data;
    const durationStr = (data.execution_time_ms / 1000).toFixed(3) + " sec";
    statBadge.innerHTML = `<span class="badge bg-success me-2">Thời gian: ${data.execution_time_ms} ms</span>`;

    if (data.is_query) {
      statBadge.insertAdjacentHTML(
        "beforeend",
        `<span class="badge bg-primary">Kết quả: ${data.row_count} dòng</span>`
      );

      // Render Headers
      let headerHtml = "<tr>";
      data.columns.forEach((c) => (headerHtml += `<th>${escapeHtml(c)}</th>`));
      headerHtml += "</tr>";
      thead.innerHTML = headerHtml;

      // Render Rows
      tbody.innerHTML = "";
      if (data.rows.length === 0) {
        tbody.innerHTML = `<tr><td colspan="${data.columns.length}" class="text-center text-muted py-3">Truy vấn không trả về dòng dữ liệu nào</td></tr>`;
      } else {
        data.rows.forEach((row) => {
          let tr = "<tr>";
          data.columns.forEach((c) => {
            const v = row[c];
            tr += `<td class="font-monospace small">${v === null ? "<span class='badge bg-light text-muted border'>NULL</span>" : escapeHtml(v)}</td>`;
          });
          tr += "</tr>";
          tbody.insertAdjacentHTML("beforeend", tr);
        });
      }

      logActionOutput(sql, `${data.row_count} row(s) returned`, durationStr, true);
    } else {
      // DML / DDL statement
      statBadge.insertAdjacentHTML(
        "beforeend",
        `<span class="badge bg-info">Số dòng ảnh hưởng: ${data.affected_rows}</span>`
      );
      thead.innerHTML = "";
      tbody.innerHTML = `
        <tr>
          <td class="text-success p-3">
            <i class="bi bi-check-circle-fill me-2"></i>
            Thực thi thành công! Số dòng bị ảnh hưởng: <strong>${data.affected_rows}</strong>.
          </td>
        </tr>
      `;
      logActionOutput(sql, `${data.affected_rows} row(s) affected`, durationStr, true);
      // Tải lại bảng nếu câu lệnh vừa sửa đổi cấu trúc hoặc dữ liệu
      reloadCurrentTableData();
      loadTables();
    }
  } catch (err) {
    errorBox.classList.remove("d-none");
    errorBox.innerText = err.message || "Lỗi thực thi SQL";
    tbody.innerHTML = "";
    logActionOutput(sql, err.message || "Error executing SQL", "0.000 sec", false);
  }
}

// ==================== WORKBENCH UTILITIES & ACTION OUTPUT ====================

let actionOutputIndex = 1;

function logActionOutput(actionText, messageText, durationText, isSuccess) {
  const tbody = document.getElementById("action-output-tbody");
  if (!tbody) return;
  actionOutputIndex++;
  const timeStr = new Date().toTimeString().split(" ")[0];
  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td>${actionOutputIndex}</td>
    <td class="text-center ${isSuccess ? "text-success" : "text-danger"}">
      <i class="bi ${isSuccess ? "bi-check-circle-fill" : "bi-x-circle-fill"}"></i>
    </td>
    <td class="text-muted font-monospace">${timeStr}</td>
    <td class="font-monospace text-truncate text-dark" style="max-width: 380px;" title="${escapeHtml(actionText)}">${escapeHtml(actionText)}</td>
    <td class="${isSuccess ? "text-dark" : "text-danger font-monospace"} text-truncate" style="max-width: 280px;" title="${escapeHtml(messageText)}">${escapeHtml(messageText)}</td>
    <td class="font-monospace text-muted">${escapeHtml(durationText)}</td>
  `;
  tbody.prepend(tr);
}

function clearActionOutput() {
  const tbody = document.getElementById("action-output-tbody");
  if (tbody) tbody.innerHTML = "";
  actionOutputIndex = 0;
}

function syncLineNumbers() {
  const textarea = document.getElementById("sql-console-input");
  const gutter = document.getElementById("sql-line-gutter");
  if (!textarea || !gutter) return;
  const lineCount = (textarea.value.match(/\n/g) || []).length + 1;
  let linesHtml = "";
  for (let i = 1; i <= Math.max(lineCount, 6); i++) {
    linesHtml += `<div>${i}</div>`;
  }
  gutter.innerHTML = linesHtml;
}

function syncGutterScroll() {
  const textarea = document.getElementById("sql-console-input");
  const gutter = document.getElementById("sql-line-gutter");
  if (textarea && gutter) {
    gutter.scrollTop = textarea.scrollTop;
  }
}

function clearSqlEditor() {
  const textarea = document.getElementById("sql-console-input");
  if (textarea) {
    textarea.value = "";
    syncLineNumbers();
    textarea.focus();
  }
}

function applySqlLimit() {
  const select = document.getElementById("sql-limit-select");
  const textarea = document.getElementById("sql-console-input");
  if (!select || !textarea) return;
  const val = select.value;
  if (val === "none") return;
  let sql = textarea.value.trim();
  if (!sql) return;
  if (/LIMIT\s+\d+\s*;?$/i.test(sql)) {
    sql = sql.replace(/LIMIT\s+\d+\s*;?$/i, `LIMIT ${val};`);
  } else {
    sql = sql.replace(/;?$/, ` LIMIT ${val};`);
  }
  textarea.value = sql;
  syncLineNumbers();
}

function toggleTreeSection(sectionId) {
  const section = document.getElementById(sectionId);
  const icon = document.getElementById("icon-tables-toggle");
  if (!section) return;
  if (section.classList.contains("d-none")) {
    section.classList.remove("d-none");
    if (icon) {
      icon.classList.remove("bi-chevron-right");
      icon.classList.add("bi-chevron-down");
    }
  } else {
    section.classList.add("d-none");
    if (icon) {
      icon.classList.remove("bi-chevron-down");
      icon.classList.add("bi-chevron-right");
    }
  }
}

// ==================== CÁC MODAL HÀNH ĐỘNG DDL & CRUD ====================

// --- 1. Tạo Bảng ---
function setupCreateTableForm() {
  const form = document.getElementById("create-table-form");
  const submitBtn = document.getElementById("btn-submit-create-table");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const tableName = document.getElementById("new-table-name").value.trim();
    if (!tableName) return;

    const columnRows = document.querySelectorAll(".col-definition-row");
    const columns = [];

    columnRows.forEach((row) => {
      const name = row.querySelector(".col-name-input").value.trim();
      const type = row.querySelector(".col-type-select").value;
      const nullable = row.querySelector(".col-null-check").checked;
      if (name) {
        columns.push({ name, data_type: type, is_nullable: nullable });
      }
    });

    try {
      await ApiClient.post(
        `/api/v1/databases/${CURRENT_DB_ID}/tables`,
        { table_name: tableName, columns },
        submitBtn
      );
      ApiClient.showToast(`Đã tạo bảng '${tableName}' thành công!`, "success");
      bootstrap.Modal.getInstance(document.getElementById("createTableModal")).hide();
      form.reset();
      await loadTables();
      selectCurrentTable(tableName);
    } catch (err) {
      ApiClient.showToast(err.message || "Tạo bảng thất bại", "danger");
    }
  });
}

function addNewColumnRow() {
  const container = document.getElementById("create-table-cols-list");
  const rowIndex = nextColumnRowIndex++;
  const nullableId = `initial-column-nullable-${rowIndex}`;
  const html = `
    <div class="row g-2 align-items-center col-definition-row">
      <div class="col-4">
        <input type="text" class="form-control form-control-sm col-name-input" placeholder="Tên cột" aria-label="Tên cột ban đầu ${rowIndex}" required>
      </div>
      <div class="col-4">
        <select class="form-select form-select-sm col-type-select" aria-label="Kiểu dữ liệu cột ban đầu ${rowIndex}">
          <option value="VARCHAR(255)">VARCHAR(255)</option>
          <option value="INT">INT</option>
          <option value="TEXT">TEXT</option>
          <option value="DECIMAL(10,2)">DECIMAL(10,2)</option>
          <option value="DATETIME">DATETIME</option>
          <option value="DATE">DATE</option>
          <option value="BOOLEAN">BOOLEAN</option>
        </select>
      </div>
      <div class="col-3">
        <div class="form-check form-check-inline small mt-1">
          <input class="form-check-input col-null-check" type="checkbox" id="${nullableId}" checked>
          <label class="form-check-label" for="${nullableId}">NULL</label>
        </div>
      </div>
      <div class="col-1 text-end">
        <button type="button" class="btn btn-outline-danger btn-sm py-0 px-2" onclick="removeColumnRow(this)"><i class="bi bi-x"></i></button>
      </div>
    </div>
  `;
  container.insertAdjacentHTML("beforeend", html);
}

function removeColumnRow(btn) {
  const rows = document.querySelectorAll(".col-definition-row");
  if (rows.length > 1) {
    btn.closest(".col-definition-row").remove();
  } else {
    ApiClient.showToast("Bảng cần có ít nhất một cột", "warning");
  }
}

// --- 2. Thêm Cột ---
function openAddColumnModal() {
  const modal = new bootstrap.Modal(document.getElementById("addColumnModal"));
  modal.show();
}

function setupAddColumnForm() {
  const form = document.getElementById("add-column-form");
  const submitBtn = document.getElementById("btn-submit-add-col");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!currentTable) return;

    const colName = document.getElementById("add-col-name").value.trim();
    const colType = document.getElementById("add-col-type").value;
    const isNullable = document.getElementById("add-col-nullable").checked;
    const defaultVal = document.getElementById("add-col-default").value.trim();

    try {
      await ApiClient.post(
        `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(currentTable)}/columns`,
        {
          column_name: colName,
          data_type: colType,
          is_nullable: isNullable,
          default_value: defaultVal || null,
        },
        submitBtn
      );
      ApiClient.showToast(`Đã thêm cột '${colName}' thành công!`, "success");
      bootstrap.Modal.getInstance(document.getElementById("addColumnModal")).hide();
      form.reset();
      loadTableSchema();
      reloadCurrentTableData();
    } catch (err) {
      ApiClient.showToast(err.message || "Thêm cột thất bại", "danger");
    }
  });
}

// --- 3. Xóa Cột ---
async function dropColumn(columnName) {
  if (!confirm(`Bạn có chắc chắn muốn xóa cột '${columnName}'? Dữ liệu cột này sẽ mất vĩnh viễn.`)) return;

  try {
    await ApiClient.delete(
      `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(currentTable)}/columns/${encodeURIComponent(columnName)}`
    );
    ApiClient.showToast(`Đã xóa cột '${columnName}' thành công!`, "success");
    loadTableSchema();
    reloadCurrentTableData();
  } catch (err) {
    ApiClient.showToast(err.message || "Xóa cột thất bại", "danger");
  }
}

// --- 4. Đổi Tên Bảng ---
function openRenameModal(tableName) {
  document.getElementById("rename-old-name").value = tableName;
  document.getElementById("rename-new-name").value = tableName;
  const modal = new bootstrap.Modal(document.getElementById("renameTableModal"));
  modal.show();
}

function setupRenameTableForm() {
  const form = document.getElementById("rename-table-form");
  const submitBtn = document.getElementById("btn-submit-rename-table");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const oldName = document.getElementById("rename-old-name").value;
    const newName = document.getElementById("rename-new-name").value.trim();
    if (!newName || oldName === newName) return;

    try {
      await ApiClient.post(
        `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(oldName)}/rename`,
        { new_table_name: newName },
        submitBtn
      );
      ApiClient.showToast(`Đã đổi tên bảng thành '${newName}'!`, "success");
      bootstrap.Modal.getInstance(document.getElementById("renameTableModal")).hide();
      await loadTables();
      selectCurrentTable(newName);
    } catch (err) {
      ApiClient.showToast(err.message || "Đổi tên bảng thất bại", "danger");
    }
  });
}

// --- 5. Xóa Bảng ---
async function dropTable(tableName) {
  targetDropTableName = tableName;
  document.getElementById("drop-table-name").textContent = tableName;
  bootstrap.Modal.getOrCreateInstance(document.getElementById("dropTableModal")).show();
}

async function confirmDropTable() {
  if (!targetDropTableName) return;
  const tableName = targetDropTableName;
  const confirmButton = document.getElementById("btn-confirm-drop-table");
  try {
    await ApiClient.delete(
      `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(tableName)}`,
      null,
      confirmButton
    );
    ApiClient.showToast(`Đã xóa bảng '${tableName}' thành công!`, "success");
    if (currentTable === tableName) currentTable = null;
    bootstrap.Modal.getInstance(document.getElementById("dropTableModal")).hide();
    await loadTables();
  } catch (err) {
    ApiClient.showToast(err.message || "Xóa bảng thất bại", "danger");
  }
}

// --- 6. Thêm Dòng Dữ Liệu (Insert Row) ---
function openInsertRowModal() {
  if (!currentTable || currentTableColumns.length === 0) return;
  const container = document.getElementById("insert-row-fields-container");
  container.innerHTML = "";

  let fieldIndex = 0;
  currentTableColumns.forEach((col) => {
    // Tự động bỏ qua cột AUTO_INCREMENT
    if (col.key === "PRI" && col.name === "id") return;

    const fieldId = `insert-field-${fieldIndex++}`;
    const inputType = col.type.includes("int") || col.type.includes("decimal") ? "number" : "text";
    const fieldHtml = `
      <div class="mb-3">
        <label for="${fieldId}" class="form-label fw-semibold small">
          ${escapeHtml(col.name)}
          <span class="col-type-badge">${escapeHtml(col.type).toUpperCase()}</span>
          ${col.is_nullable === "NO" ? '<span class="text-danger">*</span>' : ""}
        </label>
        <input id="${fieldId}" type="${inputType}" class="form-control insert-field-input" data-col="${escapeHtml(col.name)}" placeholder="Nhập giá trị..." ${col.is_nullable === "NO" ? "required" : ""}>
      </div>
    `;
    container.insertAdjacentHTML("beforeend", fieldHtml);
  });

  const modal = new bootstrap.Modal(document.getElementById("insertRowModal"));
  modal.show();
}

function setupInsertRowForm() {
  const form = document.getElementById("insert-row-form");
  const submitBtn = document.getElementById("btn-submit-insert-row");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const inputs = document.querySelectorAll(".insert-field-input");
    const rowData = {};

    inputs.forEach((inp) => {
      const col = inp.getAttribute("data-col");
      rowData[col] = inp.value;
    });

    try {
      await ApiClient.post(
        `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(currentTable)}/rows`,
        { row_data: rowData },
        submitBtn
      );
      ApiClient.showToast("Thêm dòng dữ liệu thành công!", "success");
      bootstrap.Modal.getInstance(document.getElementById("insertRowModal")).hide();
      form.reset();
      reloadCurrentTableData();
    } catch (err) {
      ApiClient.showToast(err.message || "Thêm dòng thất bại", "danger");
    }
  });
}

// --- 7. Cập Nhật Dòng Dữ Liệu (Update Row) ---
let targetUpdatePkCol = null;
let targetUpdatePkVal = null;

function openUpdateRowModal(pkCol, pkVal) {
  const row = currentTableRows.find((r) => String(r[pkCol]) === String(pkVal));
  if (!row) return;

  targetUpdatePkCol = pkCol;
  targetUpdatePkVal = pkVal;

  const container = document.getElementById("update-row-fields-container");
  container.innerHTML = "";

  currentTableColumns.forEach((col) => {
    const isPk = col.name === pkCol;
    const val = row[col.name] !== null ? row[col.name] : "";
    const inputType = col.type.includes("int") || col.type.includes("decimal") ? "number" : "text";

    const fieldHtml = `
      <div class="mb-3">
        <label class="form-label fw-semibold small">
          ${escapeHtml(col.name)}
          <span class="col-type-badge">${escapeHtml(col.type).toUpperCase()}</span>
          ${isPk ? '<span class="badge bg-warning text-dark ms-1">Khóa chính (Readonly)</span>' : ""}
        </label>
        <input type="${inputType}" class="form-control update-field-input ${isPk ? "bg-light" : ""}" data-col="${escapeHtml(col.name)}" value="${escapeHtml(val)}" ${isPk ? "readonly" : ""}>
      </div>
    `;
    container.insertAdjacentHTML("beforeend", fieldHtml);
  });

  const modal = new bootstrap.Modal(document.getElementById("updateRowModal"));
  modal.show();
}

function setupUpdateRowForm() {
  const form = document.getElementById("update-row-form");
  const submitBtn = document.getElementById("btn-submit-update-row");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!targetUpdatePkCol) return;

    const inputs = document.querySelectorAll(".update-field-input");
    const updateData = {};

    inputs.forEach((inp) => {
      const col = inp.getAttribute("data-col");
      if (col !== targetUpdatePkCol) {
        updateData[col] = inp.value;
      }
    });

    try {
      await ApiClient.put(
        `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(currentTable)}/rows`,
        {
          pk_col: targetUpdatePkCol,
          pk_val: targetUpdatePkVal,
          update_data: updateData,
        },
        submitBtn
      );
      ApiClient.showToast("Cập nhật dòng dữ liệu thành công!", "success");
      bootstrap.Modal.getInstance(document.getElementById("updateRowModal")).hide();
      reloadCurrentTableData();
    } catch (err) {
      ApiClient.showToast(err.message || "Cập nhật dòng thất bại", "danger");
    }
  });
}

// --- 8. Xóa Dòng Dữ Liệu (Delete Row) ---
async function deleteTableRow(pkCol, pkVal) {
  if (!confirm(`Bạn có chắc muốn xóa dòng có ${pkCol}=${pkVal}?`)) return;

  try {
    await ApiClient.delete(
      `/api/v1/databases/${CURRENT_DB_ID}/tables/${encodeURIComponent(currentTable)}/rows`,
      { pk_col: pkCol, pk_val: pkVal }
    );
    ApiClient.showToast("Xóa dòng thành công!", "success");
    reloadCurrentTableData();
  } catch (err) {
    ApiClient.showToast(err.message || "Xóa dòng thất bại", "danger");
  }
}

// Helpers
function escapeHtml(str) {
  if (str === null || str === undefined) return "";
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
