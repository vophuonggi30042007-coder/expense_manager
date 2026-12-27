// Màn hình của bản web. Mọi tính toán do các file Python trong dự án làm.
import { CATEGORY, SIGN } from "./art.js?v=14";
import { readReceipt } from "./receipt.js?v=14";

const VERSION = "314.0.8";
const SOURCES = [
  `https://cdn.jsdelivr.net/npm/pyodide@${VERSION}/`,
  `https://unpkg.com/pyodide@${VERSION}/`,
];
const MODULES = [
  "ai_assistant", "auth", "budget", "category_ai", "chat_ai",
  "chat_answers", "chat_parse", "database", "export", "goals",
  "i18n", "receipt", "recurring", "search_index", "seed_data",
  "sorting_search", "stats",
  "transactions", "ui/__init__", "ui/forms",
];
const LANGUAGES = ["vi", "en", "zh_TW"];
// Mỗi danh mục chi giữ một màu ở mọi trang, theo thứ tự danh mục.
const COLORS = ["#5b45d6", "#17845a", "#eba41c", "#e2595c", "#2b8fd6",
  "#8a90a0", "#c25aa6", "#1f7f86"];
const OTHER_COLOR = "#7a6f8a";
const BEFORE_COLOR = "#cbc4f3";
const NOW_COLOR = "#5b45d6";
const INCOME_COLOR = "#17845a";
const PAGE_ROWS = 50;
const PAGES = {
  "menu.home": [showHome, SIGN.home],
  "menu.transactions": [showTransactions, SIGN.list],
  "menu.statistics": [showStats, SIGN.chart],
  "menu.budget": [showBudget, SIGN.budget],
  "menu.assistant": [showAssistant, SIGN.chat],
  "menu.settings": [showSettings, SIGN.person],
};
const SORTS = [["date", true], ["date", false], ["amount", true],
  ["amount", false]];
const LOCALES = { zh_TW: "zh-TW", en: "en", vi: "vi" };
// Chữ chỉ có ở bản web; phần còn lại lấy từ locales/ của ứng dụng.
const WEB_TEXT = {
  zh_TW: {
    unsaved: "無法儲存資料，重新整理後會消失。",
    failed: "無法啟動，請檢查網路後重新整理。",
    today: "今天", yesterday: "昨天", more: "顯示更多", account: "帳號",
    sort: "排序", sorts: ["最新", "最舊", "金額最高", "金額最低"],
    demo: "先看示範資料",
    demoName: "示範帳號",
    or: "或", wait: "請稍等…",
    hint: "帳號和資料只存在這個瀏覽器裡。換裝置看不到，忘記密碼也無法找回。",
    than: "比上個月", last: "上個月", all: "查看全部", total: "總支出",
  },
  en: {
    unsaved: "Your data could not be saved and will be lost on reload.",
    failed: "Could not start. Check your connection and reload.",
    today: "Today", yesterday: "Yesterday", more: "Show more",
    account: "Account", sort: "Sort",
    sorts: ["Newest", "Oldest", "Highest amount", "Lowest amount"],
    demo: "Back to the demo data", demoName: "Demo account", or: "or",
    wait: "Please wait…",
    hint: "Your account and data stay in this browser only. They do not "
      + "follow you to other devices, and a lost password cannot be recovered.",
    than: "vs last month", last: "Last month", all: "View all",
    total: "Total",
  },
  vi: {
    unsaved: "Không lưu được dữ liệu, tải lại trang sẽ mất.",
    failed: "Không khởi động được. Kiểm tra mạng rồi tải lại trang.",
    today: "Hôm nay", yesterday: "Hôm qua", more: "Xem thêm",
    account: "Tài khoản", sort: "Sắp xếp",
    sorts: ["Mới nhất", "Cũ nhất", "Số tiền cao nhất", "Số tiền thấp nhất"],
    demo: "Quay lại dữ liệu mẫu", demoName: "Tài khoản mẫu", or: "hoặc",
    wait: "Chờ một chút…",
    hint: "Tài khoản và dữ liệu chỉ nằm trong trình duyệt này. Đổi máy sẽ "
      + "không thấy, quên mật khẩu thì không lấy lại được.",
    than: "so với tháng trước", last: "Tháng trước", all: "Xem tất cả",
    total: "Tổng chi",
  },
};

const $ = (id) => document.getElementById(id);
const page = $("page");
const dialog = $("dialog");
const menu = Object.keys(PAGES).slice(0, 5);
const texts = {};
const state = {
  language: "zh_TW", page: "menu.home", query: "", category: null,
  month: null, from: "", to: "", sort: 0, filtering: false,
  statsMonth: null, year: null, budgetMonth: null, plan: "budget",
  allAlerts: false,
  user: null, demo: true, signingIn: false, registering: false,
};
const CLEAN_STATE = { ...state };
let python;

function call(name, ...values) {
  let answer;
  try {
    answer = python(name, JSON.stringify(values));
  } catch (error) {
    // Báo ra màn hình, không để nút bấm im lặng.
    showProblem(t("error.unexpected"));
    throw error;
  }
  const { result, changed } = JSON.parse(answer);
  if (changed) saveAccounts();
  return result;
}

function t(key, values = {}) {
  const text = texts[state.language]?.[key] ?? texts.en?.[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (all, name) => values[name] ?? all);
}

// Tạo phần tử; chữ luôn đi qua textContent nên ghi chú không thành mã HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "style") node.style.cssText = value;
    else if (name in node && name !== "list") node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.filter((child) => child != null));
  return node;
}

function svg(tag, props, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(props)) {
    node.setAttribute(name, value);
  }
  node.append(...children);
  return node;
}

const glyph = (path, size = 22) => svg("svg", {
  viewBox: "0 0 24 24", width: size, height: size, fill: "none",
  stroke: "currentColor", "stroke-width": 1.8, "stroke-linecap": "round",
  "stroke-linejoin": "round", "aria-hidden": "true",
}, svg("path", { d: path }));

// item có key, color và type của danh mục.
const icon = (item) => el("span", {
  className: "icon",
  style: `--c:${item.type === "income" ? INCOME_COLOR
    : COLORS[item.color] ?? OTHER_COLOR}`,
}, glyph(CATEGORY[item.key] ?? CATEGORY.custom, 20));

const web = (name) => WEB_TEXT[state.language][name];

// Tiếng Trung dùng dấu câu toàn chiều rộng.
const inBrackets = (text, extra) => state.language === "zh_TW"
  ? `${text}（${extra}）` : `${text} (${extra})`;

const go = (key) => {
  state.page = key;
  $("toast").replaceChildren();
  render();
  scrollTo(0, 0);
};

const button = (text, onclick, style = "") =>
  el("button", { type: "button", className: `button ${style}`, onclick }, text);

const iconButton = (path, label, onclick, style = "") => el("button", {
  type: "button", className: `icon-button ${style}`, onclick, title: label,
  "aria-label": label,
}, glyph(path));

function select(options, value, onchange) {
  const node = el("select", { onchange: () => onchange?.(node.value) });
  for (const [key, label] of options) {
    node.append(el("option", { value: key ?? "" }, label));
  }
  node.value = value ?? "";
  return node;
}

const field = (label, input, style = "") =>
  el("label", { className: `field ${style}` }, el("span", {}, label), input);

// Nhóm nút chọn một, như chi / thu hoặc các phần của trang ngân sách.
function segments(name, options, value, onpick) {
  return el("div", { className: "segments", role: "radiogroup" },
    ...options.map(([key, label]) => el("label", {},
      el("input", {
        type: "radio", name, value: key, checked: key === value,
        onchange: () => onpick(key),
      }), el("span", {}, label))));
}

// Đầu trang; điện thoại không có thanh bên nên có thêm nút cài đặt.
const title = (text, ...actions) => el("header", { className: "top" },
  el("h2", {}, text), ...actions,
  state.page === "menu.settings" ? null
    : iconButton(SIGN.person, t("menu.settings"),
      () => go("menu.settings"), "small-only"));

const section = (heading, ...children) =>
  el("section", { className: "part" },
    el("div", { className: "heading" }, el("h3", {}, heading)), ...children);

function toast(text) {
  const node = el("p", {}, text);
  $("toast").replaceChildren(node);
  setTimeout(() => node.remove(), 2800);
}

function finish(message) {
  dialog.close();
  render();
  toast(t(message));
}

// Hộp thoại có form; action trả {error} hoặc {message}.
function sheet(heading, content, action, options = {}) {
  const message = el("p", { className: "message red", role: "alert" });
  const { submit = t("common.save"), danger = false, remove } = options;
  dialog.replaceChildren(el("form", {
    onsubmit: (event) => {
      event.preventDefault();
      const result = action();
      if (result.error) message.textContent = t(result.error);
      else finish(result.message);
    },
  }, el("h3", {}, heading), ...content, message,
    el("div", { className: "dialog-buttons" },
      remove ? el("button", {
        type: "button", className: "link danger", onclick: remove[1],
      }, remove[0]) : null,
      button(t("common.cancel"), () => dialog.close()),
      el("button", {
        className: `button ${danger ? "delete" : "primary"}`,
      }, submit))));
  if (!dialog.open) dialog.showModal();
}

const isoDay = (date) => date.toLocaleDateString("en-CA");

function dayName(day) {
  const now = new Date();
  if (day === isoDay(now)) return web("today");
  now.setDate(now.getDate() - 1);
  if (day === isoDay(now)) return web("yesterday");
  const date = new Date(`${day}T12:00`);
  return date.toLocaleDateString(LOCALES[state.language], {
    month: "long", day: "numeric", weekday: "short",
    ...(date.getFullYear() === new Date().getFullYear()
      ? {} : { year: "numeric" }),
  }).replace("日週", "日 週");
}

function monthName(month) {
  const name = new Date(`${month}-15T12:00`).toLocaleDateString(
    LOCALES[state.language], { year: "numeric", month: "long" });
  return name[0].toUpperCase() + name.slice(1);
}

const monthOptions = (months) => months.map((m) => [m, monthName(m)]);

function entry(row, showDate) {
  const details = [row.note ? row.category : "",
    showDate ? dayName(row.day) : ""];
  return el("button", {
    type: "button", className: "row", onclick: () => openForm(row.id),
  }, icon(row), el("span", { className: "text" },
    el("b", {}, row.note || row.category),
    el("small", {}, details.filter(Boolean)
      .join(state.language === "zh_TW" ? "，" : ", "))),
  el("span", { className: `num ${row.type === "income" ? "green" : ""}` },
    `${row.type === "income" ? "+" : "-"}${row.amount}`));
}

// Gom theo từng ngày, hoặc liệt kê thẳng và ghi ngày ở mỗi dòng.
function entries({ rows, days }, grouped) {
  if (!grouped) {
    return el("div", { className: "day" },
      ...rows.map((row) => entry(row, true)));
  }
  const groups = new Map();
  for (const row of rows) {
    if (!groups.has(row.day)) groups.set(row.day, []);
    groups.get(row.day).push(entry(row));
  }
  return el("div", {}, ...[...groups].map(([day, items]) =>
    el("section", { className: "day" }, el("h4", {},
      el("span", {}, dayName(day)),
      items.length > 1
        ? el("span", { className: "num" }, days[day]) : ""), ...items)));
}

function change(value, goodWhenUp) {
  if (value === null) return el("small", {}, "–");
  const good = value > 0 === goodWhenUp;
  return el("small", {}, el("span", {
    className: value === 0 ? "" : good ? "green" : "red",
  }, `${value < 0 ? "▼" : "▲"} ${Math.abs(value)}%`), ` ${web("than")}`);
}

// Trang chính chỉ có số liệu cơ bản, chi tiết nằm ở từng mục riêng.
function showHome() {
  const data = call("home");
  const amount = (name, value, note) => el("div", {},
    el("span", {}, t(`common.${name}`)), el("b", {}, value), note);
  page.append(title("Hello! 👋"),
    el("section", { className: "summary" },
      el("span", {}, inBrackets(t("common.balance"),
        monthName(data.month))),
      el("strong", { className: data.negative ? "red" : "" }, data.balance),
      el("small", {}, `${web("last")} ${data.balanceBefore}`),
      el("div", {},
        amount("income", data.income, change(data.incomeChange, true)),
        amount("expense", data.expense, change(data.expenseChange, false)))),
    el("div", { className: "heading" }, el("h3", {}, t("home.recent")),
      el("button", {
        type: "button", className: "link",
        onclick: () => go("menu.transactions"),
      }, web("all"))),
    data.rows.length ? entries(data, false) : el("p", { className: "empty" },
      t("tx.list_empty")));
}

function showTransactions() {
  const { categories, months } = call("filters");
  const list = el("div");
  let limit = PAGE_ROWS;
  const active = () => [state.category, state.month,
    state.from || state.to, state.sort].filter(Boolean).length;
  const toggle = button("", () => {
    state.filtering = !state.filtering;
    refresh();
  });
  const refresh = () => {
    const [key, reverse] = SORTS[state.sort];
    const data = call("search", state.query, state.category, state.month,
      state.from, state.to, key, reverse);
    const count = active();
    toggle.replaceChildren(glyph(SIGN.filter, 18), t("common.filter"),
      count ? el("i", {}, count) : "");
    toggle.setAttribute("aria-expanded", state.filtering);
    filters.hidden = !state.filtering;
    list.replaceChildren(
      el("p", { className: "result" }, data.result,
        data.steps ? el("small", {}, data.steps) : ""),
      entries({ ...data, rows: data.rows.slice(0, limit) }, key === "date"),
      data.rows.length > limit ? button(web("more"), () => {
        limit += PAGE_ROWS;
        refresh();
      }, "wide") : "");
  };
  const query = el("input", {
    type: "search", value: state.query,
    placeholder: t("tx.search_placeholder"),
    "aria-label": t("tx.search_placeholder"),
    oninput: () => { state.query = query.value; refresh(); },
  });
  const [from, to] = ["from", "to"].map((side) => el("input", {
    type: "date", value: state[side],
    onchange: (event) => {
      // Lọc theo tháng hoặc theo khoảng ngày, không dùng cả hai.
      state[side] = event.target.value;
      state.month = null;
      month.value = "";
      refresh();
    },
  }));
  const month = select(
    [[null, t("common.all")], ...monthOptions(months)],
    state.month, (value) => {
      state.month = value || null;
      state.from = state.to = from.value = to.value = "";
      refresh();
    });
  const filters = el("div", { className: "filters" },
    field(t("common.category"), select(
      [[null, t("common.all")], ...categories.map((c) => [c.id, c.label])],
      state.category, (value) => {
        state.category = value ? Number(value) : null;
        refresh();
      })),
    field(t("common.month"), month),
    field(web("sort"), select(web("sorts").map((name, index) => [index, name]),
      state.sort, (value) => { state.sort = Number(value); refresh(); })),
    field(t("tx.from"), from), field(t("tx.to"), to));
  page.append(title(t("menu.transactions")),
    el("div", { className: "search" },
      el("label", {}, glyph(SIGN.search, 18), query), toggle),
    filters, list);
  refresh();
}

// preset là kết quả đọc hóa đơn, điền sẵn để người dùng kiểm tra.
function openForm(id, preset = null) {
  const old = id === null ? null : call("transaction", id);
  const { categories, today } = call("filters");
  let chosen = old !== null || Boolean(preset?.category);
  let type = old?.type ?? "expense";
  let category = old?.category_id ?? preset?.category?.id;
  const message = el("p", { className: "message", role: "status" });
  const choices = el("div", { className: "choices", role: "radiogroup" });
  const types = el("div");
  const fill = () => {
    const options = categories.filter((c) => c.type === type);
    if (!options.some((c) => c.id === category)) category = options[0].id;
    types.replaceChildren(segments("type", ["expense", "income"].map(
      (name) => [name, t(`common.${name}`)]), type, (value) => {
      type = value;
      chosen = true;
      message.textContent = "";
      fill();
    }));
    choices.replaceChildren(...options.map((c) => el("label", {},
      el("input", {
        type: "radio", name: "category", value: c.id,
        checked: c.id === category,
        onchange: () => {
          category = c.id;
          chosen = true;
          message.textContent = "";
        },
      }), icon(c), el("span", {}, c.label))));
  };
  const note = el("input", {
    value: old?.note ?? preset?.note ?? "",
    oninput: () => {
      if (chosen) return;
      const guess = call("suggest", note.value);
      message.className = "message green";
      message.textContent = guess
        ? t("tx.ai_category", { category: guess.label }) : "";
      if (guess) { type = guess.type; category = guess.id; fill(); }
    },
  });
  const amount = el("input", {
    inputMode: "decimal", placeholder: "0", autocomplete: "off",
    value: old?.amount ?? preset?.amount ?? "",
  });
  const day = el("input",
    { type: "date", value: old?.date ?? preset?.date ?? today });
  fill();
  if (preset) {
    const ok = preset.amount && preset.sure;
    message.className = `message ${ok ? "green" : "amber"}`;
    message.textContent = t(ok ? `receipt.from_${preset.source}`
      : preset.amount ? "receipt.unsure" : "receipt.not_found");
  }
  dialog.replaceChildren(el("form", {
    onsubmit: (event) => {
      event.preventDefault();
      const result = call("save", id, {
        note: note.value, type, category_id: category,
        amount: amount.value, date: day.value,
      });
      if (result.error) {
        message.className = "message red";
        message.textContent = t(result.error);
        return;
      }
      finish(result.message);
    },
  },
    el("div", { className: "heading" },
      el("h3", {}, t(old ? "tx.edit_title" : "tx.add_title")),
      old ? "" : el("button", {
        type: "button", className: "button small", onclick: scanReceipt,
      }, glyph(SIGN.camera, 18), t("receipt.scan"))),
    types, field(t("common.amount"), amount, "amount"),
    field(t("common.note"), note), choices,
    field(t("common.date"), day), message,
    el("div", { className: "dialog-buttons" },
      old ? el("button", {
        type: "button", className: "link danger",
        onclick: () => confirmDelete(id, note.value || amount.value),
      }, t("common.delete")) : null,
      button(t("common.cancel"), () => dialog.close()),
      el("button", { className: "button primary" }, t("common.save")))));
  if (!dialog.open) dialog.showModal();
  amount.focus();
}

function confirmDelete(id, name) {
  sheet(t("tx.delete_confirm"), [el("p", {}, name)], () => {
    call("remove", id);
    return { message: "tx.deleted" };
  }, { submit: t("common.delete"), danger: true });
}

// Đo ngay trong trình duyệt để thấy O(n) và O(log n) khác nhau thế nào.
async function showSpeed() {
  const body = el("tbody");
  const status = el("p", { className: "muted", role: "status" },
    t("speed.running"));
  const cell = (steps, time) => el("td", {},
    el("b", {}, t("speed.steps", { count: steps })), el("br"), `${time} ms`);
  dialog.replaceChildren(el("div", { className: "speed" },
    el("h3", {}, t("speed.title")),
    el("p", { className: "muted" }, t("speed.about")),
    el("table", {}, el("thead", {}, el("tr", {},
      el("th", {}, t("speed.size")),
      el("th", {}, t("speed.sort"), el("br"), "O(n log n)"),
      el("th", {}, t("speed.linear"), el("br"), "O(n)"),
      el("th", {}, t("speed.binary"), el("br"), "O(log n)"),
      el("th", {}, t("speed.faster")))), body), status,
    el("div", { className: "dialog-buttons" },
      button(t("common.close"), () => dialog.close()))));
  dialog.showModal();
  for (const size of [1000, 10000, 100000]) {
    await new Promise((done) => setTimeout(done, 60));
    if (!body.isConnected || !dialog.open) return;
    const row = call("speed_test", size);
    body.append(el("tr", {}, el("td", {}, row.size),
      el("td", {}, `${row.sort} ms`), cell(row.linearSteps, row.linear),
      cell(row.binarySteps, row.binary),
      el("td", {}, el("b", { className: "green" }, `${row.times}×`))));
  }
  status.remove();
}

function scanReceipt() {
  const input = el("input", { type: "file", accept: "image/*" });
  input.addEventListener("change", async () => {
    const [file] = input.files;
    if (!file) return;
    let cancelled = false;
    const show = (...content) => dialog.replaceChildren(
      el("div", { className: "reading" }, ...content,
        button(t("common.cancel"), () => dialog.close())));
    show(el("div", { className: "spinner" }), el("p", {},
      t("receipt.reading")));
    if (!dialog.open) dialog.showModal();
    dialog.addEventListener("close", () => { cancelled = true; },
      { once: true });
    try {
      const found = await readReceipt(file,
        (codes, text) => call("scan", codes, text));
      if (cancelled) return;
      openForm(null, found);
    } catch (error) {
      console.error(error);
      if (!cancelled) {
        show(el("p", { className: "red", role: "alert" },
          t("receipt.failed")));
      }
    }
  });
  input.click();
}

function downloadCsv() {
  const file = new Blob([call("csv_text", null)], { type: "text/csv" });
  const url = URL.createObjectURL(file);
  el("a", { href: url, download: "expenses.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function donut(slices, total) {
  let angle = -Math.PI / 2;
  const point = (a, r) => `${100 + r * Math.cos(a)} ${100 + r * Math.sin(a)}`;
  const chart = svg("svg", {
    viewBox: "0 0 200 200", role: "img",
    "aria-label": slices.map((s) => `${s.label} ${s.percent}`).join(", "),
  });
  for (const slice of slices) {
    const color = COLORS[slice.color] ?? OTHER_COLOR;
    const end = angle + slice.share * 2 * Math.PI;
    const large = slice.share > 0.5 ? 1 : 0;
    const title = svg("title", {});
    title.textContent = `${slice.label}: ${slice.amount} (${slice.percent})`;
    chart.append(slice.share > 0.9999
      ? svg("circle", {
        cx: 100, cy: 100, r: 77, fill: "none", stroke: color,
        "stroke-width": 38,
      }, title)
      : svg("path", {
        d: `M${point(angle, 96)}A96 96 0 ${large} 1 ${point(end, 96)}L${
          point(end, 58)}A58 58 0 ${large} 0 ${point(angle, 58)}Z`,
        fill: color, stroke: "#ffffff", "stroke-width": 3,
        "stroke-linejoin": "round",
      }, title));
    angle = end;
  }
  return el("div", { className: "donut" }, chart,
    el("p", {}, web("total"), el("b", {}, total)));
}

function showStats() {
  const { months } = call("filters");
  const month = state.statsMonth ?? months[0];
  const data = call("stats", month);
  const { total } = data;
  const chip = (color) =>
    el("i", { className: "chip", style: `background:${color}` });
  // Tổng chi luôn dài nhất nên dùng chung thước đo cho mọi dòng.
  const top = Math.max(1, total.before, total.now);
  const line = (value, text, color) => el("div", { className: "line" },
    el("i", { style: `background:${color};width:${value / top * 72}%` }), text);
  const pair = (item, label, style = "") =>
    el("div", { className: `pair ${style}` }, el("span", {}, label),
      el("div", {}, line(item.before, item.beforeText, BEFORE_COLOR),
        line(item.now, item.nowText, NOW_COLOR)));
  const color = !total.before || total.now === total.before ? "muted"
    : total.now > total.before ? "red" : "green";
  const nothing = () => el("p", { className: "empty" }, t("chart.no_data"));
  const choose = select(monthOptions(months), month,
    (value) => { state.statsMonth = value; render(); });
  choose.setAttribute("aria-label", t("common.month"));
  page.append(title(t("menu.statistics"), choose),
    el("div", { className: "numbers" },
      ...["income", "expense", "balance"].map((name) => el("div", {},
        el("span", {}, t(`common.${name}`)),
        el("b", {
          className: data[name].startsWith("-") ? "red" : "",
        }, data[name])))),
    section(t("chart.pie_title", { month }),
      data.slices.length ? el("div", { className: "pie" },
        donut(data.slices, data.expense),
        el("div", { className: "legend" }, ...data.slices.map((slice) =>
          el("div", {}, chip(COLORS[slice.color] ?? OTHER_COLOR),
            el("span", {}, slice.label),
            el("span", { className: "num" }, slice.amount),
            el("span", { className: "num muted" }, slice.percent)))))
        : nothing()),
    section(t("chart.bar_title", { prev: data.previous, curr: month }),
      data.bars.length ? el("div", {},
        el("div", { className: "keys" },
          el("span", {}, chip(BEFORE_COLOR), data.previous),
          el("span", {}, chip(NOW_COLOR), month)),
        ...data.bars.map((b) => pair(b, b.label)),
        pair(total, web("total"), "total"),
        el("p", { className: color }, total.comparison))
        : nothing()),
    trendCard());
}

// Đường thu và chi của cả năm.
function trendCard() {
  const data = call("trend", state.year);
  const card = el("section", { className: "part trend" });
  const years = select(data.years.map((year) => [year, year]), data.year,
    (value) => { state.year = value; card.replaceWith(trendCard()); });
  years.setAttribute("aria-label", t("trend.year"));
  card.append(el("div", { className: "heading" },
    el("h3", {}, t("trend.title", { year: data.year })),
    data.years.length > 1 ? years : ""));
  if (!data.months.length) {
    card.append(el("p", { className: "empty" }, t("chart.no_data")));
    return card;
  }
  const chip = (color) =>
    el("i", { className: "chip", style: `background:${color}` });
  const readout = el("p", { className: "readout", role: "status" });
  const narrow = innerWidth < 760;
  const [width, height] = narrow ? [340, 230] : [720, 250];
  const [left, right, top, bottom] = [narrow ? 54 : 60, 20, 12, 28];
  const highest = Math.max(1,
    ...data.months.flatMap((m) => [m.income, m.expense]));
  const unit = 10 ** Math.floor(Math.log10(highest));
  const step = [0.5, 1, 2, 5].map((n) => n * unit)
    .find((n) => highest / n <= 4) ?? unit * 10;
  const limit = Math.ceil(highest / step) * step;
  const x = (index) => left + (data.months.length === 1 ? 0.5
    : index / (data.months.length - 1)) * (width - left - right);
  const y = (value) =>
    top + (1 - value / limit) * (height - top - bottom);
  const number = new Intl.NumberFormat(state.language === "vi" ? "vi" : "en",
    { notation: limit >= 1e6 ? "compact" : "standard" });
  const locale = LOCALES[state.language];
  const name = (month) => state.language === "vi"
    ? `T${Number(month.slice(5))}`
    : new Date(`${month}-15`).toLocaleDateString(locale, { month: "short" });
  const label = (text, attributes) => {
    const node = svg("text",
      { "font-size": 13, fill: "#6b6a76", ...attributes });
    node.textContent = text;
    return node;
  };
  const chart = svg("svg", {
    viewBox: `0 0 ${width} ${height}`, role: "img",
    "aria-label": data.months.map((m) =>
      `${m.month}: ${m.incomeText} / ${m.expenseText}`).join(", "),
  });
  for (let value = 0; value <= limit; value += step) {
    chart.append(svg("line", {
      x1: left, x2: width - right, y1: y(value), y2: y(value),
      stroke: value ? "#ecebf0" : "#c9c8d1",
    }), label(number.format(value),
      { x: left - 8, y: y(value) + 4, "text-anchor": "end" }));
  }
  const cursor = svg("line", {
    y1: top, y2: height - bottom, stroke: "#a3a2ad", "stroke-dasharray": "3 4",
  });
  chart.append(cursor);
  const dots = [["income", INCOME_COLOR], ["expense", NOW_COLOR]].map(
    ([kind, color]) => {
      chart.append(svg("polyline", {
        points: data.months.map((m, i) => `${x(i)},${y(m[kind])}`).join(" "),
        fill: "none", stroke: color, "stroke-width": 2.5,
        "stroke-linejoin": "round", "stroke-linecap": "round",
      }));
      return [kind, svg("circle",
        { r: 5, fill: color, stroke: "#ffffff", "stroke-width": 2 })];
    });
  chart.append(...dots.map(([, dot]) => dot));
  const pick = (index) => {
    const month = data.months[index];
    cursor.setAttribute("x1", x(index));
    cursor.setAttribute("x2", x(index));
    for (const [kind, dot] of dots) {
      dot.setAttribute("cx", x(index));
      dot.setAttribute("cy", y(month[kind]));
    }
    readout.replaceChildren(el("b", {}, month.month),
      el("span", {}, chip(INCOME_COLOR),
        `${t("common.income")} ${month.incomeText}`),
      el("span", {}, chip(NOW_COLOR),
        `${t("common.expense")} ${month.expenseText}`),
      el("span", {}, `${t("common.balance")} ${month.balanceText}`));
  };
  const gap = (width - left - right) / Math.max(1, data.months.length - 1);
  data.months.forEach((month, index) => {
    if (!narrow || data.months.length < 7 || index % 2) {
      chart.append(label(name(month.month),
        { x: x(index), y: height - 8, "text-anchor": "middle" }));
    }
    const area = svg("rect", {
      x: x(index) - gap / 2, y: 0, width: gap, height, fill: "transparent",
    });
    area.addEventListener("pointerenter", () => pick(index));
    area.addEventListener("click", () => pick(index));
    chart.append(area);
  });
  pick(data.months.length - 1);
  card.append(readout, chart);
  return card;
}

const TONES = {
  safe: "green", near: "amber", over: "red",
  on_track: "green", done: "green", behind: "amber", late: "red",
};

const progress = (percent, tone) => el("span", {
  className: `track ${tone}`,
}, el("i", { style: `width:${Math.min(percent, 100)}%` }));

function showBudget() {
  const tabs = {
    budget: ["menu.budget", budgetPart], goals: ["goal.title", goalsPart],
    recurring: ["recurring.title", recurringPart],
  };
  page.append(title(t("menu.budget")),
    segments("plan", Object.entries(tabs).map(([key, [name]]) =>
      [key, t(name)]), state.plan, (key) => { state.plan = key; render(); }),
    ...tabs[state.plan][1]());
}

function budgetPart() {
  const month = state.budgetMonth ?? call("home").month;
  const data = call("budgets", month);
  const edit = (item) => {
    const category = select(data.categories.map((c) => [c.id, c.label]),
      item?.category_id ?? data.categories[0].id);
    const limit = el("input",
      { inputMode: "decimal", value: item?.limit ?? "" });
    sheet(inBrackets(t("budget.set_limit"), monthName(month)), [
      field(t("common.category"), category), field(t("budget.limit"), limit),
    ], () => call("save_budget", Number(category.value), month, limit.value));
    limit.focus();
  };
  const choose = select(monthOptions(data.months), month,
    (value) => { state.budgetMonth = value; render(); });
  choose.setAttribute("aria-label", t("common.month"));
  return [
    el("div", { className: "tools" }, choose,
      button(t("budget.set_limit"), () => edit(null))),
    ...data.items.map((item) => el("button", {
      type: "button", className: "row tall", onclick: () => edit(item),
    }, icon(item), el("span", { className: "text" },
      el("b", {}, item.label),
      progress(item.percent, TONES[item.status]),
      el("small", {}, `${item.spent} / ${item.limit}`)),
    el("span", { className: "side-text" },
      el("b", { className: TONES[item.status] },
        t(`budget.status_${item.status}`)),
      el("small", {}, `${t("budget.remaining")} ${item.remaining}`)))),
    data.items.length ? "" : el("p", { className: "empty" },
      t("common.no_data")),
  ];
}

function goalsPart() {
  const { goals } = call("plans");
  const create = () => {
    const name = el("input", { maxLength: 60 });
    const target = el("input", { inputMode: "decimal" });
    const months = el("input", { inputMode: "numeric", maxLength: 3 });
    sheet(t("goal.title"), [field(t("goal.name"), name),
      field(t("goal.target"), target), field(t("goal.months"), months)],
    () => call("save_goal", name.value, target.value, months.value));
  };
  const open = (goal) => {
    const amount = el("input", { inputMode: "decimal", placeholder: "0" });
    sheet(goal.name, [el("p", { className: "muted" }, goal.saved),
      field(t("goal.deposit_amount"), amount, "amount")],
    () => call("add_deposit", goal.id, amount.value), {
      submit: t("goal.deposit"),
      remove: [t("common.delete"),
        () => finish(call("remove_goal", goal.id).message)],
    });
    amount.focus();
  };
  return [
    el("div", { className: "tools" }, button(t("common.add"), create)),
    ...goals.map((goal) => el("button", {
      type: "button", className: "row tall", onclick: () => open(goal),
    }, el("span", { className: "text" }, el("b", {}, goal.name),
      progress(goal.percent, TONES[goal.status]),
      el("small", {}, goal.saved), el("small", {}, goal.monthly)),
    el("span", { className: "side-text" },
      el("b", {}, `${goal.percent.toFixed(0)}%`),
      el("small", { className: TONES[goal.status] },
        t(`goal.status.${goal.status}`))))),
    goals.length ? "" : el("p", { className: "empty" }, t("goal.empty")),
  ];
}

function recurringPart() {
  const { categories, recurring } = call("plans");
  const create = () => {
    const note = el("input", { maxLength: 60 });
    const amount = el("input", { inputMode: "decimal" });
    const category = select(categories.map((c) => [c.id,
      `${t(`common.${c.type}`)}：${c.label}`]), categories[0].id);
    const day = select(
      Array.from({ length: 31 }, (_, i) => [i + 1, i + 1]), 1);
    note.addEventListener("input", () => {
      const guess = call("suggest", note.value);
      if (guess) category.value = guess.id;
    });
    sheet(t("recurring.title"), [field(t("common.note"), note),
      field(t("common.amount"), amount),
      field(t("common.category"), category), field(t("recurring.day"), day)],
    () => call("save_recurring", Number(category.value), amount.value,
      note.value, Number(day.value)));
  };
  const stop = (item) => sheet(item.label,
    [el("p", { className: "muted" }, item.when)],
    () => call("remove_recurring", item.id),
    { submit: t("recurring.stop"), danger: true });
  return [
    el("div", { className: "tools" }, button(t("common.add"), create)),
    ...recurring.map((item) => el("button", {
      type: "button", className: "row", onclick: () => stop(item),
    }, icon(item), el("span", { className: "text" }, el("b", {}, item.label),
      el("small", {}, item.when)),
    el("span", { className: `num ${item.type === "income" ? "green" : ""}` },
      `${item.type === "income" ? "+" : "-"}${item.amount}`))),
    recurring.length ? "" : el("p", { className: "empty" },
      t("recurring.empty")),
  ];
}

function showAssistant() {
  const data = call("assistant");
  const colors = { critical: "red", warning: "amber", info: "muted" };
  const send = (text) => {
    if (!text.trim()) return;
    call("chat", text.trim());
    render();
    if (matchMedia("(min-width: 761px)").matches) $("chat-input").focus();
  };
  const input = el("input", {
    id: "chat-input", autocomplete: "off",
    placeholder: t("chat.placeholder"), "aria-label": t("chat.placeholder"),
  });
  const bubble = (side, ...content) =>
    el("div", { className: `bubble ${side}` }, ...content);
  // Lời đầu tiên của trợ lý là các nhắc nhở của tháng này.
  const shown = state.allAlerts ? data.alerts : data.alerts.slice(0, 3);
  const opening = data.alerts.length
    ? bubble("bot", el("b", {}, t("assistant.alerts")), el("ul", {},
      ...shown.map((alert) => el("li", {
        className: colors[alert.severity],
      }, el("span", {}, alert.message)))),
    shown.length < data.alerts.length ? el("button", {
      type: "button", className: "link",
      onclick: () => { state.allAlerts = true; render(); },
    }, web("more")) : "")
    : bubble("bot", t("assistant.no_alerts"));
  const messages = data.messages.flatMap(({ question, answer }) =>
    [bubble("me", question), bubble("bot", answer)]);
  const log = el("div", { className: "log", role: "log" },
    opening, ...messages);
  page.append(title(t("menu.assistant")),
    el("div", { className: "chat" }, log,
      el("div", { className: "examples" },
        ...["add", "spent", "afford", "daily", "saving", "top"].map((name) => {
          const text = t(`assistant.example_${name}`);
          return button(text, () => send(text), "small");
        })),
      el("form", {
        onsubmit: (event) => { event.preventDefault(); send(input.value); },
      }, iconButton(SIGN.camera, t("receipt.scan"), scanReceipt), input,
        el("button", {
          className: "icon-button send", title: t("assistant.ask_button"),
          "aria-label": t("assistant.ask_button"),
        }, glyph(SIGN.send)))));
  // Kéo tới câu hỏi mới nhất để thấy cả câu hỏi lẫn câu trả lời.
  if (messages.length) {
    log.scrollTop = messages.at(-2).offsetTop - log.offsetTop - 12;
  }
}

function languageSelect() {
  const node = select(LANGUAGES.map((code) => [code, {
    zh_TW: "繁體中文", en: "English", vi: "Tiếng Việt",
  }[code]]).reverse(), state.language, changeLanguage);
  node.setAttribute("aria-label", t("common.language"));
  node.id = "language";
  return node;
}

function accountButton() {
  const node = button(state.demo
    ? `${t("auth.login")} / ${t("auth.register")}` : t("common.logout"),
  () => {
    if (!state.demo) enter(call("demo"));
    state.signingIn = true;
    render();
  }, "small");
  node.id = "account";
  return node;
}

const userName = () => state.demo ? web("demoName") : state.user;

function showSettings() {
  const line = (label, control) =>
    el("div", { className: "setting" }, el("span", {}, label), control);
  const link = (label, onclick) => el("button", {
    type: "button", className: "setting", onclick,
  }, el("span", {}, label), glyph(SIGN.next, 18));
  page.append(title(t("menu.settings")),
    line(`${web("account")}：${userName()}`, accountButton()),
    line(t("common.language"), languageSelect()),
    link(t("export.button"), downloadCsv),
    link(t("speed.title"), showSpeed),
    el("p", { className: "muted hint" }, web("hint")));
}

function renderShell() {
  document.documentElement.lang =
    { zh_TW: "zh-Hant", en: "en", vi: "vi" }[state.language];
  document.title = t("app.title");
  $("brand").textContent = t("app.title");
  $("menu").replaceChildren(...menu.map((key) => {
    const item = el("button", {
      type: "button", disabled: !python, onclick: () => go(key),
    }, glyph(PAGES[key][1]), el("span", {}, t(key)));
    if (key === state.page) item.setAttribute("aria-current", "page");
    return item;
  }));
  for (const id of ["add", "add-round"]) {
    $(id).replaceChildren(glyph(SIGN.plus, id === "add" ? 18 : 26),
      id === "add" ? t("tx.add_title") : "");
    $(id).setAttribute("aria-label", t("tx.add_title"));
    $(id).disabled = !python;
  }
}

function render() {
  renderShell();
  document.body.classList.toggle("signing-in", state.signingIn);
  document.body.dataset.page = state.page;
  const profile = el("button", {
    type: "button", className: "profile", onclick: () => go("menu.settings"),
  }, glyph(SIGN.person), el("span", {}, userName()));
  if (state.page === "menu.settings") {
    profile.setAttribute("aria-current", "page");
  }
  $("foot").replaceChildren(profile,
    ...(state.page === "menu.settings" ? [] : [accountButton()]));
  page.replaceChildren();
  if (state.signingIn) showLogin(); else PAGES[state.page][0]();
}

function changeLanguage(code) {
  state.language = code;
  if (python) { call("language", code); render(); } else renderShell();
}

// Nhớ người đang đăng nhập trong tab này, đóng tab là hết.
function remember(username) {
  try { sessionStorage.setItem("user", username); } catch { /* bị chặn */ }
}

function remembered() {
  try { return sessionStorage.getItem("user"); } catch { return null; }
}

function enter(session) {
  Object.assign(state, CLEAN_STATE, {
    user: session.username, demo: session.demo, language: session.language,
  });
  remember(session.demo ? "" : session.username);
  render();
  if (session.recorded) {
    toast(t("recurring.recorded", { count: session.recorded }));
  }
  scrollTo(0, 0);
}

function showLogin() {
  const creating = state.registering;
  const field = (name, type, autocomplete) => {
    const input = el("input", { type, autocomplete, maxLength: 60 });
    return [input, el("label", { className: "field" }, t(name), input)];
  };
  const [username, usernameRow] =
    field("auth.username", "text", "username");
  const [password, passwordRow] = field("auth.password", "password",
    creating ? "new-password" : "current-password");
  const [confirm, confirmRow] =
    field("auth.confirm_password", "password", "new-password");
  const message = el("p", { className: "red", role: "alert" });
  const submit = el("button", { className: "button primary" },
    t(creating ? "auth.register" : "auth.login"));
  page.append(el("div", { className: "login" },
    el("div", {},
      el("div", { className: "login-top" },
        document.querySelector(".logo svg").cloneNode(true),
        el("h2", {}, t("app.title"))),
      languageSelect(),
      el("form", {
        onsubmit: async (event) => {
          event.preventDefault();
          message.textContent = "";
          submit.disabled = true;
          submit.textContent = web("wait");
          // Băm mật khẩu mất khoảng một giây, để màn hình kịp vẽ lại trước.
          await new Promise((done) => setTimeout(done, 60));
          const session = creating
            ? call("sign_up", username.value, password.value, confirm.value)
            : call("sign_in", username.value, password.value);
          if (!session.error) { enter(session); return; }
          message.textContent = t(session.error);
          submit.disabled = false;
          submit.textContent = t(creating ? "auth.register" : "auth.login");
          password.focus();
        },
      }, usernameRow, passwordRow, creating ? confirmRow : "", message,
        submit),
      el("p", { className: "muted switch" },
        t(creating ? "auth.have_account" : "auth.no_account"), " ",
        el("button", {
          type: "button", className: "link",
          onclick: () => { state.registering = !creating; render(); },
        }, t(creating ? "auth.login" : "auth.register"))),
      el("p", { className: "or muted" }, web("or")),
      button(web("demo"), () => {
        state.signingIn = false;
        render();
      }, "wide"),
      el("p", { className: "muted hint" }, web("hint")))));
}

$("add").addEventListener("click", () => openForm(null));
$("add-round").addEventListener("click", () => openForm(null));
// Bấm ra ngoài hộp thoại là đóng, như các app thường gặp.
dialog.addEventListener("pointerdown", (event) => {
  const box = dialog.getBoundingClientRect();
  const outside = event.clientX < box.left || event.clientX > box.right
    || event.clientY < box.top || event.clientY > box.bottom;
  if (event.target === dialog && outside) dialog.close();
});

// Tài khoản riêng nằm trong một file SQLite, chép vào IndexedDB để giữ lại.
const FILE = "/app/accounts.db";
const tabs = new BroadcastChannel("expense_manager");
let disk;
let saving = Promise.resolve();

function request(action) {
  return new Promise((resolve, reject) => {
    action.onsuccess = () => resolve(action.result);
    action.onerror = () => reject(action.error);
  });
}

async function storage(mode, act) {
  const opening = indexedDB.open("expense_manager", 1);
  opening.onupgradeneeded = () => opening.result.createObjectStore("files");
  const database = await request(opening);
  try {
    const store = database.transaction("files", mode).objectStore("files");
    return await request(act(store));
  } finally { database.close(); }
}

function saveAccounts() {
  const bytes = disk.readFile(FILE);
  // Ghi lần lượt để bản cũ không đè lên bản mới.
  saving = saving
    .then(() => storage("readwrite", (store) => store.put(bytes, FILE)))
    .then(() => tabs.postMessage("saved"), (error) => {
      console.error(error);
      showProblem(web("unsaved"));
    });
}

function showProblem(text) {
  page.prepend(el("p", { className: "problem", role: "alert" }, text));
}

// Tab khác vừa lưu thì tải lại, tránh hai tab ghi đè dữ liệu của nhau.
tabs.addEventListener("message", () => location.reload());

async function download(path) {
  const response = await fetch(path, { cache: "no-cache" });
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.text();
}

async function loadRuntime() {
  let failure;
  for (const indexURL of window.PYODIDE_URL ? [window.PYODIDE_URL] : SOURCES) {
    try {
      const { loadPyodide } = await import(`${indexURL}pyodide.mjs`);
      return await loadPyodide({ indexURL });
    } catch (error) { failure = error; }
  }
  throw failure;
}

// Trình duyệt có thể còn giữ trang cũ, khi đó chuyển sang bản mới nhất.
async function openLatest() {
  const address = new URL(location.href);
  if (address.searchParams.has("fresh")) {
    address.searchParams.delete("fresh");
    history.replaceState(null, "", address);
    return false;
  }
  const latest = (await download("index.html")).match(/app\.js\?v=\d+/)?.[0];
  if (!latest || import.meta.url.endsWith(latest)) return false;
  address.searchParams.set("fresh", Date.now());
  location.replace(address);
  return true;
}

async function start() {
  if (await openLatest().catch(() => false)) return;
  const locales = Promise.all(LANGUAGES.map(async (code) => {
    const text = await download(`locales/${code}.json`);
    texts[code] = JSON.parse(text);
    return [`locales/${code}.json`, text];
  }));
  locales.then(renderShell, () => {});
  const modules = Promise.all([...MODULES, "web/bridge"].map(async (name) =>
    [`${name.replace("web/", "")}.py`, await download(`${name}.py`)]));
  const [runtime, ...files] = await Promise.all(
    [loadRuntime(), locales, modules]);
  for (const folder of ["/app", "/app/locales", "/app/ui"]) {
    runtime.FS.mkdir(folder);
  }
  for (const [path, text] of files.flat()) {
    runtime.FS.writeFile(`/app/${path}`, text);
  }
  disk = runtime.FS;
  const saved = await storage("readonly", (store) => store.get(FILE))
    .catch(() => undefined);
  if (saved) disk.writeFile(FILE, saved);
  runtime.runPython("import sys; sys.path.insert(0, '/app')");
  python = runtime.pyimport("bridge").call;
  call("language", state.language);
  const username = remembered();
  enter((username && call("resume", username)) || call("demo"));
}

start().catch((error) => {
  console.error(error);
  page.replaceChildren(el("div", { className: "loading" },
    el("p", {}, web("failed"))));
});
