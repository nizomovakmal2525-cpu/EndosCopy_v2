navigation.CEO.splice(3, 0, ["quality", "AI quality"]);
navigation.DOCTOR.splice(4, 0, ["knowledge", "Knowledge review"]);

routeHandlers["CEO:quality"] = async function ceoQuality() {
  setPage("AI quality", "Clinical performance, calibration and safety review");
  const [data, knowledge] = await Promise.all([
    api("/private-ceo/ai-quality"),
    api("/private-ceo/knowledge"),
  ]);
  const metrics = data.metrics;
  content().innerHTML = `<div class="metrics">
    ${metric("Evaluated", metrics.total_evaluated)}
    ${metric("Correct", `${Math.round(metrics.correct_rate * 100)}%`)}
    ${metric("Sensitivity", `${Math.round(metrics.macro_sensitivity * 100)}%`)}
    ${metric("Specificity", `${Math.round(metrics.macro_specificity * 100)}%`)}
  </div>
  <div class="metrics">
    ${metric("False negatives", metrics.false_negatives)}
    ${metric("False positives", metrics.false_positives)}
    ${metric("Cohen's kappa", metrics.cohens_kappa)}
    ${metric("Dangerous", `${Math.round(metrics.dangerous_rate * 100)}%`)}
  </div>
  <div class="split">
    <div><div class="toolbar"><h2>Model and prompt performance</h2></div>
      ${table(
        ["Model", "Prompt", "Cases", "Correct", "Dangerous"],
        metrics.by_model_prompt.map(
          (item) => `<tr><td>${escapeHtml(item.model)}</td>
          <td>${escapeHtml(item.prompt_version)}</td><td>${item.total}</td>
          <td>${Math.round(item.correct_rate * 100)}%</td>
          <td>${Math.round(item.dangerous_rate * 100)}%</td></tr>`,
        ),
      )}
    </div>
    <div><div class="toolbar"><h2>Confidence calibration</h2></div>
      ${table(
        ["Bucket", "Cases", "Observed accuracy"],
        metrics.calibration.map(
          (item) => `<tr><td>${badge(item.bucket)}</td><td>${item.total}</td>
          <td>${Math.round(item.observed_accuracy * 100)}%</td></tr>`,
        ),
      )}
    </div>
  </div>
  <div class="panel"><div class="toolbar"><h2>Medical knowledge</h2>
    <button class="primary" id="new-knowledge">Document qo'shish</button></div>
    ${table(
      ["Title", "Source", "Version", "Approved", "Active"],
      knowledge.map(
        (item) => `<tr><td>${escapeHtml(item.title)}</td>
        <td>${escapeHtml(item.source_name)}</td><td>${escapeHtml(item.version)}</td>
        <td>${item.approved_at ? "Yes" : "No"}</td><td>${badge(item.active ? "ACTIVE" : "PENDING")}</td></tr>`,
      ),
    )}
  </div>
  <div class="panel"><div class="toolbar"><h2>Safety events</h2></div>
    ${table(
      ["Severity", "Type", "Description", "Created"],
      data.safety_events.map(
        (item) => `<tr><td>${badge(item.severity)}</td>
        <td>${escapeHtml(item.issue_type)}</td><td>${escapeHtml(item.description)}</td>
        <td>${escapeHtml(new Date(item.created_at).toLocaleString())}</td></tr>`,
      ),
    )}
  </div>`;
  el("#new-knowledge").addEventListener("click", knowledgeForm);
};

function knowledgeForm() {
  openModal(
    "Medical knowledge document",
    `<form id="knowledge-form" class="form-grid">
      <label class="wide">Title<input name="title" required></label>
      <label>Source name<input name="source_name" required></label>
      <label>Source URL<input name="source_url" type="url"></label>
      <label>Disease group<input name="disease_group"></label>
      <label>Version<input name="version" value="1.0" required></label>
      <label class="wide">Approved content<textarea name="content" required></textarea></label>
      <button class="primary wide">Reviewga yuborish</button>
    </form>`,
  );
  el("#knowledge-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    values.clinic_id = null;
    values.source_url ||= null;
    values.disease_group ||= null;
    await api("/private-ceo/knowledge", { method: "POST", body: values });
    closeModal();
    notify("Knowledge document doctor reviewiga yuborildi");
    navigate("quality");
  });
}

routeHandlers["DOCTOR:knowledge"] = async function doctorKnowledge() {
  setPage("Knowledge review", "Approve patient-facing medical guidance");
  const rows = await api("/doctor/knowledge");
  content().innerHTML = table(
    ["Title", "Source", "Version", "Status", "Action"],
    rows.map(
      (item) => `<tr><td><strong>${escapeHtml(item.title)}</strong><br>${escapeHtml(item.content)}</td>
      <td>${escapeHtml(item.source_name)}</td><td>${escapeHtml(item.version)}</td>
      <td>${badge(item.active ? "ACTIVE" : "PENDING")}</td>
      <td><button data-approve="${item.id}" ${item.active ? "disabled" : ""}>Approve</button></td></tr>`,
    ),
  );
  content().querySelectorAll("[data-approve]").forEach((button) => {
    button.addEventListener("click", async () => {
      await api(`/doctor/knowledge/${button.dataset.approve}/approve`, { method: "POST" });
      notify("Knowledge document tasdiqlandi");
      doctorKnowledge();
    });
  });
};

routeHandlers["DOCTOR:analyses"] = async function doctorAnalysesWithEvaluation() {
  setPage("AI analyses", "Doctor-only support with clinical quality feedback");
  const rows = await api("/doctor/analyses");
  content().innerHTML = table(
    ["ID", "Patient", "Label", "Confidence", "Risk", "Status", "Actions"],
    rows.map(
      (item) => `<tr><td>${item.id}</td><td>${item.patient_id}</td>
        <td>${escapeHtml(item.ai_label || "-")}</td>
        <td>${item.ai_confidence == null ? "-" : `${Number(item.ai_confidence).toFixed(1)}%`}</td>
        <td>${badge(item.risk_level || "-")}</td><td>${badge(item.status)}</td>
        <td>${item.status === "COMPLETED" ? `<button data-evaluate="${item.id}">Evaluate</button>` : ""}
        ${item.status === "REVIEWED" ? `<button data-report="${item.id}">PDF</button>` : ""}</td></tr>`,
    ),
  );
  content().querySelectorAll("[data-evaluate]").forEach((button) => {
    button.addEventListener("click", () => evaluationForm(button.dataset.evaluate));
  });
  content().querySelectorAll("[data-report]").forEach((button) => {
    button.addEventListener("click", () => {
      window.open(`/api/v1/doctor/analyses/${button.dataset.report}/report`, "_blank");
    });
  });
};

function evaluationForm(analysisId) {
  openModal(
    "AI natijasini baholash",
    `<form id="evaluation-form" class="form-grid">
      <label class="wide">Doctor final diagnosis<input name="doctor_final_diagnosis" required></label>
      <label class="wide">Pathology result<textarea name="pathology_result"></textarea></label>
      <label>Evaluation<select name="evaluation_status">
        <option>CORRECT</option><option>PARTIALLY_CORRECT</option><option>WRONG</option>
        <option>UNSURE</option><option>DANGEROUS</option>
      </select></label>
      <label>Reference standard<select name="reference_standard">
        <option>DOCTOR</option><option>EXPERT_CONSENSUS</option>
        <option>PATHOLOGY</option><option>GOLD_DATASET</option>
      </select></label>
      <label class="wide">Doctor comment<textarea name="doctor_comment"></textarea></label>
      <label class="wide"><input name="blind_review" type="checkbox"> AI javobini ko'rmasdan final diagnosis kiritildi</label>
      <button class="primary wide">Baholashni saqlash</button>
    </form>`,
  );
  el("#evaluation-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    values.pathology_result ||= null;
    values.doctor_comment ||= null;
    values.blind_review = values.blind_review === "on";
    await api(`/doctor/analyses/${analysisId}/evaluation`, {
      method: "POST",
      body: values,
    });
    closeModal();
    notify("AI evaluation saqlandi");
    navigate("analyses");
  });
}
