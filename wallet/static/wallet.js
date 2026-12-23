for (const button of document.querySelectorAll("[data-copy]")) {
  if (!navigator.clipboard) continue;
  button.hidden = false;
  const label = button.textContent;
  button.setAttribute("aria-live", "polite");
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      button.textContent = "Copied ✓";
    } catch {
      button.textContent = "Select and copy manually";
    }
    setTimeout(() => button.textContent = label, 2500);
  };
}
for (const button of document.querySelectorAll("[data-print]")) {
  button.hidden = false;
  button.onclick = () => {
    const card = button.closest("article");
    card.classList.add("selected");
    window.print();
    card.classList.remove("selected");
  };
}
for (const link of document.querySelectorAll("[data-open]")) {
  link.onclick = () => document.querySelector(link.hash).open = true;
}
for (const form of document.querySelectorAll('form[action="/app/charge/"], form[action="/app/deposit/"]')) {
  const amount = form.elements.amount;
  const charging = !!form.elements.card;
  const presets = document.createElement("div");
  presets.className = "tools";
  for (const value of charging ? [10, 20, 50, 100] : [100, 250, 500, 1000]) {
    const choice = document.createElement("button");
    choice.type = "button";
    choice.className = "light";
    choice.textContent = `₹${value}`;
    choice.onclick = () => {
      amount.value = value;
      amount.dispatchEvent(new Event("input"));
    };
    presets.append(choice);
  }
  amount.closest("label").after(presets);
  const submit = form.querySelector("button:not([type])");
  const label = submit.textContent;
  amount.oninput = () => {
    submit.textContent = amount.validity.valid ? `${label} · ₹${Number(amount.value).toFixed(2)}` : label;
  };
  if (charging) {
    form.elements.card.onkeydown = event => {
      if (event.key === "Enter") {
        event.preventDefault();
        form.elements.note.focus();
      }
    };
  }
}
