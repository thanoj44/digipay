const menu = document.querySelector(".menu-toggle");
const rail = document.querySelector(".rail");
const closeMenu = () => {
  menu.setAttribute("aria-expanded", "false");
  rail.classList.remove("expanded");
};
if (menu) {
  menu.onclick = () => menu.setAttribute("aria-expanded", String(rail.classList.toggle("expanded")));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && rail.classList.contains("expanded")) {
      closeMenu();
      menu.focus();
    }
  });
  document.addEventListener("click", event => {
    if (!rail.contains(event.target) || event.target.closest("a")) closeMenu();
  });
  const sections = Array.from(document.querySelectorAll(".sections a"));
  function indicate() {
    const active = sections.find(link => link.hash === location.hash) || sections[0];
    for (const link of sections) {
      if (link === active) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }
  indicate();
  window.addEventListener("hashchange", indicate);
}

// The same POST endpoints still work if JavaScript is unavailable.
const dialog = document.getElementById("confirm");
function review(title, question) {
  if (!dialog?.showModal) return Promise.resolve(window.confirm(question));
  dialog.querySelector("h2").textContent = title;
  dialog.querySelector("p").textContent = question;
  dialog.returnValue = "cancel";
  dialog.showModal();
  return new Promise(resolve => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "yes"), {once: true});
  });
}
for (const form of document.querySelectorAll("form:has([data-confirm])")) {
  let confirmed = false;
  form.addEventListener("submit", async event => {
    const button = event.submitter;
    if (confirmed || !button?.dataset.confirm) return;
    event.preventDefault();
    if (await review(button.textContent, button.dataset.confirm)) {
      confirmed = true;
      form.requestSubmit(button);
      confirmed = false;
    }
  });
}

for (const form of document.querySelectorAll("form[data-wallet]")) {
  const errors = form.querySelector(".form-errors");
  const submit = form.querySelector("button:not([type])");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const data = new FormData(form);
    const amount = Number(data.get("amount")).toLocaleString("en-IN", {style:"currency", currency:"INR"});
    const name = form.dataset.recipient;
    const selected = document.querySelector("[data-cards]")?.selectedOptions[0];
    const card = selected?.value && selected.value === data.get("card") ?
      selected.text : `card ending ${String(data.get("card")).slice(-6)}`;
    const confirmation = {
      charge: `Charge ${amount} to ${card} for ${data.get("note")}?`,
      settle: `Record a payout of ${amount} to ${name}? Reference: ${data.get("reference")}.`,
      deposit: `Submit a ${amount} top-up for ${name} for the school to verify?`,
      refund: `Return the full purchase amount to ${name}? This cannot be undone.`,
      freeze: "Freeze this card and invalidate the existing QR code? You’ll need to print or save the replacement.",
      bank: `Use ${data.get("upi")} as the school’s UPI address for all families?`,
    }[form.dataset.wallet];
    if (confirmation && !(await review(submit.textContent, confirmation))) return;
    errors.hidden = true;
    form.querySelectorAll(".field-error").forEach(el => el.remove());
    form.querySelectorAll("[aria-invalid]").forEach(el => el.removeAttribute("aria-invalid"));
    const original = submit.textContent;
    submit.disabled = true;
    submit.textContent = "Saving…";
    const pin = form.elements.namedItem("pin");
    if (pin) pin.value = "";
    const showError = text => {
      errors.textContent = text;
      errors.hidden = false;
    };
    try {
      const response = await fetch(form.action, {method:"POST", body:data, headers:{Accept:"application/json"}});
      if (response.redirected || response.status === 403) {
        showError("Your session has changed. Refresh this page and sign in again.");
      } else if (response.status === 422) {
        const result = await response.json();
        let first;
        for (const [key, problems] of Object.entries(result.errors)) {
          const field = form.elements.namedItem(key);
          if (!field || field.type === "hidden") {
            showError(problems.join(" "));
            continue;
          }
          if (key === "card") field.closest("label").hidden = false;
          const hint = document.createElement("small");
          hint.className = "field-error";
          hint.setAttribute("role","alert");
          hint.textContent = problems.join(" ");
          field.setAttribute("aria-invalid","true");
          field.after(hint);
          first ??= field;
        }
        first?.focus();
      } else if (response.ok && (await response.json()).saved) {
        location.assign("/app/");
        return;
      } else throw new Error();
    } catch {
      showError("We couldn’t confirm this action. Check your activity before trying again.");
    }
    submit.disabled = false;
    submit.textContent = original;
  });
}
