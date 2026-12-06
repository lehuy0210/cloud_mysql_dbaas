/**
 * CLOUD MYSQL DBaaS - UNIFIED API CLIENT
 * Tuân thủ: FE-01 (Toàn bộ lời gọi API tập trung một nơi), FE-06, FE-08 (Disable button lúc gửi).
 */

const ApiClient = {
  /**
   * Phương thức gọi HTTP chung bọc fetch.
   */
  async request(endpoint, options = {}, submitButton = null) {
    let originalButtonHtml = "";
    let wasDisabled = false;
    if (submitButton) {
      originalButtonHtml = submitButton.innerHTML;
      wasDisabled = submitButton.disabled;
      submitButton.disabled = true;
      submitButton.setAttribute("aria-busy", "true");
      submitButton.innerHTML = `<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span> Đang xử lý...`;
    }

    try {
      const defaultHeaders = {
        "Content-Type": "application/json",
        "Accept": "application/json",
      };

      const config = {
        ...options,
        headers: {
          ...defaultHeaders,
          ...(options.headers || {}),
        },
      };

      if (config.body && typeof config.body === "object") {
        config.body = JSON.stringify(config.body);
      }

      const response = await fetch(endpoint, config);
      let data;
      try {
        data = await response.json();
      } catch {
        data = null;
      }

      if (!response.ok) {
        const errorMessage = data?.error?.message || `Lỗi máy chủ (${response.status})`;
        const errorDetails = data?.error?.details || [];
        const error = new Error(errorMessage);
        error.status = response.status;
        error.code = data?.error?.code;
        error.details = errorDetails;
        throw error;
      }

      if (data === null) {
        throw new Error("Máy chủ trả về dữ liệu không đúng định dạng.");
      }

      return data;
    } catch (err) {
      console.warn("API Error:", err);
      throw err;
    } finally {
      if (submitButton) {
        submitButton.disabled = wasDisabled;
        submitButton.removeAttribute("aria-busy");
        submitButton.innerHTML = originalButtonHtml;
      }
    }
  },

  get(endpoint) {
    return this.request(endpoint, { method: "GET" });
  },

  post(endpoint, body, submitButton = null) {
    return this.request(endpoint, { method: "POST", body }, submitButton);
  },

  put(endpoint, body, submitButton = null) {
    return this.request(endpoint, { method: "PUT", body }, submitButton);
  },

  patch(endpoint, body, submitButton = null) {
    return this.request(endpoint, { method: "PATCH", body }, submitButton);
  },

  delete(endpoint, body = null, submitButton = null) {
    return this.request(endpoint, { method: "DELETE", body }, submitButton);
  },

  /**
   * Hiển thị thông báo Toast chuẩn Bootstrap 5.
   */
  showToast(message, type = "success") {
    let container = document.getElementById("toast-container-root");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container-root";
      container.className = "toast-container-custom";
      document.body.appendChild(container);
    }

    const toastId = `toast_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const bgClass = type === "success" ? "bg-success text-white" : type === "danger" ? "bg-danger text-white" : "bg-warning text-dark";
    const icon = type === "success" ? "bi-check-circle-fill" : "bi-exclamation-triangle-fill";

    const toastElem = document.createElement("div");
    toastElem.id = toastId;
    toastElem.className = `toast align-items-center ${bgClass} border-0 shadow-lg`;
    toastElem.setAttribute("role", type === "danger" ? "alert" : "status");
    toastElem.setAttribute("aria-live", type === "danger" ? "assertive" : "polite");
    toastElem.setAttribute("aria-atomic", "true");

    const row = document.createElement("div");
    row.className = "d-flex";
    const body = document.createElement("div");
    body.className = "toast-body d-flex align-items-center gap-2";
    const iconElement = document.createElement("i");
    iconElement.className = `bi ${icon} fs-5`;
    iconElement.setAttribute("aria-hidden", "true");
    const messageElement = document.createElement("div");
    messageElement.textContent = String(message);
    const closeButton = document.createElement("button");
    closeButton.type = "button";
    closeButton.className = `btn-close ${type === "warning" ? "" : "btn-close-white"} me-2 m-auto`;
    closeButton.setAttribute("data-bs-dismiss", "toast");
    closeButton.setAttribute("aria-label", "Đóng thông báo");
    body.append(iconElement, messageElement);
    row.append(body, closeButton);
    toastElem.append(row);
    container.append(toastElem);
    const bsToast = new bootstrap.Toast(toastElem, { delay: 4000 });
    bsToast.show();

    toastElem.addEventListener("hidden.bs.toast", () => {
      toastElem.remove();
    });
  },

  /**
   * Sao chép văn bản vào Clipboard kèm phản hồi thông báo.
   */
  copyToClipboard(text, successMessage = "Đã sao chép chuỗi kết nối!") {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => {
        this.showToast(successMessage, "success");
      }).catch(() => {
        this.fallbackCopy(text, successMessage);
      });
    } else {
      this.fallbackCopy(text, successMessage);
    }
  },

  fallbackCopy(text, successMessage) {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    document.body.appendChild(textarea);
    textarea.select();
    try {
      if (!document.execCommand("copy")) {
        throw new Error("Trình duyệt từ chối sao chép");
      }
      this.showToast(successMessage, "success");
    } catch {
      this.showToast("Không thể tự động sao chép. Vui lòng copy thủ công", "warning");
    }
    document.body.removeChild(textarea);
  }
};
