for (const role of Object.keys(navigation)) {
  navigation[role].push(["settings", "Settings"]);
}

routeHandlers["CEO:settings"] = securitySettings;
routeHandlers["CLINIC_ADMIN:settings"] = securitySettings;
routeHandlers["DOCTOR:settings"] = securitySettings;
routeHandlers["PATIENT:settings"] = securitySettings;
routeHandlers["SUPPORT:settings"] = securitySettings;

async function securitySettings() {
  setPage("Settings", "Account security and consent");
  content().innerHTML = `<div class="split">
    <div><div class="toolbar"><h2>Multi-factor authentication</h2></div>
      <p>CEO, Clinic Admin va Doctor uchun productionda TOTP majburiy.</p>
      <button class="primary" id="setup-mfa">MFA setup</button>
      <div id="mfa-result" class="panel"></div>
    </div>
    <div><div class="toolbar"><h2>Privacy consent</h2></div>
      <form id="consent-form" class="form-stack">
        <label>Consent type<select name="consent_type"><option>PRIVACY</option><option>MEDICAL_DATA_PROCESSING</option><option>AI_PROCESSING</option></select></label>
        <label>Version<input name="version" value="1.0" required></label>
        <label><input type="checkbox" name="accepted" required> Roziman</label>
        <button class="primary">Saqlash</button>
      </form>
    </div>
  </div>`;
  el("#setup-mfa").addEventListener("click", async () => {
    const setup = await api("/auth/mfa/setup", { method: "POST" });
    el("#mfa-result").innerHTML = `<form id="mfa-confirm" class="form-stack">
      <p>Authenticator ilovasiga secret yoki provisioning URI kiriting.</p>
      <label>Secret<input name="secret" value="${escapeHtml(setup.secret)}" readonly></label>
      <label>Provisioning URI<textarea readonly>${escapeHtml(setup.provisioning_uri)}</textarea></label>
      <label>6-digit code<input name="code" inputmode="numeric" required></label>
      <button class="primary">Tasdiqlash</button></form>`;
    el("#mfa-confirm").addEventListener("submit", async (event) => {
      event.preventDefault();
      await api("/auth/mfa/confirm", {
        method: "POST",
        body: Object.fromEntries(new FormData(event.target)),
      });
      notify("MFA yoqildi");
    });
  });
  el("#consent-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target));
    values.accepted = values.accepted === "on";
    await api("/auth/consents", { method: "POST", body: values });
    notify("Consent saqlandi");
  });
}
