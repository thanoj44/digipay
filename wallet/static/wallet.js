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
for (const button of document.querySelectorAll("[data-reference]")) {
  button.hidden = false;
  button.onclick = () => {
    const parts = crypto.getRandomValues(new Uint32Array(2));
    button.form.elements.reference.value = Array.from(parts, n => String(n % 1000000).padStart(6, "0")).join("");
  };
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
    const {card, note, csrfmiddlewaretoken} = form.elements;
    const output = form.querySelector("output");
    const check = form.querySelector("[data-lookup]");
    const cards = document.querySelector("[data-cards]");
    check.hidden = false;
    check.onclick = async () => {
      const code = card.value.trim();
      output.textContent = "Checking card…";
      try {
        const response = await fetch("/app/lookup/", {
          method: "POST", body: new URLSearchParams({card: code, csrfmiddlewaretoken: csrfmiddlewaretoken.value})
        });
        const result = await response.json();
        if (card.value.trim() !== code) return;
        output.textContent = result.error || `${result.name} · ${result.grade} · ${result.frozen ? "Frozen" : "Active"}`;
        output.className = result.error || result.frozen ? "error" : "";
      } catch {
        output.textContent = "Could not check this card. Refresh and try again.";
      }
    };
    card.oninput = () => {
      output.textContent = "";
      if (cards) cards.value = card.value;
    };
    if (cards) cards.onchange = () => {
      card.value = cards.value;
      card.closest("label").hidden = Boolean(card.value);
      check.hidden = Boolean(card.value);
      output.textContent = "";
      if (card.value) check.click();
    };
    card.onkeydown = event => {
      if (event.key === "Enter") {
        event.preventDefault();
        check.click();
        note.focus();
      }
    };
    const items = document.createElement("div");
    items.className = "tools";
    for (const [name, price] of [["Lunch",65],["Snack",20],["Notebook",45]]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "light";
      button.textContent = `${name} ₹${price}`;
      button.onclick = () => {
        note.value = name;
        amount.value = price;
        amount.dispatchEvent(new Event("input"));
      };
      items.append(button);
    }
    note.closest("label").after(items);
  }
}
