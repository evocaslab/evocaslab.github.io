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
      item.textContent = name;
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

// A chart is one Tab stop, on its last bar; arrow keys, Home and End move between its bars. Without this file every bar
// is a Tab stop. style.css shows the value of the hovered or focused bar.
(() => {
  for (const chart of document.querySelectorAll(".chart")) {
    const slots = [...chart.querySelectorAll(".slot")];
    const stop = (at) => slots.forEach((slot, i) => slot.setAttribute("tabindex", i === at ? "0" : "-1"));
    stop(slots.length - 1);
    chart.addEventListener("keydown", (event) => {
      const at = slots.indexOf(event.target);
      const to = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: slots.length - 1 }[event.key];
      if (at < 0 || to === undefined || event.altKey || event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      const next = Math.min(Math.max(to, 0), slots.length - 1);
      stop(next);
      slots[next].focus();
    });
  }
})();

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
    if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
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
