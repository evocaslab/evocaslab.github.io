/* The framework-free chart: <ui-chart> (docs/static-layer.md). ES2019, no dependencies, no network, no eval. */
(function (w, d) {
  if (!w.customElements || w.customElements.get("ui-chart")) return;
  /* BEGIN chartCore: generated from src/chart/core.ts by `just release-chart-build`; do not edit here */
  const POINT_BUDGET = 1000;
  const LABEL_CHAR_PX = 7;
  const DEFAULT_WIDTH = 640;
  const DEFAULT_HEIGHT = 320;
  const FONT_PX = 12;
  const TICK_GAP = 6;
  const AXIS_TITLE_H = 18;
  const TICK_LABEL_H = 16;
  const LEGEND_ROW_H = 20;
  const PLOT_RIGHT = 16;
  const LABEL_GAP = 6;
  const LABEL_ROW_H = 14;
  const LABEL_MARGIN_SHARE = 0.25;
  const PALETTE = ["#0072b2", "#c44e00", "#00875f", "#b5499c", "#6f55c0", "#8a6d00", "#1b7f9c", "#a33a3a"];
  const DASHES = ["", "6 3", "2 3", "8 3 2 3"];
  const HOUR = 3600000;
  const DAY = 24 * HOUR;
  const TIME_STEPS = [...[1000, 60000].flatMap((unit) => [1, 2, 5, 10, 15, 30].map((n) => n * unit)), HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 7 * DAY, 14 * DAY, 30 * DAY, 91 * DAY, 182 * DAY, 365 * DAY];
  function esc(text) {
      if (!/[&<>"]/.test(text))
          return text;
      return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function r2(n) {
      return String(Math.round(n * 100) / 100);
  }
  function formatNumber(n) {
      const rounded = Number(n.toPrecision(6));
      return Object.is(rounded, -0) ? "0" : String(rounded);
  }
  function pad(n) {
      return String(n).padStart(2, "0");
  }
  function formatTime(ms, withClock, withSeconds = false) {
      const d = new Date(ms);
      const date = `${String(d.getUTCFullYear())}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
      return withClock ? `${date} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}${withSeconds ? `:${pad(d.getUTCSeconds())}` : ""}` : date;
  }
  function niceStep(raw) {
      const exp = 10 ** Math.floor(Math.log10(raw));
      const f = raw / exp;
      let nice = 10;
      if (f <= 1)
          nice = 1;
      else if (f <= 2)
          nice = 2;
      else if (f <= 5)
          nice = 5;
      return nice * exp;
  }
  function multiples(lo, hi, step) {
      const out = [];
      const first = Math.ceil(lo / step - 1e-9);
      for (let k = first; out.length < 200; k += 1) {
          const t = Number((k * step).toPrecision(12));
          if (t > hi + step * 1e-9)
              break;
          out.push(t);
      }
      return out;
  }
  function niceScale(lo, hi, fixed) {
      let a = lo;
      let b = hi;
      if (b < a) {
          if (fixed.lo)
              b = a;
          else
              a = b;
      }
      if (b - a <= 0) {
          a -= 1;
          b += 1;
      }
      const step = niceStep((b - a) / 4);
      if (!fixed.lo)
          a = Math.floor(a / step + 1e-9) * step;
      if (!fixed.hi)
          b = Math.ceil(b / step - 1e-9) * step;
      return { lo: Number(a.toPrecision(12)), hi: Number(b.toPrecision(12)), ticks: multiples(a, b, step) };
  }
  function timeScale(lo, hi, fixed) {
      var _a;
      let a = lo;
      let b = hi;
      if (b < a) {
          if (fixed.lo)
              b = a;
          else
              a = b;
      }
      if (b - a <= 0) {
          a -= DAY;
          b += DAY;
      }
      const want = (b - a) / 5;
      const step = (_a = TIME_STEPS.find((s) => s >= want)) !== null && _a !== void 0 ? _a : niceStep(want / DAY) * DAY;
      return { lo: a, hi: b, ticks: multiples(a, b, step) };
  }
  function keepEvery(items, room, each) {
      if (items.length === 0)
          return items;
      const k = Math.max(1, Math.ceil((each + 8) / Math.max(room / items.length, 1)));
      return k === 1 ? items : items.filter((_, i) => i % k === 0);
  }
  function toNumber(value, time) {
      if (value === null || (typeof value === "string" && value.trim() === ""))
          return null;
      const n = typeof value === "number" || !time ? Number(value) : Date.parse(value);
      return Number.isFinite(n) ? n : null;
  }
  function axisTitle(axis) {
      return axis.unit === undefined || axis.unit === "" ? axis.label : `${axis.label} (${axis.unit})`;
  }
  function withUnit(value, unit) {
      return unit === undefined || unit === "" ? value : `${value} ${unit}`;
  }
  function cell(value) {
      return value === null ? "" : String(value);
  }
  function tokenOf(index) {
      return `--ui-chart-${String(index + 1)}`;
  }
  function seriesColour(index) {
      var _a;
      return `var(${tokenOf(index)}, ${(_a = PALETTE[index % PALETTE.length]) !== null && _a !== void 0 ? _a : "#0072b2"})`;
  }
  function paint(property, index, classes) {
      if (classes)
          return ` class="ui-chart-${property}-${String((index % PALETTE.length) + 1)}"`;
      return ` style="${property}:${seriesColour(index)}"`;
  }
  function marker(at, extra) {
      const { cx, cy, r } = at;
      const s = at.shape % 3;
      if (s === 0)
          return `<circle cx="${r2(cx)}" cy="${r2(cy)}" r="${r2(r)}"${extra}/>`;
      if (s === 1)
          return `<rect x="${r2(cx - r)}" y="${r2(cy - r)}" width="${r2(2 * r)}" height="${r2(2 * r)}"${extra}/>`;
      const pts = `${r2(cx)},${r2(cy - r * 1.2)} ${r2(cx + r * 1.2)},${r2(cy + r)} ${r2(cx - r * 1.2)},${r2(cy + r)}`;
      return `<polygon points="${pts}"${extra}/>`;
  }
  function holeKey(series, x) {
      return `${String(series)}|${String(x)}`;
  }
  function xValue(raw, xType, categories) {
      if (xType !== "category")
          return toNumber(raw, xType === "time");
      const label = String(raw);
      if (!categories.includes(label))
          categories.push(label);
      return categories.indexOf(label);
  }
  function missingDays(spec, positions) {
      var _a, _b;
      if (spec.x.every !== "day" || spec.x.type !== "time" || positions.length === 0)
          return [];
      const have = new Set(positions.map((x) => Math.floor(x / DAY)));
      const first = Math.floor(((_a = spec.x.min) !== null && _a !== void 0 ? _a : Math.min(...positions)) / DAY);
      const last = Math.floor(((_b = spec.x.max) !== null && _b !== void 0 ? _b : Math.max(...positions)) / DAY);
      const out = [];
      for (let day = first; day <= last && day - first < 3660; day += 1)
          if (!have.has(day))
              out.push(day * DAY);
      return out;
  }
  function collect(spec, rows, xType) {
      const seriesNames = spec.series === undefined ? [spec.y.label] : [];
      const categories = [];
      const data = [];
      const positions = new Set();
      const holes = new Set();
      rows.forEach((row, index) => {
          var _a, _b, _c;
          const name = spec.series === undefined ? spec.y.label : cell((_a = row[spec.series]) !== null && _a !== void 0 ? _a : null);
          if (!seriesNames.includes(name))
              seriesNames.push(name);
          const rawX = (_b = row[spec.x.field]) !== null && _b !== void 0 ? _b : null;
          if (rawX === null)
              return;
          const x = xValue(rawX, xType, categories);
          if (x === null)
              return;
          positions.add(x);
          const series = seriesNames.indexOf(name);
          const y = toNumber((_c = row[spec.y.field]) !== null && _c !== void 0 ? _c : null, false);
          if (y === null)
              holes.add(holeKey(series, x));
          else
              data.push({ row: index, series, x, y });
      });
      for (const x of missingDays(spec, [...positions])) {
          positions.add(x);
          seriesNames.forEach((_, series) => holes.add(holeKey(series, x)));
      }
      return { seriesNames, categories, data, positions: [...positions].sort((a, b) => a - b), holes };
  }
  function barStep(xs, time) {
      const steps = xs.slice(1).map((x, i) => { var _a; return x - ((_a = xs[i]) !== null && _a !== void 0 ? _a : x); });
      const alone = time ? DAY : 1;
      return steps.length > 0 ? Math.min(...steps) : alone;
  }
  function isBarKind(kind) {
      return kind === "bar" || kind === "grouped-bar" || kind === "stacked-bar";
  }
  function unfinishedAt(m) {
      const raw = m.spec.unfinished;
      if (raw === undefined)
          return undefined;
      const x = m.xType === "category" ? m.categories.indexOf(String(raw)) : toNumber(raw, m.xType === "time");
      return x === null || !m.positions.includes(x) ? undefined : x;
  }
  function stackBreaks(c, hidden) {
      const have = new Set(c.data.map((d) => holeKey(d.series, d.x)));
      const shown = c.seriesNames.flatMap((name, i) => (hidden.has(name) ? [] : [i]));
      return new Set(c.positions.filter((x) => shown.some((series) => !have.has(holeKey(series, x)))));
  }
  function yValues(visible, stack) {
      var _a;
      if (!stack)
          return visible.map((d) => d.y);
      const totals = new Map();
      for (const d of visible)
          totals.set(d.x, ((_a = totals.get(d.x)) !== null && _a !== void 0 ? _a : 0) + d.y);
      return [...totals.values()];
  }
  function xScaleOf(model, spec, options) {
      var _a, _b, _c, _d;
      const xType = (_a = spec.x.type) !== null && _a !== void 0 ? _a : (spec.kind === "scatter" ? "number" : "category");
      if (xType === "category" || model.data.length === 0)
          return {};
      const xs = model.positions;
      const domain = [(_b = spec.x.min) !== null && _b !== void 0 ? _b : Math.min(...xs), (_c = spec.x.max) !== null && _c !== void 0 ? _c : Math.max(...xs)];
      const zoomed = options.xRange !== undefined;
      const pad = isBarKind(spec.kind) ? barStep(xs, xType === "time") / 2 : 0;
      const [from, to] = (_d = options.xRange) !== null && _d !== void 0 ? _d : domain;
      const lo = from <= domain[0] ? from - pad : from;
      const hi = to >= domain[1] ? to + pad : to;
      const fixed = { lo: zoomed || spec.x.min !== undefined, hi: zoomed || spec.x.max !== undefined };
      return { domain, scale: xType === "time" ? timeScale(lo, hi, fixed) : niceScale(lo, hi, fixed) };
  }
  function buildModel(spec, rows, options) {
      var _a, _b, _c, _d, _e, _f, _g, _h;
      const xType = (_a = spec.x.type) !== null && _a !== void 0 ? _a : (spec.kind === "scatter" ? "number" : "category");
      const isStack = spec.kind === "stacked-bar" || spec.kind === "stacked-area";
      const isBar = isBarKind(spec.kind);
      const collected = collect(spec, rows, xType);
      const hidden = new Set((_b = options.hidden) !== null && _b !== void 0 ? _b : []);
      const { domain, scale } = xScaleOf(collected, spec, options);
      const broken = isStack ? stackBreaks(collected, hidden) : new Set();
      const visible = collected.data.filter((d) => { var _a; return !hidden.has((_a = collected.seriesNames[d.series]) !== null && _a !== void 0 ? _a : "") && !broken.has(d.x) && (scale === undefined || (d.x >= scale.lo && d.x <= scale.hi)); });
      const ys = yValues(visible, isStack);
      const fromZero = isBar || isStack;
      let yLo = (_c = spec.y.min) !== null && _c !== void 0 ? _c : (ys.length > 0 ? Math.min(...ys) : 0);
      let yHi = (_d = spec.y.max) !== null && _d !== void 0 ? _d : (ys.length > 0 ? Math.max(...ys) : 1);
      if (fromZero && spec.y.min === undefined)
          yLo = Math.min(yLo, 0);
      if (fromZero && spec.y.max === undefined)
          yHi = Math.max(yHi, 0);
      const yScale = niceScale(yLo, yHi, { lo: spec.y.min !== undefined, hi: spec.y.max !== undefined });
      const words = { noData: (_f = (_e = options.words) === null || _e === void 0 ? void 0 : _e.noData) !== null && _f !== void 0 ? _f : "no data", unfinished: (_h = (_g = options.words) === null || _g === void 0 ? void 0 : _g.unfinished) !== null && _h !== void 0 ? _h : "not finished" };
      return { ...collected, spec, xType, categorical: xType === "category", isBar, isStack, broken, words, hidden, xDomain: domain, xScale: scale, yScale, visible, classes: options.colours === "class", interactive: options.interactive === true };
  }
  function legendLayout(names, width) {
      const items = [];
      let cursor = 0;
      let row = 0;
      for (const name of names) {
          const w = 28 + name.length * LABEL_CHAR_PX + 16;
          if (cursor > 0 && cursor + w > width - 16) {
              cursor = 0;
              row += 1;
          }
          items.push({ name, x: cursor, row });
          cursor += w;
      }
      return { items, rows: row + 1 };
  }
  function labelWidth(name) {
      return name.length * LABEL_CHAR_PX;
  }
  function labelRoomOf(m, width) {
      if (m.spec.kind !== "line" || m.seriesNames.length < 2)
          return 0;
      const cap = Math.floor(width * LABEL_MARGIN_SHARE);
      const fits = m.seriesNames.map(labelWidth).filter((w) => w <= cap);
      return fits.length === 0 ? 0 : Math.max(...fits) + LABEL_GAP;
  }
  function buildLayout(m, options) {
      var _a, _b, _c, _d, _e, _f, _g;
      const width = (_b = (_a = options.width) !== null && _a !== void 0 ? _a : m.spec.width) !== null && _b !== void 0 ? _b : DEFAULT_WIDTH;
      const height = (_d = (_c = options.height) !== null && _c !== void 0 ? _c : m.spec.height) !== null && _d !== void 0 ? _d : DEFAULT_HEIGHT;
      const legendOn = ((_e = options.legend) !== null && _e !== void 0 ? _e : "svg") === "svg" && m.seriesNames.length > 1;
      const lay = legendOn ? legendLayout(m.seriesNames, width) : { items: [], rows: 0 };
      const yLabelW = Math.max(...m.yScale.ticks.map((t) => formatNumber(t).length), 1) * LABEL_CHAR_PX;
      const left = 8 + AXIS_TITLE_H + TICK_GAP + yLabelW + 6;
      const top = 12 + lay.rows * LEGEND_ROW_H;
      const bottom = 8 + AXIS_TITLE_H + TICK_GAP + TICK_LABEL_H + 6;
      const labelRoom = labelRoomOf(m, width);
      const plotW = Math.max(width - left - PLOT_RIGHT - labelRoom, 10);
      const plotH = Math.max(height - top - bottom, 10);
      const xs = (_f = m.xScale) !== null && _f !== void 0 ? _f : { lo: 0, hi: 1, ticks: [] };
      const clock = xs.hi - xs.lo < 3 * DAY;
      return {
          width,
          height,
          prefix: (_g = options.idPrefix) !== null && _g !== void 0 ? _g : "ui-chart",
          left,
          top,
          plotW,
          plotH,
          labelRoom,
          legend: lay.items,
          px: (v) => (m.categorical ? left + ((v + 0.5) / Math.max(m.categories.length, 1)) * plotW : left + ((v - xs.lo) / (xs.hi - xs.lo)) * plotW),
          py: (v) => top + plotH - ((v - m.yScale.lo) / (m.yScale.hi - m.yScale.lo)) * plotH,
          xLabel: (v) => (m.xType === "time" ? formatTime(v, clock, xs.hi - xs.lo < 600000) : formatNumber(v)),
      };
  }
  function drawLegend(m, l) {
      var _a;
      if (l.legend.length === 0)
          return [];
      const out = ['<g class="ui-chart-legend" fill="currentColor">'];
      for (const item of l.legend) {
          const i = m.seriesNames.indexOf(item.name);
          const cy = 10 + item.row * LEGEND_ROW_H;
          const gx = l.left - 8 + item.x;
          const dash = (_a = DASHES[i % 4]) !== null && _a !== void 0 ? _a : "";
          let swatch;
          if (m.isBar || m.isStack)
              swatch = `<rect x="${r2(gx)}" y="${r2(cy - 5)}" width="14" height="10"${paint("fill", i, m.classes)}/>`;
          else if (m.spec.kind === "line") {
              const dashAttr = dash === "" ? "" : ` stroke-dasharray="${dash}"`;
              swatch = `<line x1="${r2(gx)}" x2="${r2(gx + 16)}" y1="${r2(cy)}" y2="${r2(cy)}" stroke-width="2"${paint("stroke", i, m.classes)}${dashAttr}/>`;
          }
          else
              swatch = marker({ shape: i, cx: gx + 8, cy, r: 4 }, paint("fill", i, m.classes));
          const off = m.hidden.has(item.name) ? ' opacity="0.4"' : "";
          out.push(`<g data-series="${esc(item.name)}"${off}>${swatch}<text x="${r2(gx + 22)}" y="${r2(cy + 4)}">${esc(item.name)}</text></g>`);
      }
      out.push("</g>");
      return out;
  }
  function xTickLabels(m, l) {
      const baseY = l.top + l.plotH + TICK_GAP + 10;
      const out = [];
      if (m.categorical) {
          const widest = Math.max(...m.categories.map((c) => c.length), 1) * LABEL_CHAR_PX;
          const every = Math.max(1, Math.ceil((widest + 8) / (l.plotW / Math.max(m.categories.length, 1))));
          m.categories.forEach((c, i) => {
              if (i % every === 0)
                  out.push(`<text x="${r2(l.px(i))}" y="${r2(baseY)}" text-anchor="middle">${esc(c)}</text>`);
          });
          return out;
      }
      const scale = m.xScale;
      if (scale === undefined)
          return out;
      const labels = scale.ticks.map((t) => l.xLabel(t));
      const widest = Math.max(...labels.map((s) => s.length), 1) * LABEL_CHAR_PX;
      const keep = new Set(keepEvery(scale.ticks, l.plotW, widest));
      scale.ticks.forEach((t, i) => {
          var _a;
          if (!keep.has(t))
              return;
          const label = (_a = labels[i]) !== null && _a !== void 0 ? _a : "";
          const half = (label.length * LABEL_CHAR_PX) / 2;
          let anchor = "middle";
          if (l.px(t) + half > l.width)
              anchor = "end";
          else if (l.px(t) - half < 0)
              anchor = "start";
          out.push(`<text x="${r2(l.px(t))}" y="${r2(baseY)}" text-anchor="${anchor}">${esc(label)}</text>`);
      });
      return out;
  }
  function drawAxes(m, l) {
      const out = [`<g class="ui-chart-grid" stroke="currentColor" stroke-opacity="0.2" fill="none">`];
      for (const t of m.yScale.ticks)
          out.push(`<line x1="${r2(l.left)}" x2="${r2(l.left + l.plotW)}" y1="${r2(l.py(t))}" y2="${r2(l.py(t))}"/>`);
      out.push("</g>", `<g class="ui-chart-axes" stroke="currentColor" stroke-opacity="0.6" fill="none">`);
      out.push(`<line x1="${r2(l.left)}" x2="${r2(l.left)}" y1="${r2(l.top)}" y2="${r2(l.top + l.plotH)}"/>`);
      out.push(`<line x1="${r2(l.left)}" x2="${r2(l.left + l.plotW)}" y1="${r2(l.top + l.plotH)}" y2="${r2(l.top + l.plotH)}"/>`, "</g>");
      out.push(`<g class="ui-chart-ticks" fill="currentColor">`);
      for (const t of m.yScale.ticks)
          out.push(`<text x="${r2(l.left - TICK_GAP)}" y="${r2(l.py(t) + 4)}" text-anchor="end">${formatNumber(t)}</text>`);
      out.push(...xTickLabels(m, l), "</g>");
      out.push(`<g class="ui-chart-titles" fill="currentColor" font-weight="600"><text x="${r2(l.left + l.plotW / 2)}" y="${r2(l.height - 8)}" text-anchor="middle">${esc(axisTitle(m.spec.x))}</text>` +
          `<text transform="translate(${r2(8 + AXIS_TITLE_H - 4)} ${r2(l.top + l.plotH / 2)}) rotate(-90)" text-anchor="middle">${esc(axisTitle(m.spec.y))}</text></g>`);
      return out;
  }
  function readout(m, l, d) {
      var _a, _b;
      const xText = m.categorical ? ((_a = m.categories[d.x]) !== null && _a !== void 0 ? _a : "") : l.xLabel(d.x);
      const note = d.x === unfinishedAt(m) ? `, ${m.words.unfinished}` : "";
      const body = `${xText}: ${withUnit(formatNumber(d.y), m.spec.y.unit)}${note}`;
      return m.seriesNames.length > 1 || m.spec.series !== undefined ? `${(_b = m.seriesNames[d.series]) !== null && _b !== void 0 ? _b : ""}, ${body}` : body;
  }
  function bandWidth(m, l) {
      const scale = m.xScale;
      if (scale === undefined)
          return l.plotW / Math.max(m.categories.length, 1);
      return (barStep(m.positions, m.xType === "time") / (scale.hi - scale.lo)) * l.plotW;
  }
  function drawBars(m, l) {
      var _a, _b;
      const out = [];
      const points = [];
      const group = bandWidth(m, l) * 0.8;
      const each = m.isStack ? group : group / m.seriesNames.length;
      const zero = l.py(Math.min(Math.max(0, m.yScale.lo), m.yScale.hi));
      const tops = new Map();
      for (const d of [...m.visible].sort((a, b) => (m.isStack ? a.series - b.series : 0))) {
          const name = (_a = m.seriesNames[d.series]) !== null && _a !== void 0 ? _a : "";
          const x0 = l.px(d.x) - group / 2 + (m.isStack ? 0 : d.series * each);
          const below = m.isStack ? ((_b = tops.get(d.x)) !== null && _b !== void 0 ? _b : 0) : 0;
          if (m.isStack)
              tops.set(d.x, below + d.y);
          const base = m.isStack ? l.py(below) : zero;
          const y1 = l.py(below + d.y);
          const barY = Math.min(y1, base);
          out.push(`<rect data-series="${esc(name)}" x="${r2(x0)}" y="${r2(barY)}" width="${r2(Math.max(each - 1, 1))}" height="${r2(Math.abs(base - y1))}"${paint("fill", d.series, m.classes)}/>`);
          points.push({ series: name, row: d.row, px: x0 + each / 2, py: barY, label: readout(m, l, d) });
      }
      return { out, points };
  }
  function stackRuns(m) {
      const runs = [];
      let run = [];
      for (const x of [...m.positions, undefined]) {
          if (x !== undefined && !m.broken.has(x))
              run.push(x);
          else if (run.length > 0) {
              runs.push(run);
              run = [];
          }
      }
      return runs;
  }
  function drawAreas(m, l) {
      const out = [];
      const points = [];
      const values = new Map(m.visible.map((d) => [holeKey(d.series, d.x), d]));
      const tops = new Map();
      const thin = Math.min(bandWidth(m, l) * 0.4, 12);
      m.seriesNames.forEach((name, i) => {
          var _a;
          if (m.hidden.has(name))
              return;
          for (const run of stackRuns(m)) {
              const upper = [];
              const lower = [];
              for (const x of run) {
                  const d = values.get(holeKey(i, x));
                  if (d === undefined)
                      continue;
                  const below = (_a = tops.get(x)) !== null && _a !== void 0 ? _a : 0;
                  tops.set(x, below + d.y);
                  const edges = run.length === 1 ? [l.px(x) - thin / 2, l.px(x) + thin / 2] : [l.px(x)];
                  for (const px of edges) {
                      upper.push(`${r2(px)},${r2(l.py(below + d.y))}`);
                      lower.unshift(`${r2(px)},${r2(l.py(below))}`);
                  }
                  points.push({ series: name, row: d.row, px: l.px(x), py: l.py(below + d.y), label: readout(m, l, d) });
              }
              if (upper.length > 0)
                  out.push(`<polygon data-series="${esc(name)}" points="${[...upper, ...lower].join(" ")}"${paint("fill", i, m.classes)}/>`);
          }
      });
      return { out, points };
  }
  function column(m, l, { x, kind }) {
      const width = Math.max(bandWidth(m, l) * 0.9, 4);
      const word = kind === "missing" ? m.words.noData : m.words.unfinished;
      const half = labelWidth(word) / 2;
      const centre = Math.min(Math.max(l.px(x), half), l.width - half);
      const fill = kind === "unfinished" ? ' fill="currentColor" fill-opacity="0.08"' : ' fill="none"';
      const rect = `<rect class="ui-chart-${kind}" x="${r2(l.px(x) - width / 2)}" y="${r2(l.top)}" width="${r2(width)}" height="${r2(l.plotH)}"${fill} stroke="currentColor" stroke-opacity="0.35" stroke-dasharray="3 3"${m.interactive ? ` data-word="${esc(word)}" pointer-events="all"/>` : `><title>${esc(word)}</title></rect>`}`;
      return kind === "unfinished" ? `${rect}<text x="${r2(centre)}" y="${r2(l.top - 2)}" text-anchor="middle" fill="currentColor">${esc(word)}</text>` : rect;
  }
  function drawColumns(m, l) {
      const out = [];
      const inView = (x) => m.xScale === undefined || (x >= m.xScale.lo && x <= m.xScale.hi);
      if (m.isBar || m.isStack) {
          const shown = new Set(m.visible.map((d) => d.x));
          const anyShown = m.seriesNames.some((name) => !m.hidden.has(name));
          for (const x of m.positions)
              if (anyShown && !shown.has(x) && inView(x))
                  out.push(column(m, l, { x, kind: "missing" }));
      }
      const today = unfinishedAt(m);
      if (today !== undefined && inView(today))
          out.push(column(m, l, { x: today, kind: "unfinished" }));
      return out;
  }
  function drawPoints(m, l) {
      var _a;
      const out = [];
      const points = [];
      const sorted = [...m.visible].sort((a, b) => a.series - b.series || a.x - b.x || a.row - b.row);
      if (m.spec.kind === "line") {
          m.seriesNames.forEach((name, i) => {
              var _a;
              const mine = sorted.filter((d) => d.series === i);
              if (mine.length === 0)
                  return;
              const gapBefore = (d, k) => {
                  const prev = mine[k - 1];
                  return prev === undefined || m.positions.some((x) => x > prev.x && x < d.x && m.holes.has(holeKey(i, x)));
              };
              const path = mine.map((d, k) => `${gapBefore(d, k) ? "M" : "L"}${r2(l.px(d.x))} ${r2(l.py(d.y))}`).join("");
              const dash = (_a = DASHES[i % 4]) !== null && _a !== void 0 ? _a : "";
              const dashAttr = dash === "" ? "" : ` stroke-dasharray="${dash}"`;
              out.push(`<path data-series="${esc(name)}" d="${path}" fill="none" stroke-width="2" stroke-linejoin="round"${dashAttr}${paint("stroke", i, m.classes)}/>`);
          });
      }
      for (const d of sorted) {
          const name = (_a = m.seriesNames[d.series]) !== null && _a !== void 0 ? _a : "";
          const at = { shape: d.series, cx: l.px(d.x), cy: l.py(d.y), r: m.spec.kind === "line" ? 3 : 4 };
          out.push(marker(at, ` data-series="${esc(name)}"${paint("fill", d.series, m.classes)}`));
          points.push({ series: name, row: d.row, px: at.cx, py: at.cy, label: readout(m, l, d) });
      }
      return { out, points };
  }
  function drawLabels(m, l, points) {
      if (l.labelRoom === 0)
          return [];
      const ends = new Map();
      for (const p of points)
          ends.set(p.series, p);
      const placed = [];
      const texts = [];
      m.seriesNames.forEach((name) => {
          const end = ends.get(name);
          if (end === undefined || m.hidden.has(name))
              return;
          const x = end.px + LABEL_GAP;
          const y = end.py + 4;
          if (x + labelWidth(name) > l.width - 4 || placed.some((p) => Math.abs(p - y) < LABEL_ROW_H))
              return;
          placed.push(y);
          texts.push(`<text data-series="${esc(name)}" x="${r2(x)}" y="${r2(y)}">${esc(name)}</text>`);
      });
      return texts.length === 0 ? [] : [`<g class="ui-chart-labels" fill="currentColor">`, ...texts, "</g>"];
  }
  function tableRows(spec, m, rows) {
      const days = missingDays(spec, rows.flatMap((row) => { var _a, _b; return (_b = toNumber((_a = row[spec.x.field]) !== null && _a !== void 0 ? _a : null, true)) !== null && _b !== void 0 ? _b : []; }));
      if (days.length === 0)
          return rows;
      const added = days.flatMap((day) => m.seriesNames.map((name) => {
          const row = { [spec.x.field]: formatTime(day, false), [spec.y.field]: null };
          if (spec.series !== undefined)
              row[spec.series] = name;
          return row;
      }));
      const at = (row) => { var _a, _b; return (_b = toNumber((_a = row[spec.x.field]) !== null && _a !== void 0 ? _a : null, true)) !== null && _b !== void 0 ? _b : 0; };
      return [...rows, ...added].sort((a, b) => at(a) - at(b));
  }
  function buildTable(m, rows) {
      const { spec } = m;
      const head = [spec.series === undefined ? "" : `<th scope="col">${esc(spec.series)}</th>`, `<th scope="col">${esc(axisTitle(spec.x))}</th>`, `<th scope="col">${esc(axisTitle(spec.y))}</th>`].join("");
      const body = tableRows(spec, m, rows)
          .map((row) => {
          var _a, _b, _c, _d;
          const s = spec.series === undefined ? "" : `<td>${esc(cell((_a = row[spec.series]) !== null && _a !== void 0 ? _a : null))}</td>`;
          const x = cell((_b = row[spec.x.field]) !== null && _b !== void 0 ? _b : null);
          const note = spec.unfinished !== undefined && x === String(spec.unfinished) ? ` (${m.words.unfinished})` : "";
          const y = toNumber((_c = row[spec.y.field]) !== null && _c !== void 0 ? _c : null, false) === null ? m.words.noData : cell((_d = row[spec.y.field]) !== null && _d !== void 0 ? _d : null);
          return `<tr>${s}<td>${esc(x + note)}</td><td>${esc(y)}</td></tr>`;
      })
          .join("\n");
      return `<table class="ui-chart-table">\n<caption>${esc(spec.title)}</caption>\n<thead><tr>${head}</tr></thead>\n<tbody>\n${body}\n</tbody>\n</table>`;
  }
  function svgOpen(spec, l, interactive) {
      var _a;
      const titleId = `${l.prefix}-title`;
      const descId = `${l.prefix}-desc`;
      const summary = (_a = spec.summary) !== null && _a !== void 0 ? _a : "";
      const hasDesc = summary !== "";
      const name = interactive
          ? `aria-label="${esc(hasDesc ? `${spec.title} ${summary}` : spec.title)}"`
          : `aria-labelledby="${titleId}${hasDesc ? ` ${descId}` : ""}"`;
      const out = [
          `<svg xmlns="http://www.w3.org/2000/svg" class="ui-chart-svg" viewBox="0 0 ${String(l.width)} ${String(l.height)}" width="${String(l.width)}" height="${String(l.height)}" role="img" font-size="${String(FONT_PX)}" font-family="inherit" ${name}>`,
      ];
      if (interactive)
          return out;
      out.push(`<title id="${titleId}">${esc(spec.title)}</title>`);
      if (hasDesc)
          out.push(`<desc id="${descId}">${esc(summary)}</desc>`);
      return out;
  }
  function placeTip(at, tip, plot) {
      const clamp = (v, max) => Math.max(Math.min(v, max), 0);
      const before = at.px - 12 - tip.width;
      const after = at.px + 12;
      const above = at.py - 8 - tip.height;
      const fitsAfter = after + tip.width <= plot.width;
      if (before >= 0 || fitsAfter) {
          const left = before >= 0 && (at.px > plot.width / 2 || !fitsAfter) ? before : after;
          return { left, top: clamp(above, plot.height - tip.height) };
      }
      return { left: clamp(at.px - tip.width / 2, plot.width - tip.width), top: above >= 0 ? above : clamp(at.py + 12, plot.height - tip.height) };
  }
  function renderChart(spec, rows, options = {}) {
      const m = buildModel(spec, rows, options);
      const l = buildLayout(m, options);
      const out = svgOpen(spec, l, m.interactive);
      if (!m.categorical)
          out.push(`<clipPath id="${l.prefix}-clip"><rect x="${r2(l.left)}" y="${r2(l.top)}" width="${r2(l.plotW)}" height="${r2(l.plotH)}"/></clipPath>`);
      out.push(...drawLegend(m, l), ...drawAxes(m, l));
      let draw = m.isBar ? drawBars : drawPoints;
      if (spec.kind === "stacked-area")
          draw = drawAreas;
      const marks = draw(m, l);
      out.push(`<g class="ui-chart-marks"${m.categorical ? "" : ` clip-path="url(#${l.prefix}-clip)"`}>`, ...drawColumns(m, l), ...marks.out);
      const labels = drawLabels(m, l, marks.points);
      out.push(...(labels.length === 0 ? ["</g></svg>"] : ["</g>", ...labels, "</svg>"]));
      const warnings = [];
      if (m.data.length > POINT_BUDGET) {
          warnings.push(`${String(m.data.length)} marks is over the budget of ${String(POINT_BUDGET)}: aggregate the data, or use a canvas chart library (ECharts, uPlot) for a dense chart.`);
      }
      if (m.isStack && m.data.some((d) => d.y < 0))
          warnings.push("A stacked chart needs values of 0 or more: use a line or grouped bars.");
      const result = {
          svg: out.join("\n"),
          table: buildTable(m, rows),
          points: marks.points,
          legend: m.seriesNames.map((name, i) => ({ series: name, token: tokenOf(i), colour: seriesColour(i), hidden: m.hidden.has(name) })),
          warnings,
          plot: { left: l.left, top: l.top, width: l.plotW, height: l.plotH },
      };
      if (m.xDomain !== undefined)
          result.xDomain = m.xDomain;
      if (m.xScale !== undefined)
          result.xShown = [m.xScale.lo, m.xScale.hi];
      return result;
  }
  /* END chartCore */
  var FIGURE_HEIGHT = 320;
  var counter = 0;
  var NAV = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] };

  function el(tag, cls, text) {
    var node = d.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /** Parse SVG markup (the root carries xmlns) into nodes of this document, without `innerHTML`. */
  function svgNodes(markup) {
    var parsed = new w.DOMParser().parseFromString(markup, "image/svg+xml");
    return Array.prototype.map.call(parsed.documentElement.childNodes, function (n) {
      return d.importNode(n, true);
    });
  }

  /** Make one `<ui-chart>` interactive: the server drew the SVG and the table; this redraws the SVG from the JSON. */
  function enhance(host) {
    var data = host.querySelector('script[type="application/json"]');
    var plot = host.querySelector("[data-ui-chart-plot]");
    var figure = host.querySelector("figure");
    if (!data || !plot || !figure) return;
    var model;
    try {
      model = JSON.parse(data.textContent || "");
    } catch (e) {
      return;
    }
    var spec = model.spec;
    var rows = model.rows;
    if (!spec || !Array.isArray(rows) || rows.length === 0) return;
    var id = "ui-chart-" + ++counter;
    var height = Number(host.getAttribute("data-height")) || FIGURE_HEIGHT;
    var timeAxis = spec.x && spec.x.type === "time";
    var hidden = [];
    var xRange = null;
    var active = null;
    var hovered = false;
    var band = null; /* the word of a shaded band under the pointer */
    var drag = null;
    var dragged = false;
    var result = null;
    var selected = null;
    var bySeries = new Map();
    var rangeButtons = Array.prototype.slice.call(host.querySelectorAll("button[data-range]"));
    var fold = host.querySelector("details.ui-chart-data");
    if (host.getAttribute("data-table") === "sr" && fold && fold.querySelector("table")) {
      /* A text table for screen readers only: it leaves the fold and is visually hidden, not display:none. */
      var sr = el("div", "ui-chart-sr");
      sr.appendChild(fold.querySelector("table"));
      fold.parentNode.replaceChild(sr, fold);
    }
    var text = {
      zoomIn: host.getAttribute("data-zoom-in") || "Zoom in",
      zoomOut: host.getAttribute("data-zoom-out") || "Zoom out",
      plot: host.getAttribute("data-plot-label") || spec.title + ". Arrow keys move between points.",
    };

    var tools = el("div", "ui-chart__tools");
    var area = el("div", "ui-chart-area");
    var svgHost = el("div");
    var overlay = d.createElementNS("http://www.w3.org/2000/svg", "svg");
    var tip = el("div", "ui-chart-tip");
    var readout = el("p", "ui-chart-readout");
    area.setAttribute("role", "application");
    area.setAttribute("tabindex", "0");
    area.setAttribute("aria-label", text.plot);
    area.setAttribute("aria-describedby", id + "-readout");
    overlay.setAttribute("class", "ui-chart-overlay");
    overlay.setAttribute("aria-hidden", "true");
    overlay.setAttribute("focusable", "false");
    tip.setAttribute("aria-hidden", "true");
    tip.hidden = true;
    readout.id = id + "-readout";
    readout.setAttribute("role", "status");
    readout.setAttribute("aria-live", "polite");
    area.appendChild(svgHost);
    area.appendChild(overlay);
    area.appendChild(tip);
    plot.textContent = "";
    plot.appendChild(area);
    plot.parentNode.insertBefore(tools, plot);
    plot.parentNode.insertBefore(readout, plot.nextSibling);
    host.setAttribute("data-ready", "");

    var zoomIn = button(text.zoomIn, function () {
      zoomBy(0.5);
    });
    var zoomOut = button(text.zoomOut, function () {
      zoomBy(2);
    });
    zoomIn.setAttribute("aria-keyshortcuts", "+");
    zoomOut.setAttribute("aria-keyshortcuts", "-");

    function button(label, onClick) {
      var b = el("button", "ui-chart__btn", label);
      b.type = "button";
      b.addEventListener("click", onClick);
      return b;
    }

    function buildTools() {
      tools.textContent = "";
      /* One series needs no toggle: hiding it would only empty the chart. */
      (result.legend.length > 1 ? result.legend : []).forEach(function (item) {
        var b = el("button", "ui-chart__btn");
        var swatch = el("span", "ui-chart-swatch");
        swatch.style.background = item.colour;
        swatch.setAttribute("aria-hidden", "true");
        b.type = "button";
        b.setAttribute("aria-pressed", String(!item.hidden));
        b.appendChild(swatch);
        b.appendChild(el("span", "ui-chart-name", item.series));
        b.addEventListener("click", function () {
          var at = hidden.indexOf(item.series);
          if (at < 0) hidden.push(item.series);
          else hidden.splice(at, 1);
          active = null;
          draw(true);
        });
        tools.appendChild(b);
      });
      if (timeAxis) {
        tools.appendChild(zoomIn);
        tools.appendChild(zoomOut);
      }
    }

    function draw(rebuildTools) {
      var width = Math.floor(plot.clientWidth);
      if (width <= 0) return;
      var options = { width: width, height: height, hidden: hidden, legend: "none", idPrefix: id, colours: "class", interactive: true };
      band = null;
      if (xRange) options.xRange = xRange;
      result = renderChart(spec, rows, options);
      var drawn = new w.DOMParser().parseFromString(result.svg, "image/svg+xml");
      svgHost.replaceChildren(d.importNode(drawn.documentElement, true));
      bySeries = new Map();
      result.points.forEach(function (p) {
        if (!bySeries.has(p.series)) bySeries.set(p.series, []);
        bySeries.get(p.series).push(p);
      });
      if (rebuildTools || !tools.firstChild) buildTools();
      zoomOut.disabled = !xRange;
      markRanges();
      overlay.setAttribute("width", String(width));
      overlay.setAttribute("height", String(height));
      mark();
    }

    function current() {
      if (!active || !bySeries.has(active.series)) return undefined;
      return bySeries.get(active.series)[active.i];
    }

    /** Time-range buttons (`<button data-range="30|all">` in the figure): the last N days of the data, or all of it. */
    function markRanges() {
      var whole = result.xDomain;
      rangeButtons.forEach(function (b) {
        var days = Number(b.getAttribute("data-range"));
        var on = b.getAttribute("data-range") === "all";
        if (xRange) on = days > 0 && !!whole && Math.abs(xRange[1] - whole[1]) < 1 && Math.abs(xRange[1] - xRange[0] - days * DAY) < 1000;
        b.setAttribute("aria-pressed", String(on));
      });
    }

    function rangeTo(value) {
      var whole = result.xDomain;
      if (!whole || !timeAxis) return;
      var days = Number(value);
      if (days > 0) setRange(whole[1] - days * DAY, whole[1]);
      else setRange(whole[0], whole[1]);
    }

    /** The visible point under the pointer: the nearest bar by x for bars (a wide target), else the nearest mark. */
    function pick(x, y) {
      if (!spec.kind || spec.kind.indexOf("bar") < 0) return nearest(x, y);
      var best = null;
      var gap = Math.max(12, result.plot.width / (2 * Math.max(result.points.length, 1)));
      bySeries.forEach(function (list, series) {
        list.forEach(function (p, i) {
          var dx = Math.abs(p.px - x);
          if (dx <= gap && y >= p.py - 4 && (!best || dx < best.dx)) best = { series: series, i: i, dx: dx };
        });
      });
      return best;
    }

    function selectedPoint() {
      if (!selected || !bySeries.has(selected.series)) return undefined;
      return bySeries.get(selected.series).filter(function (p) {
        return p.row === selected.row;
      })[0];
    }

    /** List the items of the `data-list` target whose `data-period` starts with the chosen x value; the same bar again clears it. */
    function select(p) {
      var again = selected && p && selected.series === p.series && selected.row === p.row;
      selected = p && !again ? { series: p.series, row: p.row } : null;
      var key = selected ? String(rows[selected.row][spec.x.field]) : "";
      var target = host.getAttribute("data-list") ? d.querySelector(host.getAttribute("data-list")) : null;
      var shown = 0;
      if (target) {
        Array.prototype.forEach.call(target.querySelectorAll("[data-period]"), function (item) {
          var match = !selected || (item.getAttribute("data-period") || "").indexOf(key) === 0;
          item.hidden = !match;
          if (match) shown++;
        });
      }
      host.dispatchEvent(new w.CustomEvent("ui-chart-select", { bubbles: true, detail: { period: key, row: selected ? rows[selected.row] : null, shown: shown } }));
      mark();
    }

    /** The focus ring, the zoom selection, the tooltip and the readout for the current state. */
    function mark() {
      var p = current();
      var parts = "";
      var s = selectedPoint();
      if (s) parts += '<circle cx="' + s.px + '" cy="' + s.py + '" r="6" fill="currentColor" fill-opacity="0.3" stroke="currentColor" stroke-width="2"/>';
      if (p) parts += '<circle cx="' + p.px + '" cy="' + p.py + '" r="9" fill="none" stroke="currentColor" stroke-width="2"/>';
      if (drag) {
        var x = Math.min(drag.from, drag.to);
        parts +=
          '<rect x="' + x + '" y="' + result.plot.top + '" width="' + Math.abs(drag.to - drag.from) + '" height="' + result.plot.height +
          '" fill="currentColor" fill-opacity="0.15" stroke="currentColor" stroke-dasharray="4 2"/>';
      }
      overlay.replaceChildren.apply(overlay, svgNodes('<svg xmlns="http://www.w3.org/2000/svg">' + parts + "</svg>"));
      var shown = p || band;
      tip.hidden = !shown;
      readout.textContent = p ? p.label : "";
      if (shown) {
        tip.textContent = shown.label;
        var at = placeTip(shown, { width: tip.offsetWidth, height: tip.offsetHeight }, { width: area.clientWidth, height: area.clientHeight });
        tip.style.left = at.left + "px";
        tip.style.top = at.top + "px";
      }
    }

    function xAt(pixel) {
      var shown = result.xShown;
      if (!shown) return 0;
      return shown[0] + ((pixel - result.plot.left) / result.plot.width) * (shown[1] - shown[0]);
    }

    function setRange(lo, hi) {
      var whole = result.xDomain;
      if (!whole) return;
      var minSpan = Math.max((whole[1] - whole[0]) / 200, 1);
      var a = lo;
      var b = hi;
      if (b - a < minSpan) {
        var mid = (a + b) / 2;
        a = mid - minSpan / 2;
        b = mid + minSpan / 2;
      }
      if (a <= whole[0] && b >= whole[1]) xRange = null;
      else {
        var span = b - a;
        if (a < whole[0]) {
          a = whole[0];
          b = a + span;
        }
        if (b > whole[1]) {
          b = whole[1];
          a = b - span;
        }
        xRange = [a, b];
      }
      draw(false);
    }

    function zoomBy(factor) {
      var shown = result.xShown;
      if (!shown || !timeAxis) return;
      var p = current();
      var centre = p ? xAt(p.px) : (shown[0] + shown[1]) / 2;
      var half = ((shown[1] - shown[0]) / 2) * factor;
      setRange(centre - half, centre + half);
    }

    function pan(direction) {
      if (!xRange) return;
      var move = (xRange[1] - xRange[0]) * 0.25 * direction;
      setRange(xRange[0] + move, xRange[1] + move);
    }

    function step(dx, dy) {
      var names = Array.from(bySeries.keys());
      if (!names.length) return;
      if (!active) {
        active = { series: names[0], i: 0 };
      } else if (dy !== 0) {
        var from = bySeries.get(active.series)[active.i];
        var next = names[(names.indexOf(active.series) + dy + names.length) % names.length];
        var list = bySeries.get(next);
        var best = 0;
        list.forEach(function (p, i) {
          if (from && Math.abs(p.px - from.px) < Math.abs(list[best].px - from.px)) best = i;
        });
        active = { series: next, i: best };
      } else {
        var len = bySeries.get(active.series).length;
        active = { series: active.series, i: Math.min(Math.max(active.i + dx, 0), len - 1) };
      }
      mark();
    }

    /** Run the chart key `k`; false when it is not one of ours, so the browser keeps it. */
    function handleKey(k, shift) {
      var dir = NAV[k];
      if (dir) {
        if (!shift || dir[1] !== 0) step(dir[0], dir[1]);
        else if (xRange) pan(dir[0]);
        else return false;
        return true;
      }
      if (k === "Home" || k === "End") {
        var series = active ? active.series : Array.from(bySeries.keys())[0];
        if (!series) return true;
        active = { series: series, i: k === "End" ? bySeries.get(series).length - 1 : 0 };
        mark();
      } else if (k === "Escape") {
        active = null;
        mark();
      } else if (k === "Enter" || k === " ") {
        if (!active) return false;
        select(current());
      } else if (timeAxis && (k === "+" || k === "=")) zoomBy(0.5);
      else if (timeAxis && k === "-") zoomBy(2);
      else return false;
      return true;
    }

    function nearest(x, y) {
      var found = null;
      var bestD = 24 * 24;
      bySeries.forEach(function (list, series) {
        list.forEach(function (p, i) {
          var dist = (p.px - x) * (p.px - x) + (p.py - y) * (p.py - y);
          if (dist <= bestD) {
            bestD = dist;
            found = { series: series, i: i };
          }
        });
      });
      return found;
    }

    function local(event) {
      var box = area.getBoundingClientRect();
      return { x: event.clientX - box.left, y: event.clientY - box.top };
    }

    area.addEventListener("keydown", function (event) {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      band = null;
      if (handleKey(event.key, event.shiftKey)) event.preventDefault();
    });
    area.addEventListener("pointermove", function (event) {
      hovered = true;
      var at = local(event);
      if (drag) drag.to = at.x;
      else {
        active = pick(at.x, at.y);
        var word = !active && event.target.getAttribute("data-word");
        band = word ? { px: at.x, py: at.y, label: word } : null;
      }
      mark();
    });
    area.addEventListener("pointerleave", function () {
      hovered = false;
      if (band) {
        band = null;
        mark();
      }
      if (!drag && d.activeElement !== area) {
        active = null;
        mark();
      }
    });
    area.addEventListener("blur", function () {
      if (!hovered) {
        active = null;
        mark();
      }
    });
    area.addEventListener("pointerdown", function (event) {
      if (!timeAxis || event.button !== 0 || event.pointerType === "touch") return;
      var x = local(event).x;
      drag = { from: x, to: x };
      area.setPointerCapture(event.pointerId);
    });
    function release() {
      var span = drag;
      drag = null;
      if (!span || Math.abs(span.to - span.from) < 8) return mark();
      dragged = true;
      setRange(xAt(Math.min(span.from, span.to)), xAt(Math.max(span.from, span.to)));
    }
    area.addEventListener("pointerup", release);
    area.addEventListener("pointercancel", release);
    /* A click or a tap shows the value of the mark under it and selects it (the `data-list` items of its period). */
    area.addEventListener("click", function (event) {
      if (dragged) {
        dragged = false;
        return;
      }
      var at = local(event);
      var hit = pick(at.x, at.y);
      if (!hit) return;
      active = hit;
      select(bySeries.get(hit.series)[hit.i]);
    });
    rangeButtons.forEach(function (b) {
      if (!timeAxis) b.hidden = true;
      b.addEventListener("click", function () {
        rangeTo(b.getAttribute("data-range"));
      });
    });

    var lastWidth = 0;
    draw(true);
    if (w.ResizeObserver) {
      new w.ResizeObserver(function () {
        var width = Math.floor(plot.clientWidth);
        if (width === lastWidth) return;
        lastWidth = width;
        draw(false);
      }).observe(plot);
    }
  }

  w.customElements.define(
    "ui-chart",
    class extends HTMLElement {
      connectedCallback() {
        if (!this.hasAttribute("data-ready")) enhance(this);
      }
    },
  );
})(window, document);
