const sidebarFooter = el(".sidebar-footer");
const tools = document.createElement("div");
tools.className = "sidebar-tools";
tools.innerHTML = `<select id="language-select" aria-label="Language">
  <option value="uz">UZ</option><option value="ru">RU</option><option value="en">EN</option>
</select><button id="theme-toggle" type="button">Theme</button>`;
sidebarFooter.prepend(tools);

const savedTheme = localStorage.getItem("endoscan-theme");
if (savedTheme) document.documentElement.dataset.theme = savedTheme;

el("#theme-toggle").addEventListener("click", () => {
  const current = document.documentElement.dataset.theme;
  const next = current === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("endoscan-theme", next);
});

const languageLabels = {
  uz: { dashboard: "Dashboard", settings: "Sozlamalar", logout: "Chiqish" },
  ru: { dashboard: "Панель", settings: "Настройки", logout: "Выйти" },
  en: { dashboard: "Dashboard", settings: "Settings", logout: "Logout" },
};

function applyLanguage(language) {
  const labels = languageLabels[language] || languageLabels.uz;
  for (const items of Object.values(navigation)) {
    for (const item of items) {
      if (item[0] === "dashboard") item[1] = labels.dashboard;
      if (item[0] === "settings") item[1] = labels.settings;
    }
  }
  el("#logout-button").textContent = labels.logout;
  if (state.user) renderNavigation();
}

const selectedLanguage = localStorage.getItem("endoscan-language") || "uz";
el("#language-select").value = selectedLanguage;
applyLanguage(selectedLanguage);

el("#language-select").addEventListener("change", (event) => {
  localStorage.setItem("endoscan-language", event.target.value);
  applyLanguage(event.target.value);
});
