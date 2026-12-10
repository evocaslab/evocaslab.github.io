// Search and filters over the tool cards. Progressive enhancement: the page is complete without this file, and the
// controls are hidden until it runs. State lives in the URL query (?q=&kind=&lang=&tag=), so a view can be linked.
"use strict";

(() => {
  const finder = document.getElementById("finder");
  const input = document.getElementById("q");
  const count = document.getElementById("count");
  const clear = document.getElementById("clear");
  const none = document.getElementById("none");
  if (!finder || !input || !count || !clear || !none) return;

  const cards = [...document.querySelectorAll(".tool-card")];
  const filters = document.getElementById("filters");

  // The labels on the cards become buttons that filter by them; without this file they stay plain text.
  for (const item of document.querySelectorAll(".tool-card li[data-filter]")) {
    const button = document.createElement("button");
    button.type = "button";
    Object.assign(button.dataset, item.dataset);
    button.append(...item.childNodes);
    button.title = `Show only ${item.dataset.value}`;
    item.append(button);
  }

  const buttons = [...document.querySelectorAll("button[data-filter]")];
  const chosen = { kind: "", lang: "", tag: "" };

  const known = (kind, value) => buttons.some((b) => b.dataset.filter === kind && b.dataset.value === value);

  const matches = (card, words) =>
    words.every((word) => card.dataset.search.includes(word)) &&
    (!chosen.kind || card.dataset.kind.split(" ").includes(chosen.kind)) &&
    (!chosen.lang || card.dataset.lang === chosen.lang) &&
    (!chosen.tag || card.dataset.tags.split(" ").includes(chosen.tag));

  const apply = () => {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const card of cards) {
      card.hidden = !matches(card, words);
      if (!card.hidden) shown += 1;
    }
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(chosen[button.dataset.filter] === button.dataset.value));
    }
    const active = Boolean(input.value || chosen.kind || chosen.lang || chosen.tag);
    count.textContent = active ? `${shown} of ${cards.length} tools` : `${cards.length} tools`;
    clear.hidden = !active;
    none.hidden = shown > 0;
  };

  const remember = () => {
    const url = new URL(window.location.href);
    for (const [key, value] of Object.entries({ q: input.value, ...chosen })) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    window.history.replaceState(null, "", url);
  };

  const restore = () => {
    const query = new URL(window.location.href).searchParams;
    input.value = query.get("q") ?? "";
    for (const kind of Object.keys(chosen)) {
      const value = query.get(kind) ?? "";
      chosen[kind] = known(kind, value) ? value : "";
    }
    apply();
  };

  const reset = () => {
    input.value = "";
    chosen.kind = "";
    chosen.lang = "";
    chosen.tag = "";
    apply();
    remember();
  };

  input.addEventListener("input", () => {
    apply();
    remember();
  });

  for (const button of buttons) {
    button.addEventListener("click", () => {
      const { filter, value } = button.dataset;
      chosen[filter] = chosen[filter] === value ? "" : value;
      apply();
      remember();
    });
  }

  clear.addEventListener("click", () => {
    reset();
    input.focus();
  });

  document.addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    const typing = event.target instanceof HTMLElement && event.target.matches("input, textarea, select");
    if (event.key === "/" && !typing) {
      event.preventDefault();
      input.focus();
      input.select();
    } else if (event.key === "Escape") {
      event.preventDefault();
      reset();
    }
  });

  window.addEventListener("popstate", restore);
  finder.hidden = false;
  restore();
  // Open on a wide screen or when a linked view filters; on a phone the cards come first.
  if (filters) filters.open = window.matchMedia("(min-width: 40rem)").matches || Object.values(chosen).some(Boolean);
})();
