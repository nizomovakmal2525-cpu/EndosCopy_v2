const state = {
  user: null,
  route: "dashboard",
  selectedPatient: null,
};

const roleNames = {
  CEO: "CEO",
  CLINIC_ADMIN: "Clinic Admin",
  DOCTOR: "Doctor",
  PATIENT: "Patient",
  SUPPORT: "Support",
};

const navigation = {
  CEO: [
    ["dashboard", "Dashboard"],
    ["clinics", "Clinics"],
    ["news", "News"],
    ["security", "Security events"],
  ],
  CLINIC_ADMIN: [
    ["dashboard", "Dashboard"],
    ["doctors", "Doctors"],
    ["activity", "Activity logs"],
    ["support", "Support tickets"],
  ],
  DOCTOR: [
    ["dashboard", "Dashboard"],
    ["patients", "Patients"],
    ["analyses", "AI analyses"],
    ["chat", "Patient chat"],
    ["statistics", "Statistics"],
  ],
  PATIENT: [
    ["dashboard", "Dashboard"],
    ["chat", "Doctor chat"],
    ["advice", "AI advice"],
    ["timeline", "Treatment timeline"],
    ["news", "News"],
    ["support", "Support"],
  ],
  SUPPORT: [
    ["tickets", "Tickets"],
  ],
};

const el = (selector) => document.querySelector(selector);
const content = () => el("#content");

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function api(path, options = {}) {
  const config = {
    credentials: "include",
    headers: { ...(options.headers || {}) },
    ...options,
  };
  if (config.body && !(config.body instanceof FormData)) {
    config.headers["Content-Type"] = "application/json";
    config.body = JSON.stringify(config.body);
  }
  const response = await fetch(`/api/v1${path}`, config);
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof data.detail === "string" ? data.detail : "Request failed";
    throw new Error(message);
  }
  return data;
}

function notify(message, type = "success") {
  const region = el("#alert-region");
  region.innerHTML = `<div class="alert ${type}">${escapeHtml(message)}</div>`;
  window.setTimeout(() => {
    region.innerHTML = "";
  }, 4500);
}

function metric(label, value) {
  return `<div class="metric"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`;
}

function badge(value) {
  const normalized = String(value || "").toLowerCase();
  return `<span class="badge ${escapeHtml(normalized)}">${escapeHtml(value)}</span>`;
}

function table(headers, rows) {
  if (!rows.length) return `<div class="empty">Ma'lumot topilmadi</div>`;
  return `<div class="table-wrap"><table><thead><tr>${headers
    .map((item) => `<th>${escapeHtml(item)}</th>`)
    .join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

function openModal(title, body) {
  el("#modal-title").textContent = title;
  el("#modal-body").innerHTML = body;
  el("#modal").showModal();
}

function closeModal() {
  el("#modal").close();
}

function renderNavigation() {
  const items = navigation[state.user.role] || [];
  el("#navigation").innerHTML = items
    .map(
      ([route, label]) =>
        `<button type="button" data-route="${route}" class="${state.route === route ? "active" : ""}">${label}</button>`,
    )
    .join("");
  el("#navigation").querySelectorAll("[data-route]").forEach((button) => {
    button.addEventListener("click", () => navigate(button.dataset.route));
  });
}

async function navigate(route) {
  state.route = route;
  el(".app-shell").classList.remove("menu-open");
  renderNavigation();
  content().innerHTML = `<div class="empty">Loading...</div>`;
  try {
    await renderRoute();
  } catch (error) {
    content().innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`;
  }
}

async function renderRoute() {
  const role = state.user.role;
  const handler = routeHandlers[`${role}:${state.route}`];
  if (!handler) {
    content().innerHTML = `<div class="empty">Bu bo'lim mavjud emas</div>`;
    return;
  }
  await handler();
}

function setPage(title, context = "") {
  el("#page-title").textContent = title;
  el("#page-context").textContent = context;
}

async function ceoDashboard() {
  setPage("Dashboard", "All clinics and platform operations");
  const data = await api("/private-ceo/dashboard");
  const users = data.users || {};
  content().innerHTML = `<div class="metrics">
    ${metric("Clinics", data.clinics)}
    ${metric("Doctors", users.DOCTOR || 0)}
    ${metric("Patients", users.PATIENT || 0)}
    ${metric("AI requests", data.ai_requests)}
  </div>
  <div class="metrics">
    ${metric("Clinic admins", users.CLINIC_ADMIN || 0)}
    ${metric("Failed AI", data.failed_ai_requests)}
    ${metric("Security events", data.security_events)}
    ${metric("Support users", users.SUPPORT || 0)}
  </div>`;
}

async function ceoClinics() {
  setPage("Clinics", "Tenant lifecycle and clinic administration");
  const clinics = await api("/private-ceo/clinics");
  content().innerHTML = `<div class="toolbar"><h2>${clinics.length} clinics</h2>
    <button class="primary" id="new-clinic">Klinika qo'shish</button></div>
    ${table(
      ["Name", "Email", "Phone", "Status", "Actions"],
      clinics.map(
        (item) => `<tr><td><strong>${escapeHtml(item.name)}</strong></td>
          <td>${escapeHtml(item.email || "-")}</td><td>${escapeHtml(item.phone || "-")}</td>
          <td>${badge(item.status)}</td>
          <td><button data-admin="${item.id}">Admin qo'shish</button>
          <button data-integration="${item.id}">Integration</button></td></tr>`,
      ),
    )}`;
  el("#new-clinic").addEventListener("click", clinicForm);
  content().querySelectorAll("[data-admin]").forEach((button) => {
    button.addEventListener("click", () => adminForm(button.dataset.admin));
  });
  content().querySelectorAll("[data-integration]").forEach((button) => {
    button.addEventListener("click", () => integrationForm(button.dataset.integration));
  });
}

function clinicForm() {
  openModal(
    "Klinika qo'shish",
    `<form id="clinic-form" class="form-grid">
      <label class="wide">Nomi<input name="name" required></label>
      <label>Email<input name="email" type="email"></label>
      <label>Telefon<input name="phone"></label>
      <label class="wide">Manzil<textarea name="address"></textarea></label>
      <button class="primary wide">Yaratish</button>
    </form>`,
  );
  el("#clinic-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    await api("/private-ceo/clinics", { method: "POST", body: values });
    closeModal();
    notify("Klinika yaratildi");
    await ceoClinics();
  });
}

function accountFields(extra = "") {
  return `<label>Username<input name="username" required></label>
    <label>To'liq ism<input name="full_name" required></label>
    <label>Email<input name="email" type="email"></label>
    <label>Telefon<input name="phone"></label>
    ${extra}
    <label class="wide">Temporary password<input name="temporary_password" type="password" minlength="12"></label>`;
}

function adminForm(clinicId) {
  openModal(
    "Clinic Admin qo'shish",
    `<form id="admin-form" class="form-grid">${accountFields()}<button class="primary wide">Yaratish</button></form>`,
  );
  el("#admin-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    if (!values.email) values.email = null;
    if (!values.temporary_password) values.temporary_password = null;
    const created = await api(`/private-ceo/clinics/${clinicId}/admins`, {
      method: "POST",
      body: values,
    });
    el("#modal-body").innerHTML = temporaryPassword(created);
  });
}

function integrationForm(clinicId) {
  openModal(
    "Integration settings",
    `<form id="integration-form" class="form-grid">
      <label>Mode<select name="mode"><option>STANDALONE</option><option>API</option><option>IFRAME</option><option>SSO</option><option>ON_PREMISE</option></select></label>
      <label>API access<select name="api_enabled"><option value="false">Disabled</option><option value="true">Enabled</option></select></label>
      <label class="wide">Webhook URL<input name="webhook_url" type="url"></label>
      <label class="wide">Allowed IPs<input name="allowed_ips"></label>
      <button class="primary wide">Saqlash</button>
    </form>`,
  );
  el("#integration-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    values.api_enabled = values.api_enabled === "true";
    values.allowed_ips = values.allowed_ips.split(",").map((item) => item.trim()).filter(Boolean);
    values.webhook_url ||= null;
    await api(`/private-ceo/clinics/${clinicId}/integration`, { method: "PUT", body: values });
    closeModal();
    notify("Integration sozlamalari saqlandi");
  });
}

async function ceoNews() {
  setPage("News", "Global and clinic-targeted publications");
  const news = await api("/private-ceo/news");
  content().innerHTML = `<div class="toolbar"><h2>${news.length} publications</h2>
    <button class="primary" id="new-news">Yangilik qo'shish</button></div>
    ${table(
      ["Title", "Scope", "Audience", "Status"],
      news.map(
        (item) => `<tr><td>${escapeHtml(item.title)}</td><td>${escapeHtml(item.scope)}</td>
          <td>${escapeHtml(item.target_role)}</td><td>${badge(item.status)}</td></tr>`,
      ),
    )}`;
  el("#new-news").addEventListener("click", () => {
    openModal(
      "Yangilik qo'shish",
      `<form id="news-form" class="form-grid">
        <label class="wide">Title<input name="title" required></label>
        <label class="wide">Slug<input name="slug" pattern="[a-z0-9-]+" required></label>
        <label>Scope<select name="scope"><option>GLOBAL</option><option>CLINIC</option></select></label>
        <label>Audience<select name="target_role"><option>ALL</option><option>DOCTOR</option><option>PATIENT</option><option>CLINIC_ADMIN</option></select></label>
        <label>Status<select name="status"><option>DRAFT</option><option>PUBLISHED</option></select></label>
        <label class="wide">Summary<textarea name="summary"></textarea></label>
        <label class="wide">Body<textarea name="body" required></textarea></label>
        <button class="primary wide">Saqlash</button>
      </form>`,
    );
    el("#news-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(event.target));
      values.clinic_id = null;
      await api("/private-ceo/news", { method: "POST", body: values });
      closeModal();
      await ceoNews();
    });
  });
}

async function ceoSecurity() {
  setPage("Security events", "Failed authentication and authorization activity");
  const rows = await api("/private-ceo/security-events");
  content().innerHTML = table(
    ["Time", "Action", "Actor", "Target", "Status"],
    rows.map(
      (item) => `<tr><td>${escapeHtml(new Date(item.created_at).toLocaleString())}</td>
        <td>${escapeHtml(item.action)}</td><td>${escapeHtml(item.actor_role || "SYSTEM")}</td>
        <td>${escapeHtml(item.target_type || "-")}</td><td>${badge(item.status)}</td></tr>`,
    ),
  );
}

async function adminDashboard() {
  setPage("Dashboard", "Clinic operations");
  const data = await api("/admin/dashboard");
  content().innerHTML = `<div class="metrics">
    ${metric("Doctors", data.users.DOCTOR || 0)}
    ${metric("Patients", data.users.PATIENT || 0)}
    ${metric("Active patients", data.active_patients)}
    ${metric("Open tickets", data.open_tickets)}
  </div>`;
}

async function adminDoctors() {
  setPage("Doctors", "Accounts and access state");
  const doctors = await api("/admin/doctors");
  content().innerHTML = `<div class="toolbar"><h2>${doctors.length} doctors</h2>
    <button class="primary" id="new-doctor">Doctor qo'shish</button></div>
    ${table(
      ["Doctor", "Email", "Phone", "Status", "Actions"],
      doctors.map(
        (item) => `<tr><td><strong>${escapeHtml(item.full_name)}</strong><br>${escapeHtml(item.username)}</td>
          <td>${escapeHtml(item.email || "-")}</td><td>${escapeHtml(item.phone || "-")}</td>
          <td>${badge(item.status)}</td><td><button data-reset="${item.id}">Password reset</button></td></tr>`,
      ),
    )}`;
  el("#new-doctor").addEventListener("click", doctorForm);
  content().querySelectorAll("[data-reset]").forEach((button) => {
    button.addEventListener("click", async () => {
      const result = await api(`/admin/doctors/${button.dataset.reset}/reset-password`, {
        method: "POST",
        body: {},
      });
      openModal("Temporary password", temporaryPassword(result));
    });
  });
}

function doctorForm() {
  openModal(
    "Doctor qo'shish",
    `<form id="doctor-form" class="form-grid">${accountFields(`
      <label>Speciality<input name="speciality"></label>
      <label>License number<input name="license_number"></label>
      <label>Experience years<input name="experience_years" type="number" min="0" max="80"></label>
    `)}<button class="primary wide">Yaratish</button></form>`,
  );
  el("#doctor-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    values.experience_years = values.experience_years ? Number(values.experience_years) : null;
    ["email", "temporary_password", "speciality", "license_number"].forEach((key) => {
      if (!values[key]) values[key] = null;
    });
    const result = await api("/admin/doctors", { method: "POST", body: values });
    el("#modal-body").innerHTML = temporaryPassword(result);
  });
}

async function adminActivity() {
  setPage("Activity logs", "Clinic-scoped audit trail");
  const rows = await api("/admin/activity-logs");
  content().innerHTML = table(
    ["Time", "Action", "Role", "Target", "Status"],
    rows.map(
      (item) => `<tr><td>${escapeHtml(new Date(item.created_at).toLocaleString())}</td>
      <td>${escapeHtml(item.action)}</td><td>${escapeHtml(item.actor_role || "-")}</td>
      <td>${escapeHtml(item.target_type || "-")}</td><td>${badge(item.status)}</td></tr>`,
    ),
  );
}

async function adminSupport() {
  setPage("Support tickets", "Clinic ticket overview");
  const rows = await api("/admin/support-tickets");
  content().innerHTML = table(
    ["ID", "Type", "Title", "Status", "Created"],
    rows.map(
      (item) => `<tr><td>${item.id}</td><td>${escapeHtml(item.type)}</td>
      <td>${escapeHtml(item.title)}</td><td>${badge(item.status)}</td>
      <td>${escapeHtml(new Date(item.created_at).toLocaleString())}</td></tr>`,
    ),
  );
}

async function doctorDashboard() {
  setPage("Dashboard", "Patient care and AI review queue");
  const data = await api("/doctor/dashboard");
  content().innerHTML = `<div class="metrics">
    ${metric("Patients", data.patients)}
    ${metric("Pending analyses", data.pending_analyses)}
    ${metric("High risk", data.high_risk)}
    ${metric("Status", "Active")}
  </div>`;
}

async function doctorPatients() {
  setPage("Patients", "Assigned patient accounts");
  const patients = await api("/doctor/patients");
  content().innerHTML = `<div class="toolbar"><h2>${patients.length} patients</h2>
    <button class="primary" id="new-patient">Bemor qo'shish</button></div>
    ${table(
      ["Patient", "Phone", "Status", "Actions"],
      patients.map(
        (item) => `<tr><td><strong>${escapeHtml(item.full_name)}</strong><br>${escapeHtml(item.username)}</td>
          <td>${escapeHtml(item.phone || "-")}</td><td>${badge(item.status)}</td>
          <td><button data-analysis="${item.id}">AI tahlil</button>
          <button data-chat="${item.id}">Chat</button></td></tr>`,
      ),
    )}`;
  el("#new-patient").addEventListener("click", patientForm);
  content().querySelectorAll("[data-analysis]").forEach((button) => {
    button.addEventListener("click", () => analysisForm(button.dataset.analysis));
  });
  content().querySelectorAll("[data-chat]").forEach((button) => {
    button.addEventListener("click", () => {
      state.selectedPatient = Number(button.dataset.chat);
      navigate("chat");
    });
  });
}

function patientForm() {
  openModal(
    "Bemor qo'shish",
    `<form id="patient-form" class="form-grid">${accountFields(`
      <label>Diagnosis group<input name="diagnosis_group"></label>
      <label>Treatment started<input name="treatment_started_at" type="date"></label>
    `)}<button class="primary wide">Yaratish</button></form>`,
  );
  el("#patient-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    ["email", "temporary_password", "diagnosis_group", "treatment_started_at"].forEach((key) => {
      if (!values[key]) values[key] = null;
    });
    const result = await api("/doctor/patients", { method: "POST", body: values });
    el("#modal-body").innerHTML = temporaryPassword(result);
  });
}

function temporaryPassword(result) {
  return `<div class="form-stack"><p><strong>${escapeHtml(result.username)}</strong></p>
    <label>Temporary password<input readonly value="${escapeHtml(result.temporary_password)}"></label>
    <p>Password birinchi login vaqtida almashtiriladi va 24 soatda eskiradi.</p></div>`;
}

function analysisForm(patientId) {
  openModal(
    "AI tahlil",
    `<form id="analysis-form" class="form-grid">
      <input type="hidden" name="patient_id" value="${escapeHtml(patientId)}">
      <label>Age<input name="age" type="number" min="0" max="130"></label>
      <label>Gender<select name="gender"><option value="">Not specified</option><option>Male</option><option>Female</option></select></label>
      <label class="wide">Endoscopy image<input name="file" type="file" accept="image/jpeg,image/png,image/webp" required></label>
      <button class="primary wide">Queue analysis</button>
    </form>`,
  );
  el("#analysis-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/doctor/analyses", { method: "POST", body: new FormData(event.target) });
    closeModal();
    notify("AI tahlil navbatga qo'yildi");
    navigate("analyses");
  });
}

async function doctorAnalyses() {
  setPage("AI analyses", "Doctor-only clinical decision support");
  const rows = await api("/doctor/analyses");
  content().innerHTML = table(
    ["ID", "Patient", "Label", "Confidence", "Risk", "Status", "Created"],
    rows.map(
      (item) => `<tr><td>${item.id}</td><td>${item.patient_id}</td>
        <td>${escapeHtml(item.ai_label || "-")}</td>
        <td>${item.ai_confidence == null ? "-" : `${Number(item.ai_confidence).toFixed(1)}%`}</td>
        <td>${badge(item.risk_level || "-")}</td><td>${badge(item.status)}</td>
        <td>${escapeHtml(new Date(item.created_at).toLocaleString())}</td></tr>`,
    ),
  );
}

async function doctorChat() {
  setPage("Patient chat", "Encrypted patient communication");
  const patients = await api("/doctor/patients");
  if (!state.selectedPatient && patients.length) state.selectedPatient = patients[0].id;
  const messages = state.selectedPatient ? await api(`/doctor/chats/${state.selectedPatient}`) : [];
  content().innerHTML = `<div class="split"><div>
    <div class="toolbar"><select id="patient-select">${patients
      .map((item) => `<option value="${item.id}" ${item.id === state.selectedPatient ? "selected" : ""}>${escapeHtml(item.full_name)}</option>`)
      .join("")}</select></div>
    <div class="message-list">${messages
      .map(
        (item) => `<div class="message ${item.sender_id === state.user.id ? "mine" : ""}">
          ${escapeHtml(item.message)}<small>${escapeHtml(new Date(item.created_at).toLocaleString())}</small></div>`,
      )
      .join("")}</div>
    <form id="doctor-message-form" class="form-stack"><textarea name="message" required></textarea>
      <button class="primary">Yuborish</button></form></div>
    <aside><h2>Patient workflow</h2><div class="form-stack">
      <button id="new-appointment">Uchrashuv belgilash</button>
      <button id="new-plan">Davolash rejasi</button>
    </div></aside></div>`;
  el("#patient-select")?.addEventListener("change", (event) => {
    state.selectedPatient = Number(event.target.value);
    doctorChat();
  });
  el("#doctor-message-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = new FormData(event.target).get("message");
    await api(`/doctor/chats/${state.selectedPatient}/messages`, { method: "POST", body: { message } });
    doctorChat();
  });
  el("#new-appointment")?.addEventListener("click", appointmentForm);
  el("#new-plan")?.addEventListener("click", treatmentForm);
}

function appointmentForm() {
  openModal(
    "Uchrashuv belgilash",
    `<form id="appointment-form" class="form-grid">
      <label class="wide">Title<input name="title" required></label>
      <label class="wide">Date and time<input name="scheduled_at" type="datetime-local" required></label>
      <label class="wide">Notes<textarea name="notes"></textarea></label>
      <button class="primary wide">Saqlash</button></form>`,
  );
  el("#appointment-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    values.patient_id = state.selectedPatient;
    values.scheduled_at = new Date(values.scheduled_at).toISOString();
    values.notes ||= null;
    await api("/doctor/appointments", { method: "POST", body: values });
    closeModal();
    notify("Uchrashuv yaratildi");
  });
}

function treatmentForm() {
  openModal(
    "Davolash rejasi",
    `<form id="plan-form" class="form-grid">
      <label class="wide">Title<input name="title" required></label>
      <label>Starts<input name="starts_on" type="date"></label>
      <label>Ends<input name="ends_on" type="date"></label>
      <label class="wide">Plan<textarea name="content" required></textarea></label>
      <button class="primary wide">Saqlash</button></form>`,
  );
  el("#plan-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    values.patient_id = state.selectedPatient;
    values.starts_on ||= null;
    values.ends_on ||= null;
    await api("/doctor/treatment-plans", { method: "POST", body: values });
    closeModal();
    notify("Davolash rejasi yaratildi");
  });
}

async function doctorStatistics() {
  setPage("Statistics", "Patient workload and AI activity");
  const data = await api("/doctor/statistics");
  content().innerHTML = `<div class="metrics">
    ${metric("Patients", data.patients)}
    ${metric("AI analyses", data.analyses)}
    ${metric("High risk", data.high_risk)}
    ${metric("Unread messages", data.unread_messages)}
  </div>`;
}

async function patientDashboard() {
  setPage("Dashboard", "Your doctor and next care event");
  const data = await api("/patient/dashboard");
  content().innerHTML = `<div class="metrics">
    ${metric("Doctor", data.doctor?.full_name || "-")}
    ${metric("Treatment started", data.treatment_started_at || "-")}
    ${metric("Next appointment", data.next_appointment ? new Date(data.next_appointment.scheduled_at).toLocaleString() : "-")}
    ${metric("Status", data.status)}
  </div>`;
}

async function patientChat() {
  setPage("Doctor chat", "Secure communication with your assigned doctor");
  const messages = await api("/patient/chat");
  content().innerHTML = `<div class="message-list">${messages
    .map(
      (item) => `<div class="message ${item.sender_id === state.user.id ? "mine" : ""}">
      ${escapeHtml(item.message)}<small>${escapeHtml(new Date(item.created_at).toLocaleString())}</small></div>`,
    )
    .join("")}</div>
    <form id="patient-message-form" class="form-stack"><textarea name="message" required></textarea>
      <button class="primary">Yuborish</button></form>`;
  el("#patient-message-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = new FormData(event.target).get("message");
    await api("/patient/chat/messages", { method: "POST", body: { message } });
    patientChat();
  });
}

async function patientAdvice() {
  setPage("AI advice", "General information with medical safety controls");
  content().innerHTML = `<div class="split"><form id="advice-form" class="form-stack">
    <label>Savol<textarea name="question" required></textarea></label>
    <button class="primary">AI maslahat olish</button></form>
    <aside id="advice-result" class="empty">Natija shu yerda ko'rinadi</aside></div>`;
  el("#advice-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = new FormData(event.target).get("question");
    const result = await api("/patient/ai-advice", { method: "POST", body: { question } });
    el("#advice-result").className = "panel";
    el("#advice-result").innerHTML = `<h2>${badge(result.urgency)} AI response</h2>
      <p>${escapeHtml(result.answer)}</p><ul>${result.safe_next_steps
        .map((step) => `<li>${escapeHtml(step)}</li>`)
        .join("")}</ul><p><strong>${escapeHtml(result.doctor_disclaimer)}</strong></p>`;
  });
}

async function patientTimeline() {
  setPage("Treatment timeline", "Appointments and active care plans");
  const data = await api("/patient/timeline");
  content().innerHTML = `<div class="split"><div><div class="toolbar"><h2>Appointments</h2></div>
    ${table(
      ["Title", "Scheduled", "Status"],
      data.appointments.map(
        (item) => `<tr><td>${escapeHtml(item.title)}</td>
        <td>${escapeHtml(new Date(item.scheduled_at).toLocaleString())}</td><td>${badge(item.status)}</td></tr>`,
      ),
    )}</div><div><div class="toolbar"><h2>Treatment plans</h2></div>
    ${data.treatment_plans
      .map(
        (item) => `<div class="panel"><h2>${escapeHtml(item.title)}</h2><p>${escapeHtml(item.content)}</p>${badge(item.status)}</div>`,
      )
      .join("") || `<div class="empty">Reja topilmadi</div>`}</div></div>`;
}

async function patientNews() {
  setPage("News", "Clinic and platform updates");
  const rows = await api("/patient/news");
  content().innerHTML =
    rows
      .map(
        (item) => `<article class="panel"><h2>${escapeHtml(item.title)}</h2>
        <p>${escapeHtml(item.summary || item.body)}</p></article>`,
      )
      .join("") || `<div class="empty">Yangilik topilmadi</div>`;
}

async function patientSupport() {
  setPage("Support", "Account, privacy and technical requests");
  const rows = await api("/patient/support");
  content().innerHTML = `<div class="toolbar"><h2>${rows.length} tickets</h2>
    <button class="primary" id="new-ticket">Ticket ochish</button></div>
    ${table(
      ["Type", "Title", "Status", "Reply"],
      rows.map(
        (item) => `<tr><td>${escapeHtml(item.type)}</td><td>${escapeHtml(item.title)}</td>
        <td>${badge(item.status)}</td><td>${escapeHtml(item.reply || "-")}</td></tr>`,
      ),
    )}`;
  el("#new-ticket").addEventListener("click", ticketForm);
}

function ticketForm() {
  openModal(
    "Support ticket",
    `<form id="ticket-form" class="form-grid">
      <label>Type<select name="type"><option>BUG</option><option>ACCOUNT</option><option>AI_ISSUE</option><option>PRIVACY_REQUEST</option><option>OTHER</option></select></label>
      <label class="wide">Title<input name="title" required></label>
      <label class="wide">Message<textarea name="message" required></textarea></label>
      <button class="primary wide">Yuborish</button></form>`,
  );
  el("#ticket-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api("/patient/support", {
      method: "POST",
      body: Object.fromEntries(new FormData(event.target)),
    });
    closeModal();
    notify("Ticket yaratildi");
    patientSupport();
  });
}

async function supportTickets() {
  setPage("Tickets", "Platform support queue");
  const rows = await api("/support/tickets");
  content().innerHTML = table(
    ["ID", "Type", "Title", "Message", "Status", "Action"],
    rows.map(
      (item) => `<tr><td>${item.id}</td><td>${escapeHtml(item.type)}</td>
      <td>${escapeHtml(item.title)}</td><td>${escapeHtml(item.message)}</td>
      <td>${badge(item.status)}</td><td><button data-reply="${item.id}">Javob</button></td></tr>`,
    ),
  );
  content().querySelectorAll("[data-reply]").forEach((button) => {
    button.addEventListener("click", () => replyForm(button.dataset.reply));
  });
}

function replyForm(ticketId) {
  openModal(
    "Ticketga javob",
    `<form id="reply-form" class="form-stack"><label>Reply<textarea name="reply" required></textarea></label>
      <label>Status<select name="status"><option>IN_PROGRESS</option><option>RESOLVED</option><option>CLOSED</option></select></label>
      <button class="primary">Yuborish</button></form>`,
  );
  el("#reply-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await api(`/support/tickets/${ticketId}/reply`, {
      method: "POST",
      body: Object.fromEntries(new FormData(event.target)),
    });
    closeModal();
    supportTickets();
  });
}

const routeHandlers = {
  "CEO:dashboard": ceoDashboard,
  "CEO:clinics": ceoClinics,
  "CEO:news": ceoNews,
  "CEO:security": ceoSecurity,
  "CLINIC_ADMIN:dashboard": adminDashboard,
  "CLINIC_ADMIN:doctors": adminDoctors,
  "CLINIC_ADMIN:activity": adminActivity,
  "CLINIC_ADMIN:support": adminSupport,
  "DOCTOR:dashboard": doctorDashboard,
  "DOCTOR:patients": doctorPatients,
  "DOCTOR:analyses": doctorAnalyses,
  "DOCTOR:chat": doctorChat,
  "DOCTOR:statistics": doctorStatistics,
  "PATIENT:dashboard": patientDashboard,
  "PATIENT:chat": patientChat,
  "PATIENT:advice": patientAdvice,
  "PATIENT:timeline": patientTimeline,
  "PATIENT:news": patientNews,
  "PATIENT:support": patientSupport,
  "SUPPORT:tickets": supportTickets,
};

async function showApp(user) {
  state.user = user;
  state.route = navigation[user.role]?.[0]?.[0] || "dashboard";
  el("#login-view").classList.add("hidden");
  el("#app-view").classList.remove("hidden");
  el("#role-label").textContent = roleNames[user.role];
  el("#user-name").textContent = user.full_name;
  renderNavigation();
  await renderRoute();
}

el("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  el("#login-error").textContent = "";
  const values = Object.fromEntries(new FormData(event.target));
  if (!values.mfa_code) values.mfa_code = null;
  try {
    const login = await api("/auth/login", { method: "POST", body: values });
    const user = await api("/auth/me");
    if (login.force_password_change) {
      openModal(
        "Passwordni almashtirish",
        `<form id="password-form" class="form-stack">
          <label>Current password<input name="current_password" type="password" required></label>
          <label>New password<input name="new_password" type="password" minlength="12" required></label>
          <button class="primary">Almashtirish</button></form>`,
      );
      el("#password-form").addEventListener("submit", async (passwordEvent) => {
        passwordEvent.preventDefault();
        await api("/auth/change-password", {
          method: "POST",
          body: Object.fromEntries(new FormData(passwordEvent.target)),
        });
        closeModal();
        await showApp(user);
      });
    } else {
      await showApp(user);
    }
  } catch (error) {
    el("#login-error").textContent = error.message;
  }
});

el("#logout-button").addEventListener("click", async () => {
  await api("/auth/logout", { method: "POST" }).catch(() => null);
  window.location.reload();
});

el("#menu-button").addEventListener("click", () => {
  el(".app-shell").classList.toggle("menu-open");
});

api("/auth/me")
  .then(showApp)
  .catch(() => {
    el("#login-view").classList.remove("hidden");
  });
