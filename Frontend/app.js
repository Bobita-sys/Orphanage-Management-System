const API_ROOT = "http://127.0.0.1:5000";
const API_URL = `${API_ROOT}/api/records`;
const records = {};

const tableConfig = {
    children: {
        primaryKey: "child_id",
        tableId: "studentsTable",
        columns: ["child_id", "name", "age", "gender", "Status", "Admission_date", "Email"],
        privateColumns: ["Email"],
        fields: [
            { name: "child_id", label: "Child ID", type: "number", required: true },
            { name: "name", label: "Name", type: "text" },
            { name: "age", label: "Age", type: "number" },
            { name: "gender", label: "Gender", type: "text" },
            { name: "Admission_date", label: "Admission Date", type: "date", required: true },
            { name: "Status", label: "Status", type: "select", options: ["Active", "Adopted"], defaultValue: "Active" },
            { name: "Email", label: "Email", type: "email" }
        ]
    },
    health_records: {
        primaryKey: "record_id",
        tableId: "healthRecordsTable",
        columns: ["record_id", "child_id", "checkup_date", "health_status"],
        fields: [
            { name: "child_id", label: "Child", type: "children" },
            { name: "checkup_date", label: "Checkup Date", type: "date", required: true },
            { name: "health_status", label: "Health Status", type: "text" }
        ]
    },
    staff: {
        primaryKey: "staff_id",
        tableId: "staffTable",
        columns: ["staff_id", "name", "role", "office_phone"],
        privateColumns: ["office_phone"],
        fields: [
            { name: "name", label: "Name", type: "text", required: true },
            { name: "role", label: "Role", type: "text", required: true },
            { name: "office_phone", label: "Office Phone", type: "tel" }
        ]
    },
    donations: {
        primaryKey: "donation_id",
        tableId: "donationsTable",
        columns: ["donation_id", "donor_id", "donation_type", "donation_amount", "donation_date"],
        fields: [
            { name: "donor_id", label: "Donor", type: "donors", required: true },
            { name: "donation_type", label: "Donation Type", type: "select", required: true, options: ["cash", "goods", "services"] },
            { name: "donation_amount", label: "Amount (INR)", type: "number", min: "0", step: "0.01" },
            { name: "donation_date", label: "Donation Date", type: "date", required: true }
        ]
    },
    donors: {
        primaryKey: "donor_id",
        tableId: "donorsTable",
        columns: ["donor_id", "name", "email"],
        privateColumns: ["email"],
        fields: [
            { name: "name", label: "Name", type: "text", required: true },
            { name: "email", label: "Email", type: "email" }
        ]
    },
    adoption: {
        primaryKey: "adoption_id",
        tableId: "adoptionsTable",
        columns: ["adoption_id", "child_id", "adopter_name", "adopter_contact", "status", "submitted_at", "adoption_date"],
        fields: [
            { name: "child_id", label: "Child", type: "children" },
            { name: "adopter_name", label: "Adopter Name", type: "text", required: true },
            { name: "adopter_contact", label: "Adopter Contact", type: "tel" },
            { name: "status", label: "Request Status", type: "select", options: ["pending", "approved", "rejected"], defaultValue: "pending" },
            { name: "adoption_date", label: "Adoption Date (required when approved)", type: "date" }
        ]
    }
};

const modalElement = document.getElementById("createEntityModal");
const modal = new bootstrap.Modal(modalElement);
const form = document.getElementById("createEntityForm");
const statusElement = document.getElementById("apiStatus");
let activeTable = null;
let activeRecordId = null;
let activeRecordVersion = null;
let isAuthenticated = false;
let isAdmin = false;

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function displayValue(value) {
    return value === null || value === undefined || value === "" ? "—" : escapeHtml(value);
}

function formatInr(value) {
    const amount = Number(value);
    if (!Number.isFinite(amount)) return displayValue(value);
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        minimumFractionDigits: 2
    }).format(amount);
}

function renderReportRows(elementId, rows, columns, emptyText) {
    const tbody = document.getElementById(elementId);
    if (!rows.length) {
        tbody.innerHTML = `<tr><td colspan="${columns.length}" class="text-center text-muted py-3">${escapeHtml(emptyText)}</td></tr>`;
        return;
    }
    tbody.innerHTML = rows.map((row) => `<tr>${columns.map((column) => {
        const value = column.format ? column.format(row[column.key]) : displayValue(row[column.key]);
        return `<td>${value}</td>`;
    }).join("")}</tr>`).join("");
}

async function loadReports() {
    const errorElement = document.getElementById("reportError");
    try {
        const report = await apiRequest(`${API_ROOT}/api/reports`);
        const summary = report.summary;
        document.getElementById("reportActiveChildren").textContent = summary.active_children;
        document.getElementById("reportPendingAdoptions").textContent = summary.pending_adoptions;
        document.getElementById("reportCashTotal").textContent = formatInr(summary.cash_donation_total);
        document.getElementById("reportCashCount").textContent = `${summary.cash_donation_count} recorded cash donations`;
        document.getElementById("reportAverageDonation").textContent = formatInr(summary.average_cash_donation);
        document.getElementById("reportChildrenWithoutAdoption").textContent =
            summary.active_children_without_approved_adoption;

        renderReportRows("reportDonationTypes", report.donations_by_type, [
            { key: "donation_type" },
            { key: "donation_count" },
            { key: "total_amount", format: formatInr }
        ], "No donations have been recorded.");
        renderReportRows("reportAdoptions", report.adoptions, [
            { key: "adoption_id" },
            { key: "child_name" },
            { key: "adopter_name" },
            { key: "adopter_contact" },
            { key: "status" },
            { key: "submitted_at" },
            { key: "adoption_date" }
        ], "No adoption records found.");
        renderReportRows("reportDonations", report.donations, [
            { key: "donation_id" },
            { key: "donor_name" },
            { key: "donation_type" },
            { key: "donation_amount", format: formatInr },
            { key: "donation_date" }
        ], "No donation records found.");
        errorElement.classList.add("d-none");
    } catch (error) {
        errorElement.textContent = error.message;
        errorElement.classList.remove("d-none");
    }
}

function showStatus(message, isError = false) {
    statusElement.textContent = message;
    statusElement.classList.remove("d-none", "alert-info", "alert-success", "alert-danger");
    statusElement.classList.add(isError ? "alert-danger" : "alert-success");
}

async function apiRequest(url, options = {}) {
    let response;
    try {
        response = await fetch(url, { credentials: "include", ...options });
    } catch (error) {
        throw new Error("Cannot reach the backend. Start Backend/server.py and try again.");
    }

    let data;
    try {
        data = await response.json();
    } catch (error) {
        throw new Error(`Backend returned an invalid response (HTTP ${response.status}).`);
    }

    if (!response.ok) {
        const error = new Error(data.message || `Request failed (HTTP ${response.status}).`);
        error.status = response.status;
        throw error;
    }
    return data;
}

function renderTable(tableName) {
    const config = tableConfig[tableName];
    const tbody = document.querySelector(`#${config.tableId} tbody`);
    if (!tbody) return;

    if (!isAuthenticated) {
        const colspan = config.columns.length + (config.readOnly || !isAdmin ? 0 : 1);
        tbody.innerHTML = `<tr><td colspan="${colspan}" class="text-center text-muted py-3">Sign in to view records.</td></tr>`;
        return;
    }

    const rows = records[tableName] || [];
    if (rows.length === 0) {
        const colspan = config.columns.length + (config.readOnly || !isAdmin ? 0 : 1);
        tbody.innerHTML = `<tr><td colspan="${colspan}" class="text-center text-muted py-3">No records found.</td></tr>`;
        return;
    }

    tbody.innerHTML = rows.map((record) => {
        const cells = config.columns.map((column) => {
            const value = tableName === "donations" && column === "donation_amount"
                ? formatInr(record[column])
                : displayValue(record[column]);
            const privateClass = config.privateColumns?.includes(column) ? " private-column" : "";
            return `<td class="${privateClass.trim()}">${value}</td>`;
        }).join("");
        if (config.readOnly || !isAdmin) {
            return `<tr>${cells}</tr>`;
        }

        const id = escapeHtml(record[config.primaryKey]);
        return `<tr>${cells}<td class="text-nowrap">
            <button class="btn btn-outline-primary btn-sm me-1" data-action="edit" data-table="${tableName}" data-record-id="${id}" title="Edit record">
                <i class="bi bi-pencil"></i>
            </button>
            <button class="btn btn-outline-danger btn-sm" data-action="delete" data-table="${tableName}" data-record-id="${id}" title="Delete record">
                <i class="bi bi-trash"></i>
            </button>
        </td></tr>`;
    }).join("");
}

async function loadAllRecords(showConnectedMessage = true) {
    const sessionData = await apiRequest(`${API_ROOT}/api/session`);
    isAuthenticated = sessionData.authenticated;
    isAdmin = sessionData.is_admin;
    document.getElementById("loginNotice").classList.toggle("d-none", isAuthenticated);
    document.getElementById("signedInNotice").classList.toggle("d-none", !isAuthenticated);
    document.getElementById("integrityNotice").classList.toggle("d-none", !isAdmin);
    if (isAuthenticated) {
        document.getElementById("signedInName").textContent = isAdmin
            ? `Admin: ${sessionData.full_name}. You can manage database records.`
            : `Signed in as ${sessionData.full_name}. Read-only access.`;
    }
    document.querySelectorAll('#admin-portal button[onclick^="openCreateModal"]').forEach((button) => {
        button.classList.toggle("d-none", !isAdmin);
    });
    document.getElementById("reportsNav").classList.toggle("d-none", !isAdmin);
    document.getElementById("adoptionRecordsNav").classList.toggle("d-none", !isAdmin);
    document.getElementById("engagementSessionsNav").classList.toggle("d-none", !isAdmin);
    document.querySelectorAll("#admin-portal .private-column").forEach((cell) => {
        cell.classList.toggle("d-none", !isAdmin);
    });
    document.querySelectorAll("#adoptionsTable .adoption-private-column").forEach((cell) => {
        cell.classList.toggle("d-none", !isAdmin);
    });
    Object.entries(tableConfig).forEach(([tableName, config]) => {
        if (!config.readOnly) {
            document.querySelector(`#${config.tableId} thead th:last-child`)
                ?.classList.toggle("d-none", !isAdmin);
        }
    });
    if (!isAuthenticated) {
        document.querySelector("#reportError").classList.add("d-none");
        renderEngagementSessions([]);
        Object.keys(tableConfig).forEach((tableName) => {
            records[tableName] = [];
            renderTable(tableName);
        });
        return;
    }

    const results = await Promise.all(
        Object.keys(tableConfig).map(async (tableName) => {
            const data = await apiRequest(`${API_URL}/${tableName}`);
            return [tableName, data];
        })
    );

    results.forEach(([tableName, data]) => {
        records[tableName] = data;
    });
    Object.keys(tableConfig).forEach(renderTable);
    document.querySelectorAll('#admin-portal button[data-action]').forEach((button) => {
        button.classList.toggle("d-none", !isAdmin);
    });
    if (isAdmin) {
        const sessions = await apiRequest(`${API_ROOT}/api/engagement-sessions`);
        renderEngagementSessions(sessions);
        await loadReports();
    } else {
        renderEngagementSessions([]);
    }

    if (showConnectedMessage) {
        showStatus("Connected: showing the latest records from MySQL.");
        window.setTimeout(() => statusElement.classList.add("d-none"), 3500);
    }
}

function renderEngagementSessions(sessions) {
    const tbody = document.querySelector("#engagementSessionsTable tbody");
    if (!sessions.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted py-3">No session requests found.</td></tr>';
        return;
    }

    tbody.innerHTML = sessions.map((session) => `<tr>
        <td>${displayValue(session.session_id)}</td>
        <td>${displayValue(session.full_name)}</td>
        <td>${displayValue(session.email)}</td>
        <td>${displayValue(session.phone_number)}</td>
        <td>${displayValue(session.engagement_type)}</td>
        <td>${displayValue(session.preferred_date)}</td>
        <td class="text-break">${displayValue(session.plan_overview)}</td>
        <td>${displayValue(session.submitted_at)}</td>
    </tr>`).join("");
}

function formFieldHtml(field, value, editing) {
    if (editing && field.name === tableConfig[activeTable].primaryKey) return "";

    const required = field.required ? "required" : "";
    const min = field.min ? `min="${escapeHtml(field.min)}"` : "";
    const step = field.step ? `step="${escapeHtml(field.step)}"` : "";
    const currentValue = value ?? field.defaultValue ?? (field.type === "date" && !editing
        ? new Date().toISOString().slice(0, 10)
        : "");

    if (field.type === "select" || field.type === "children" || field.type === "donors") {
        let options = field.options || [];
        if (field.type === "children") {
            options = (records.children || []).map((child) => ({
                value: child.child_id,
                label: `${child.child_id} — ${child.name || "Child"}`
            }));
        } else if (field.type === "donors") {
            options = (records.donors || []).map((donor) => ({
                value: donor.donor_id,
                label: `${donor.donor_id} — ${donor.name}`
            }));
        } else {
            options = options.map((option) => ({ value: option, label: option }));
        }

        const emptyOption = field.required ? "" : '<option value="">None / not linked</option>';
        const optionHtml = options.map((option) => {
            const selected = String(option.value) === String(currentValue) ? "selected" : "";
            return `<option value="${escapeHtml(option.value)}" ${selected}>${escapeHtml(option.label)}</option>`;
        }).join("");
        return `<div class="mb-3">
            <label class="form-label fw-bold small text-dark" for="field-${field.name}">${escapeHtml(field.label)}</label>
            <select class="form-select" id="field-${field.name}" name="${field.name}" ${required}>
                ${emptyOption}${optionHtml}
            </select>
        </div>`;
    }

    return `<div class="mb-3">
        <label class="form-label fw-bold small text-dark" for="field-${field.name}">${escapeHtml(field.label)}</label>
        <input class="form-control" id="field-${field.name}" name="${field.name}" type="${field.type}"
            value="${escapeHtml(currentValue)}" ${required} ${min} ${step}>
    </div>`;
}

function openCreateModal(tableName, record = null) {
    const config = tableConfig[tableName];
    if (!isAdmin || !config || config.readOnly) return;

    activeTable = tableName;
    activeRecordId = record ? record[config.primaryKey] : null;
    activeRecordVersion = record ? record.version : null;
    const title = tableName.replaceAll("_", " ");
    document.getElementById("createModalTitle").textContent =
        `${record ? "Edit" : "Add"} ${title.charAt(0).toUpperCase()}${title.slice(1)}`;
    document.getElementById("createEntityError").classList.add("d-none");
    document.getElementById("createEntityFields").innerHTML = config.fields
        .map((field) => formFieldHtml(field, record ? record[field.name] : "", Boolean(record)))
        .join("");
    form.querySelector('button[type="submit"]').textContent = record ? "Save Changes" : "Save to Database";
    form.reset();

    if (record) {
        config.fields.forEach((field) => {
            const input = form.elements.namedItem(field.name);
            if (input) input.value = record[field.name] ?? "";
        });
    } else {
        config.fields.forEach((field) => {
            if (field.defaultValue) {
                const input = form.elements.namedItem(field.name);
                if (input) input.value = field.defaultValue;
            }
            if (field.type === "date") {
                const input = form.elements.namedItem(field.name);
                if (input) input.value = new Date().toISOString().slice(0, 10);
            }
        });
    }
    if (tableName === "adoption") {
        const statusInput = form.elements.namedItem("status");
        const adoptionDate = form.elements.namedItem("adoption_date");
        adoptionDate.required = statusInput.value === "approved";
    }
    modal.show();
}

function showFormError(message) {
    const errorElement = document.getElementById("createEntityError");
    errorElement.textContent = message;
    errorElement.classList.remove("d-none");
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!activeTable || !form.reportValidity()) return;

    const config = tableConfig[activeTable];
    const payload = {};
    config.fields.forEach((field) => {
        const input = form.elements.namedItem(field.name);
        if (!input || input.value === "") return;
        payload[field.name] = field.type === "number" ? Number(input.value) : input.value;
    });
    if (activeRecordId !== null) payload._version = activeRecordVersion;

    const submitButton = form.querySelector('button[type="submit"]');
    submitButton.disabled = true;
    try {
        const url = activeRecordId === null
            ? `${API_URL}/${activeTable}`
            : `${API_URL}/${activeTable}/${encodeURIComponent(activeRecordId)}`;
        await apiRequest(url, {
            method: activeRecordId === null ? "POST" : "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        modal.hide();
        try {
            await loadAllRecords(false);
        } catch (refreshError) {
            showStatus(`Saved successfully, but records could not be refreshed: ${refreshError.message}`, true);
            return;
        }
        showStatus("Saved. The database and page are up to date.");
    } catch (error) {
        if (activeRecordId !== null && (error.status === 409 || error.status === 428)) {
            let refreshed = true;
            try {
                await loadAllRecords(false);
            } catch (refreshError) {
                refreshed = false;
                showStatus(`Could not refresh records: ${refreshError.message}`, true);
            }
            modal.hide();
            if (refreshed) {
                showStatus("This record changed elsewhere. Latest data was loaded; reopen it and reapply your changes.", true);
            }
            return;
        }
        showFormError(error.message);
    } finally {
        submitButton.disabled = false;
    }
});

const adoptionInquiryForm = document.getElementById("adoptionInquiryForm");
const engagementForm = document.getElementById("engagementForm");
engagementForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const messageElement = document.getElementById("engagementMessage");
    const submitButton = document.getElementById("engagementSubmit");
    messageElement.classList.add("d-none");
    submitButton.disabled = true;

    const payload = {
        full_name: document.getElementById("engName").value,
        email: document.getElementById("engEmail").value,
        phone_number: document.getElementById("engPhone").value,
        engagement_type: document.getElementById("engType").value,
        preferred_date: document.getElementById("engDate").value,
        plan_overview: document.getElementById("engMessage").value
    };

    try {
        const result = await apiRequest(`${API_ROOT}/api/engagement-sessions`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        messageElement.textContent = result.message;
        messageElement.classList.remove("d-none", "alert-danger");
        messageElement.classList.add("alert-success");
        engagementForm.reset();
    } catch (error) {
        messageElement.textContent = error.message;
        messageElement.classList.remove("d-none", "alert-success");
        messageElement.classList.add("alert-danger");
    } finally {
        submitButton.disabled = false;
    }
});

adoptionInquiryForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const messageElement = document.getElementById("adoptionInquiryMessage");
    const submitButton = document.getElementById("adoptionInquirySubmit");
    messageElement.classList.add("d-none");
    submitButton.disabled = true;

    const childId = adoptionInquiryForm.elements.namedItem("child_id").value;
    const payload = {
        adopter_name: adoptionInquiryForm.elements.namedItem("adopter_name").value,
        adopter_contact: adoptionInquiryForm.elements.namedItem("adopter_contact").value
    };
    if (childId) payload.child_id = Number(childId);

    try {
        const result = await apiRequest(`${API_ROOT}/api/adoption-inquiries`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        messageElement.textContent = result.message;
        messageElement.classList.remove("d-none", "alert-danger");
        messageElement.classList.add("alert-success");
        adoptionInquiryForm.reset();
    } catch (error) {
        messageElement.textContent = error.message;
        messageElement.classList.remove("d-none", "alert-success");
        messageElement.classList.add("alert-danger");
    } finally {
        submitButton.disabled = false;
    }
});

form.addEventListener("change", (event) => {
    if (event.target.name !== "status" || activeTable !== "adoption") return;
    const adoptionDate = form.elements.namedItem("adoption_date");
    if (adoptionDate) {
        adoptionDate.required = event.target.value === "approved";
        if (event.target.value !== "approved") adoptionDate.value = "";
    }
});

document.getElementById("admin-portal").addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button || !isAdmin) return;

    const tableName = button.dataset.table;
    const recordId = button.dataset.recordId;
    const config = tableConfig[tableName];
    if (!config) return;

    const record = (records[tableName] || []).find(
        (item) => String(item[config.primaryKey]) === String(recordId)
    );
    if (button.dataset.action === "edit" && record) {
        openCreateModal(tableName, record);
        return;
    }

    if (button.dataset.action === "delete" &&
        window.confirm(`Delete record ${recordId} from ${tableName.replaceAll("_", " ")}?`)) {
        if (!Number.isInteger(record?.version)) {
            showStatus("This record is missing its version. Refresh the data before deleting.", true);
            return;
        }
        try {
            await apiRequest(
                `${API_URL}/${tableName}/${encodeURIComponent(recordId)}?version=${encodeURIComponent(record.version)}`,
                {
                    method: "DELETE"
                }
            );
            try {
                await loadAllRecords(false);
            } catch (refreshError) {
                showStatus(`Deleted successfully, but records could not be refreshed: ${refreshError.message}`, true);
                return;
            }
            showStatus("Deleted. The database and page are up to date.");
        } catch (error) {
            if (error.status === 409 || error.status === 428) {
                try {
                    await loadAllRecords(false);
                } catch (refreshError) {
                    showStatus(`Could not refresh records: ${refreshError.message}`, true);
                }
            }
            showStatus(error.message, true);
        }
    }
});

document.getElementById("logoutButton").addEventListener("click", async () => {
    try {
        await apiRequest(`${API_ROOT}/api/logout`, { method: "POST" });
        await loadAllRecords(false);
        showStatus("You have signed out.");
    } catch (error) {
        showStatus(error.message, true);
    }
});

window.addEventListener("DOMContentLoaded", () => {
    loadAllRecords().catch((error) => showStatus(error.message, true));
    window.setInterval(() => {
        loadAllRecords(false).catch((error) => showStatus(error.message, true));
    }, 10000);
});
