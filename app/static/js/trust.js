"use strict";
document.addEventListener("DOMContentLoaded", () => {
  for (const form of document.querySelectorAll("[data-trust-form]")) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (form.dataset.busy === "1") return;
      const feedback = form.querySelector(".trust-feedback");
      const button = form.querySelector("button[type=submit]");
      const csrf = form.elements.csrf_token.value;
      const payload = {};
      form.dataset.busy = "1";
      button.disabled = true;
      feedback.hidden = false;
      feedback.classList.remove("trust-error");
      feedback.textContent = "Saving…";
      try {
        for (const input of form.elements) {
          if (!input.name || input.name === "csrf_token" || input.type === "submit" || input.type === "button") continue;
          if (input.type === "file") {
            const file = input.files[0];
            if (!file || file.size > 4 * 1024 * 1024) throw new Error("Select a file of 4 MB or less.");
            const encoded = await new Promise((resolve, reject) => {
              const reader = new FileReader();
              reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
              reader.onerror = () => reject(new Error("Could not read the file."));
              reader.readAsDataURL(file);
            });
            payload.file_base64 = encoded;
          } else if (input.type === "checkbox") payload[input.name] = input.checked;
          else if (input.hasAttribute("data-number")) payload[input.name] = Number(input.value);
          else payload[input.name] = input.value;
        }
        const response = await fetch(form.getAttribute("action"), {
          method: "POST", credentials: "same-origin",
          headers: {"Content-Type":"application/json", "X-CYVORA-CSRF":csrf},
          body: JSON.stringify(payload)
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The request could not be completed. Refresh and try again.");
        feedback.textContent = "Saved. Refreshing…";
        window.location.reload();
      } catch (err) {
        feedback.classList.add("trust-error");
        feedback.textContent = err.message || "Could not connect to CYVORA.";
        button.disabled = false;
        form.dataset.busy = "0";
      }
    });
  }
  for (const province of document.querySelectorAll("[data-province]")) {
    const district = province.form?.querySelector("[data-district]");
    if (!district) continue;
    const sync = () => {
      for (const option of district.options) {
        const hidden = Boolean(option.dataset.provinceOption && province.value && option.dataset.provinceOption !== province.value);
        option.hidden = hidden; option.disabled = hidden;
        if (hidden && option.selected) district.value = "";
      }
    };
    province.addEventListener("change", sync); sync();
  }
  document.querySelectorAll("[data-print]").forEach(button => button.addEventListener("click", () => window.print()));
});
