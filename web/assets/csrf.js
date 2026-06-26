(() => {
  const originalFetch = window.fetch.bind(window);
  const unsafeMethods = new Set(["POST", "PUT", "PATCH", "DELETE"]);

  function cookie(name) {
    const prefix = `${encodeURIComponent(name)}=`;
    const match = document.cookie
      .split(";")
      .map((part) => part.trim())
      .find((part) => part.startsWith(prefix));
    return match ? decodeURIComponent(match.slice(prefix.length)) : "";
  }

  window.fetch = (input, init = {}) => {
    const request = input instanceof Request ? input : null;
    const method = String(init.method || request?.method || "GET").toUpperCase();
    const target = new URL(request?.url || input, window.location.href);
    if (target.origin !== window.location.origin || !unsafeMethods.has(method)) {
      return originalFetch(input, init);
    }
    const headers = new Headers(request?.headers || {});
    new Headers(init.headers || {}).forEach((value, key) => headers.set(key, value));
    const token = cookie("csrf_token");
    if (token && !headers.has("Authorization")) {
      headers.set("X-CSRF-Token", token);
    }
    return originalFetch(input, { ...init, headers });
  };
})();
