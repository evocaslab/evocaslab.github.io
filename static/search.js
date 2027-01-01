// Search, filters and sort over the tool cards. Progressive enhancement: the page is complete without this file, and the
// controls are hidden until it runs. State lives in the URL query (?q=&starter=&kind=&lang=&tag=&sort=), so a view can be linked.
"use strict";

// The animated marks play once; a click on the mark, or the mouse entering its card, plays it again.
(() => {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  let plays = 0;
  for (const image of document.querySelectorAll(".tool-card img.mark[data-animated]")) {
    const card = image.closest(".tool-card");
    const source = image.getAttribute("src");
    let last = 0;
    const replay = () => {
      if (still.matches) return;
      last = Date.now();
      plays += 1;
      image.src = `${source}?play=${plays}`;
    };
    const button = document.createElement("button");
    button.type = "button";
    button.className = "replay";
    button.title = "Replay the animation";
    button.setAttribute("aria-label", `Replay the ${card.id} animation`);
    const mark = image.closest("picture") ?? image;
    mark.replaceWith(button);
    button.append(mark);
    button.addEventListener("click", replay);
    card.addEventListener("pointerenter", (event) => {
      if (event.pointerType === "mouse" && Date.now() - last > 2500) replay();
    });
  }
})();

// Details opens the card's dialog by the button's own command; showModal() covers a browser without invoker commands.
// Share hands a project's own page to the system's share sheet, else opens a small copy menu; a release has a button
// that copies its link. The status line says what was copied, and shows the text where the clipboard is refused.
(() => {
  const timers = new WeakMap();
  const copy = async (status, text, said) => {
    clearTimeout(timers.get(status));
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      status.textContent = text;
      return;
    }
    status.textContent = said;
    timers.set(
      status,
      setTimeout(() => (status.textContent = ""), 4000),
    );
  };

  for (const button of document.querySelectorAll("button.quick")) {
    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      const dialog = document.getElementById(button.getAttribute("commandfor"));
      button.addEventListener("click", () => dialog.showModal());
      dialog.querySelector('[command="close"]').addEventListener("click", () => dialog.close());
    }
    button.hidden = false;
  }

  // A card opens its details by a click or Enter anywhere but on a link or button. The open dialog has a stable address,
  // #<project>-details: Esc and Close take it off, Back closes it, and a link to it opens it.
  const dialogs = [...document.querySelectorAll("dialog.quick-look")];
  const here = () => window.location.hash.slice(1);
  const sync = () => {
    for (const dialog of dialogs) {
      if (dialog.id === here() && !dialog.open) dialog.showModal();
      else if (dialog.id !== here() && dialog.open) dialog.close();
    }
  };
  for (const dialog of dialogs) {
    dialog.addEventListener("close", () => {
      if (here() !== dialog.id) return;
      // Go back over the entry the open pushed, so Back does not reopen it. A dialog opened by a link pushed none, and
      // going back would leave the page: there only the address changes.
      if (window.history.state?.quickLook === dialog.id) window.history.back();
      else window.history.replaceState(null, "", window.location.pathname + window.location.search);
    });
  }
  const push = (dialog) => window.history.pushState({ quickLook: dialog.id }, "", `#${dialog.id}`);
  // After the sort below has run: moving a card in the page drops its open dialog out of the modal state, and Esc stops.
  const later = () => window.setTimeout(sync);
  window.addEventListener("hashchange", later);
  window.addEventListener("popstate", later);
  const open = (dialog) => {
    if (dialog.open) return;
    push(dialog);
    dialog.showModal();
  };
  for (const button of document.querySelectorAll("button.quick")) {
    button.addEventListener("click", () => {
      const dialog = document.getElementById(button.getAttribute("commandfor"));
      // The button's own command opens the dialog; the address follows it.
      if (here() !== dialog.id) push(dialog);
    });
  }
  for (const card of document.querySelectorAll(".tool-card:not(.tool-page)")) {
    const dialog = card.querySelector("dialog.quick-look");
    if (!dialog) continue;
    card.tabIndex = 0;
    card.classList.add("openable");
    card.addEventListener("click", (event) => {
      if (event.target instanceof Element && !event.target.closest("a, button, dialog, summary, input, ui-badge, ui-copy")) {
        open(dialog);
      }
    });
    card.addEventListener("keydown", (event) => {
      if (event.target === card && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        open(dialog);
      }
    });
  }
  later();

  // The share menu's buttons are made here, so their icons are too: build.py's MDI paths (test_collect.py pins them).
  const MENU_ICONS = {
    "Copy link":
      "M10.59,13.41C11,13.8 11,14.44 10.59,14.83C10.2,15.22 9.56,15.22 9.17,14.83C7.22,12.88 7.22,9.71 9.17,7.76V7.76L12.71,4.22C14.66,2.27 17.83,2.27 19.78,4.22C21.73,6.17 21.73,9.34 19.78,11.29L18.29,12.78C18.3,11.96 18.17,11.14 17.89,10.36L18.36,9.88C19.54,8.71 19.54,6.81 18.36,5.64C17.19,4.46 15.29,4.46 14.12,5.64L10.59,9.17C9.41,10.34 9.41,12.24 10.59,13.41M13.41,9.17C13.8,8.78 14.44,8.78 14.83,9.17C16.78,11.12 16.78,14.29 14.83,16.24V16.24L11.29,19.78C9.34,21.73 6.17,21.73 4.22,19.78C2.27,17.83 2.27,14.66 4.22,12.71L5.71,11.22C5.7,12.04 5.83,12.86 6.11,13.65L5.64,14.12C4.46,15.29 4.46,17.19 5.64,18.36C6.81,19.54 8.71,19.54 9.88,18.36L13.41,14.83C14.59,13.66 14.59,11.76 13.41,10.59C13,10.2 13,9.56 13.41,9.17Z",
    "Copy Markdown":
      "M19,21H8V7H19M19,5H8A2,2 0 0,0 6,7V21A2,2 0 0,0 8,23H19A2,2 0 0,0 21,21V7A2,2 0 0,0 19,5M16,1H4A2,2 0 0,0 2,3V17H4V3H16V1Z",
    "Copy install command":
      "M8 17V15H16V17H8M16 10L12 14L8 10H10.5V7H13.5V10H16M5 3H19C20.11 3 21 3.9 21 5V19C21 20.11 20.11 21 19 21H5C3.9 21 3 20.11 3 19V5C3 3.9 3.9 3 5 3M5 5V19H19V5H5Z",
  };
  const icon = (path) => {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    for (const [key, value] of [
      ["class", "mdi"],
      ["viewBox", "0 0 24 24"],
      ["aria-hidden", "true"],
      ["focusable", "false"],
    ])
      svg.setAttribute(key, value);
    const shape = document.createElementNS(ns, "path");
    shape.setAttribute("d", path);
    svg.append(shape);
    return svg;
  };

  for (const button of document.querySelectorAll("button.share")) {
    const status = button.nextElementSibling;
    const { title, url, markdown, install } = button.dataset;
    const menu = document.createElement("span");
    menu.className = "share-menu";
    menu.setAttribute("role", "group");
    menu.setAttribute("aria-label", `Share ${title}`);
    const show = (open) => {
      menu.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
    };
    for (const [name, text, said] of [
      ["Copy link", url, "Link copied"],
      ["Copy Markdown", markdown, "Markdown copied"],
      ["Copy install command", install, "Install command copied"],
    ]) {
      if (!text) continue;
      const item = document.createElement("button");
      item.type = "button";
      item.className = "button";
      item.append(icon(MENU_ICONS[name]), name);
      item.addEventListener("click", () => {
        show(false);
        button.focus();
        copy(status, text, said);
      });
      menu.append(item);
    }
    menu.hidden = true;
    status.after(menu);
    if (!navigator.share) button.setAttribute("aria-expanded", "false");

    // Escape closes the menu and goes no further: on the front page it would also clear the search.
    const escape = (event) => {
      if (event.key !== "Escape" || menu.hidden) return;
      event.preventDefault();
      event.stopPropagation();
      show(false);
      button.focus();
    };
    button.addEventListener("keydown", escape);
    menu.addEventListener("keydown", escape);

    button.addEventListener("click", async () => {
      if (navigator.share) {
        try {
          await navigator.share({ title, url });
          return;
        } catch (error) {
          if (error.name === "AbortError") return; // the reader closed the sheet
        }
      }
      status.textContent = "";
      show(menu.hidden);
    });
    button.hidden = false;
  }

  // The release button copies its link, says "Copied" for 2 seconds and announces it; where the clipboard is blocked it
  // shows the link in a read-only, selected field to copy by hand.
  for (const button of document.querySelectorAll("button.copy-link")) {
    const label = button.querySelector("span");
    const status = button.nextElementSibling;
    let timer;
    button.addEventListener("click", async () => {
      clearTimeout(timer);
      status.replaceChildren();
      try {
        await navigator.clipboard.writeText(button.dataset.url);
      } catch {
        const field = document.createElement("input");
        field.readOnly = true;
        field.value = button.dataset.url;
        field.setAttribute("aria-label", "Release link");
        status.append(field);
        field.select();
        return;
      }
      label.textContent = "Copied";
      status.textContent = "Release link copied";
      timer = setTimeout(() => {
        label.textContent = "Copy link";
        status.textContent = "";
      }, 2000);
    });
    button.hidden = false;
  }
})();

// A click on a bar (vendor/chart.js) keeps that period's releases in the list below; say which and how many.
document.addEventListener("ui-chart-select", (event) => {
  const status = event.target.closest(".period")?.querySelector(".picked");
  if (!status) return;
  const { period, shown } = event.detail;
  status.textContent = period ? `${period}: ${shown} ${shown === 1 ? "release" : "releases"}` : "";
});

(() => {
  const finder = document.getElementById("finder");
  const input = document.getElementById("q");
  const count = document.getElementById("count");
  const clear = document.getElementById("clear");
  const none = document.getElementById("none");
  if (!finder || !input || !count || !clear || !none) return;

  const cards = [...document.querySelectorAll(".tool-card")];
  const groups = [...document.querySelectorAll(".group")];
  const sort = document.getElementById("sort");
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
  const chosen = { starter: "", kind: "", lang: "", tag: "" };

  const known = (kind, value) => buttons.some((b) => b.dataset.filter === kind && b.dataset.value === value);

  const matches = (card, words) =>
    words.every((word) => card.dataset.search.includes(word)) &&
    (!chosen.starter || card.dataset.starter.split("|").includes(chosen.starter)) &&
    (!chosen.kind || card.dataset.kind.split(" ").includes(chosen.kind)) &&
    (!chosen.lang || card.dataset.lang === chosen.lang) &&
    (!chosen.tag || card.dataset.tags.split(" ").includes(chosen.tag));

  // Text sorts A to Z, dates newest first, numbers largest first; ties keep the curated order.
  const compare = (key) => (a, b) => {
    const curated = Number(a.dataset.order) - Number(b.dataset.order);
    if (key === "name") return a.dataset.name.localeCompare(b.dataset.name) || curated;
    if (key === "released" || key === "active") return b.dataset[key].localeCompare(a.dataset[key]) || curated;
    if (key === "stars" || key === "downloads") return Number(b.dataset[key]) - Number(a.dataset[key]) || curated;
    return curated;
  };

  // Cards are sorted inside their group, so pinned ones stay on top.
  const arrange = () => {
    for (const group of groups) {
      const list = group.querySelector(".tools");
      list.append(...[...list.children].sort(compare(sort?.value ?? "curated")));
    }
  };

  const apply = () => {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const card of cards) {
      card.hidden = !matches(card, words);
      if (!card.hidden) shown += 1;
    }
    for (const group of groups) group.hidden = !group.querySelector(".tool-card:not([hidden])");
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(chosen[button.dataset.filter] === button.dataset.value));
    }
    const active = Boolean(input.value || Object.values(chosen).some(Boolean));
    count.textContent = active ? `${shown} of ${cards.length} projects` : `${cards.length} projects`;
    clear.hidden = !active;
    none.hidden = shown > 0;
  };

  const remember = () => {
    const url = new URL(window.location.href);
    const order = sort && sort.value !== "curated" ? sort.value : "";
    for (const [key, value] of Object.entries({ q: input.value, ...chosen, sort: order })) {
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
    if (sort) {
      const value = query.get("sort") ?? "";
      sort.value = [...sort.options].some((o) => o.value === value) ? value : "curated";
      arrange();
    }
    apply();
  };

  const reset = () => {
    input.value = "";
    for (const kind of Object.keys(chosen)) chosen[kind] = "";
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

  sort?.addEventListener("change", () => {
    arrange();
    remember();
  });

  clear.addEventListener("click", () => {
    reset();
    input.focus();
  });

  document.addEventListener("keydown", (event) => {
    // A badge or a chart that used the key already (parts.js, chart.js) keeps it.
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    if (document.querySelector("dialog[open]")) return; // Esc belongs to the dialog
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
