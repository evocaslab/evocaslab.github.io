/* Framework-free parts: <ui-badge> (tooltip) and <ui-chips> (filter chips); docs/static-layer.md. ES2019, no dependencies, no network, no eval. */
(function (w, d) {
  if (!w.customElements) return;

  /* <ui-badge><button class="ui-badge" aria-describedby="id">..</button><span role="tooltip" id="id">..</span></ui-badge>
     Hover and keyboard focus show the tooltip through CSS alone; here a tap toggles it (data-open), a tap elsewhere or
     Escape closes it (data-dismissed keeps it closed until the pointer or the focus leaves, WCAG 1.4.13). */
  var openBadge = null;

  function closeBadge(badge, dismiss) {
    badge.removeAttribute("data-open");
    if (dismiss) badge.setAttribute("data-dismissed", "");
    if (openBadge === badge) openBadge = null;
  }

  function showing(badge) {
    if (badge.hasAttribute("data-dismissed")) return false;
    return badge.hasAttribute("data-open") || badge.matches(":hover") || badge.contains(d.activeElement);
  }

  w.customElements.define(
    "ui-badge",
    class extends HTMLElement {
      connectedCallback() {
        var self = this;
        var pointer = "";
        /* Runs again when the element moves (a sorted list); a second set of listeners would undo each tap. */
        if (self.wired) return;
        self.wired = true;
        self.addEventListener("pointerdown", function (e) {
          pointer = e.pointerType;
        });
        self.addEventListener("click", function () {
          /* A mouse already shows it on hover; a tap or a key press toggles it. */
          if (pointer === "mouse") return;
          pointer = "";
          if (self.hasAttribute("data-open")) closeBadge(self, false);
          else {
            if (openBadge) closeBadge(openBadge, false);
            self.removeAttribute("data-dismissed");
            self.setAttribute("data-open", "");
            openBadge = self;
          }
        });
        self.addEventListener("pointerleave", function () {
          self.removeAttribute("data-dismissed");
        });
        self.addEventListener("focusout", function () {
          self.removeAttribute("data-dismissed");
        });
      }
    },
  );

  d.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var badges = d.querySelectorAll("ui-badge");
    for (var i = 0; i < badges.length; i++) {
      if (showing(badges[i])) {
        closeBadge(badges[i], true);
        e.preventDefault();
        return;
      }
    }
  });
  d.addEventListener("pointerdown", function (e) {
    if (openBadge && !openBadge.contains(e.target)) closeBadge(openBadge, false);
  });

  /* <ui-chips data-target="#list" [data-status="#id" data-status-text="{n} of {total} shown"]>
       <div role="group" aria-label=".."><button type="button" class="ui-chip" data-filter="all|tag" aria-pressed="false">..</button>..</div>
     Items of the target carry data-tags="a b". No chip pressed, or "all", shows every item; otherwise an item shows when it has one of the pressed tags.
     Fires `ui-chips-change` (detail: tags, shown, total) on the element. */
  w.customElements.define(
    "ui-chips",
    class extends HTMLElement {
      connectedCallback() {
        var self = this;
        var chips = Array.prototype.slice.call(self.querySelectorAll("button[data-filter]"));
        if (self.wired) return;
        self.wired = true;

        function items() {
          var list = self.getAttribute("data-target") ? d.querySelector(self.getAttribute("data-target")) : null;
          return list ? Array.prototype.slice.call(list.querySelectorAll("[data-tags]")) : [];
        }

        function pressed() {
          return chips
            .filter(function (c) {
              return c.getAttribute("aria-pressed") === "true" && c.getAttribute("data-filter") !== "all";
            })
            .map(function (c) {
              return c.getAttribute("data-filter");
            });
        }

        function apply() {
          var tags = pressed();
          var all = items();
          var shown = 0;
          all.forEach(function (item) {
            var own = (item.getAttribute("data-tags") || "").split(/\s+/);
            var match =
              tags.length === 0 ||
              tags.some(function (t) {
                return own.indexOf(t) >= 0;
              });
            item.hidden = !match;
            if (match) shown++;
          });
          chips.forEach(function (c) {
            if (c.getAttribute("data-filter") === "all") c.setAttribute("aria-pressed", String(tags.length === 0));
          });
          var status = self.getAttribute("data-status") ? d.querySelector(self.getAttribute("data-status")) : null;
          var template = self.getAttribute("data-status-text");
          if (status && template) status.textContent = template.replace("{n}", String(shown)).replace("{total}", String(all.length));
          self.dispatchEvent(new w.CustomEvent("ui-chips-change", { bubbles: true, detail: { tags: tags, shown: shown, total: all.length } }));
        }

        self.addEventListener("click", function (e) {
          var chip = e.target && e.target.closest ? e.target.closest("button[data-filter]") : null;
          if (!chip || !self.contains(chip)) return;
          if (chip.getAttribute("data-filter") === "all") {
            chips.forEach(function (c) {
              c.setAttribute("aria-pressed", "false");
            });
          } else chip.setAttribute("aria-pressed", String(chip.getAttribute("aria-pressed") !== "true"));
          apply();
        });
        apply();
      }
    },
  );
})(window, document);
