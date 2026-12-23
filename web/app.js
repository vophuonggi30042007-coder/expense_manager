// Màn hình của bản web. Mọi tính toán do các file Python trong dự án làm.
import * as art from "./art.js?v=10";

const VERSION = "314.0.8";
const SOURCES = [
  `https://cdn.jsdelivr.net/npm/pyodide@${VERSION}/`,
  `https://unpkg.com/pyodide@${VERSION}/`,
];
const MODULES = [
  "ai_assistant", "auth", "budget", "category_ai", "chat_ai",
  "chat_answers", "chat_parse", "database", "export",
  "i18n", "search_index", "seed_data", "sorting_search", "stats",
  "transactions", "ui/__init__", "ui/forms",
];
const LANGUAGES = ["vi", "en", "zh_TW"];
// Mỗi danh mục giữ một màu và một biểu tượng ở mọi trang.
const COLORS = ["#6d4fd6", "#2f9e63", "#eda41f", "#ee6a63", "#2fa8dc",
  "#9aa3b5", "#d16bb0", "#1f7f86"];
const OTHER_COLOR = "#7a6f8a";
const BEFORE_COLOR = "#c9bdf3";
const NOW_COLOR = "#6d4fd6";
const ICONS = {
  food: "🍜", transport: "🚌", study: "📚", entertainment: "🎬",
  shopping: "🛍️", other: "📦", salary: "💰", parttime: "💼",
  other_income: "🎁",
};
const PAGES = {
  "menu.home": [showHome, "M3 11 12 3l9 8M5.5 9.5V20h13V9.5"],
  "menu.transactions": [showTransactions,
    "M8.5 6H21M8.5 12H21M8.5 18H21M3.5 6h.01M3.5 12h.01M3.5 18h.01"],
  "menu.statistics": [showStats, "M5 20v-7M12 20V4M19 20V9"],
  "menu.budget": [showBudget, "M3 6h18v13H3zM3 10.5h18M14 15h4"],
  "menu.assistant": [showAssistant, "M3 4h18v12H11l-5 4v-4H3z"],
};
// Chữ chỉ có ở bản web; phần còn lại lấy từ locales/ của ứng dụng.
const WEB_TEXT = {
  zh_TW: {
    unsaved: "無法儲存資料，重新整理後會消失。",
    failed: "無法啟動，請檢查網路後重新整理。",
    intro: "這是你這個月的收支狀況。", demo: "先看示範資料",
    demoName: "示範帳號",
    or: "或", wait: "請稍等…",
    hint: "帳號和資料只存在這個瀏覽器裡。換裝置看不到，忘記密碼也無法找回。",
    than: "比上個月", last: "上個月", all: "查看全部", total: "總支出",
  },
  en: {
    unsaved: "Your data could not be saved and will be lost on reload.",
    failed: "Could not start. Check your connection and reload.",
    intro: "Here is how your money is doing this month.",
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
    intro: "Tình hình thu chi tháng này của bạn.",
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
const texts = {};
const state = {
  language: "zh_TW", page: "menu.home", query: "", category: null,
  month: null, sort: 0, statsMonth: null, budgetMonth: null,
  user: null, demo: true, signingIn: false, registering: false,
};
const CLEAN_STATE = { ...state };
let python;

function call(name, ...values) {
  const { result, changed } =
    JSON.parse(python(name, JSON.stringify(values)));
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

const picture = (markup, className) => {
  const node = el("div", { className });
  // Chỉ nhận hình cố định trong art.js, không nhận dữ liệu người dùng.
  node.innerHTML = markup;
  return node;
};

const icon = (key) =>
  el("span", { className: `icon ${key ?? ""}` }, ICONS[key] ?? "🏷️");

const web = (name) => WEB_TEXT[state.language][name];

const go = (key) => {
  state.page = key;
  render();
  scrollTo(0, 0);
};

const button = (text, onclick, style = "") =>
  el("button", { type: "button", className: `button ${style}`, onclick }, text);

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

function figures(data) {
  return el("div", { className: "figures" },
    ...[["income", "green"], ["expense", ""],
      ["balance", data.balance.startsWith("-") ? "red" : ""]].map(
      ([name, color]) => el("div", { className: "card" },
        el("span", { className: "muted" },
          t(name === "balance" ? "stats.balance" : `stats.total_${name}`)),
        el("b", { className: color }, data[name]))));
}

function table(rows, editable) {
  const heads = ["date", "type", "category", "amount", "note"];
  return el("div", { className: "card table" }, el("table", {},
    el("thead", {}, el("tr", {},
      ...heads.map((name) => el("th", {
        className: name === "amount" ? "num" : "",
      }, t(`common.${name}`))),
      editable ? el("th") : null)),
    el("tbody", {}, ...rows.map((row) => el("tr", {
      className: row.type === "income" ? "green" : "",
    },
      el("td", {}, row.date), el("td", {}, row.typeLabel),
      el("td", {}, icon(row.key),
        el("span", { className: "name" }, row.category)), el("td", { className: "num" }, row.amount),
      el("td", {}, row.note),
      editable ? el("td", { className: "actions" },
        el("button", { type: "button", onclick: () => openForm(row.id) },
          t("common.edit")),
        el("button", {
          type: "button", className: "danger",
          onclick: () => confirmDelete(row),
        }, t("common.delete"))) : null)))));
}

function change(value, goodWhenUp) {
  if (value === null) return el("p", { className: "muted" }, "–");
  const good = value > 0 === goodWhenUp;
  return el("p", { className: value === 0 ? "muted" : good ? "green" : "red" },
    `${value < 0 ? "▼" : "▲"} ${Math.abs(value)}% `,
    el("span", { className: "muted" }, web("than")));
}

function legend(slices) {
  return el("div", { className: "legend" }, ...slices.map((slice) =>
    el("div", {}, el("i", {
      className: "chip",
      style: `background:${COLORS[slice.color] ?? OTHER_COLOR}`,
    }), el("span", {}, slice.label),
    el("span", { className: "num" }, slice.amount),
    el("b", { className: "num" }, slice.percent))));
}

function budgetRow(item) {
  const colors = { safe: "green", near: "amber", over: "red" };
  return el("section", { className: "budget" }, icon(item.key),
    el("div", {},
      el("div", { className: "top" }, el("span", {}, item.label),
        el("span", { className: colors[item.status] },
          `${t(`budget.status_${item.status}`)} ${item.percent.toFixed(1)}%`)),
      el("div", { className: `track ${colors[item.status]}` },
        el("i", { style: `width:${Math.min(item.percent, 100)}%` })),
      el("div", { className: "details" }, ...["spent", "limit", "remaining"]
        .map((name) => el("span", {}, `${t(`budget.${name}`)} ${item[name]}`)))));
}

// Trang chính chỉ có số liệu cơ bản, chi tiết nằm ở từng mục riêng.
function showHome() {
  const data = call("home");
  const muted = (text) => el("p", { className: "muted" }, text);
  const card = (label, value, color, note, image) =>
    el("section", { className: "card figure" },
      el("div", {}, el("p", {}, label),
        el("b", { className: color }, value), note),
      picture(art[image], "art"));
  page.append(
    el("header", { className: "hello" },
      el("h2", {}, "Hello! 👋"), muted(web("intro"))),
    el("div", { className: "cards" },
      card(t("stats.balance"), data.balance, data.negative ? "red" : "",
        muted(`${web("last")} ${data.balanceBefore}`), "wallet"),
      card(t("stats.total_income"), data.income, "",
        change(data.incomeChange, true), "sack"),
      card(t("stats.total_expense"), data.expense, "",
        change(data.expenseChange, false), "bag")),
    el("div", { className: "heading" }, el("h3", {}, t("home.recent")),
      button(web("all"), () => go("menu.transactions"), "small")),
    data.rows.length ? table(data.rows)
      : el("div", { className: "card muted" }, t("tx.list_empty")));
}

let notice = null;

function showTransactions() {
  const { categories, months } = call("filters");
  const sorts = [["date", true], ["date", false], ["amount", true],
    ["amount", false]];
  const list = el("div");
  const refresh = () => {
    const [key, reverse] = sorts[state.sort];
    const data = call("search", state.query, state.category, state.month,
      key, reverse);
    list.replaceChildren(table(data.rows, true),
      el("p", { style: "margin-top:10px" }, data.result));
  };
  const query = el("input", {
    type: "search", value: state.query,
    oninput: () => { state.query = query.value; refresh(); },
  });
  page.append(
    el("h2", {}, t("menu.transactions")),
    el("div", { className: "bar" },
      field(t("tx.search_placeholder"), query, "grow"),
      field(t("common.category"), select(
        [[null, t("common.all")], ...categories.map((c) => [c.id, c.label])],
        state.category, (value) => {
          state.category = value ? Number(value) : null;
          refresh();
        })),
      field(t("common.month"), select(
        [[null, t("common.all")], ...months.map((m) => [m, m])],
        state.month, (value) => { state.month = value || null; refresh(); })),
      field("\u00a0", select(
        sorts.map(([key, reverse], index) => [index,
          `${t(`tx.sort_by_${key}`)}: ${
            t(reverse ? "tx.descending" : "tx.ascending")}`]),
        state.sort, (value) => { state.sort = Number(value); refresh(); }))),
    el("div", { className: "bar", style: "margin:14px 0 0" },
      button(t("common.add"), () => openForm(null), "primary"),
      button(t("export.button"), downloadCsv, "push")),
    el("p", { className: "message green", role: "status" },
      notice ? t(notice) : ""), list);
  notice = null;
  refresh();
}

function openForm(id) {
  const old = id === null ? null : call("transaction", id);
  const { categories, today } = call("filters");
  let chosen = old !== null;
  let type = old?.type ?? "expense";
  const message = el("p", { className: "message", role: "status" });
  const category = el("select", {
    onchange: () => { chosen = true; message.textContent = ""; },
  });
  const fill = (value) => {
    category.replaceChildren(...categories.filter((c) => c.type === type)
      .map((c) => el("option", { value: c.id }, c.label)));
    if (value) category.value = value;
    for (const radio of radios) radio.checked = radio.value === type;
  };
  const radios = ["expense", "income"].map((value) => el("input", {
    type: "radio", name: "type", value,
    onchange: () => {
      type = value; chosen = true; message.textContent = ""; fill();
    },
  }));
  const note = el("input", {
    value: old?.note ?? "",
    oninput: () => {
      if (chosen) return;
      const guess = call("suggest", note.value);
      message.className = "message green";
      message.textContent = guess
        ? t("tx.ai_category", { category: guess.label }) : "";
      if (guess) { type = guess.type; fill(guess.id); }
    },
  });
  const amount = el("input", { inputMode: "decimal", value: old?.amount ?? "" });
  const day = el("input", { type: "date", value: old?.date ?? today });
  fill(old?.category_id);
  dialog.replaceChildren(el("form", {
    onsubmit: (event) => {
      event.preventDefault();
      const result = call("save", id, {
        note: note.value, type, category_id: Number(category.value),
        amount: amount.value, date: day.value,
      });
      if (result.error) {
        message.className = "message red";
        message.textContent = t(result.error);
        return;
      }
      dialog.close();
      notice = result.message;
      render();
    },
  },
    el("h3", {}, t(old ? "tx.edit_title" : "tx.add_title")),
    field(t("common.note"), note),
    el("div", { className: "radio" }, ...radios.map((radio) =>
      el("label", {}, radio, t(`common.${radio.value}`)))),
    field(t("common.category"), category),
    field(t("common.amount"), amount), field(t("common.date"), day), message,
    el("div", { className: "dialog-buttons" },
      button(t("common.cancel"), () => dialog.close()),
      el("button", { className: "button primary" }, t("common.save")))));
  dialog.showModal();
  note.focus();
}

function confirmDelete(row) {
  dialog.replaceChildren(el("h3", {}, t("tx.delete_confirm")),
    el("p", { style: "margin:12px 0 20px" },
      [row.date, row.category, row.amount, row.note].join("  ")),
    el("div", { className: "dialog-buttons" },
      button(t("common.cancel"), () => dialog.close()),
      button(t("common.delete"), () => {
        call("remove", row.id);
        dialog.close();
        notice = "tx.deleted";
        render();
      }, "delete")));
  dialog.showModal();
}

function downloadCsv() {
  const file = new Blob([call("csv_text", state.month)], { type: "text/csv" });
  const url = URL.createObjectURL(file);
  el("a", { href: url, download: `expenses_${state.month ?? "all"}.csv` })
    .click();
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
        fill: color, stroke: "#fffdfa", "stroke-width": 3,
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
  page.append(el("h2", {}, t("menu.statistics")),
    el("div", { className: "bar" }, field(t("common.month"), select(
      months.map((m) => [m, m]), month,
      (value) => { state.statsMonth = value; render(); }))),
    figures(data),
    el("div", { className: "two", style: "margin-top:14px" },
      el("section", { className: "card chart" },
        el("h3", {}, t("chart.pie_title", { month })),
        data.slices.length ? el("div", { className: "pie" },
          donut(data.slices, data.expense), legend(data.slices))
          : el("p", { className: "muted" }, t("chart.no_data"))),
      el("section", { className: "card chart" },
        el("h3", {}, t("chart.bar_title", { prev: data.previous, curr: month })),
        data.bars.length ? el("div", {},
          el("div", { className: "keys" },
            el("span", {}, chip(BEFORE_COLOR), data.previous),
            el("span", {}, chip(NOW_COLOR), month)),
          ...data.bars.map((b) => pair(b, b.label)),
          pair(total, web("total"), "total"),
          el("p", { className: `comparison ${color}` }, total.comparison))
          : el("p", { className: "muted" }, t("chart.no_data")))));
}

function showBudget() {
  const month = state.budgetMonth ?? call("home").month;
  const data = call("budgets", month);
  const message = el("p", { className: "message green", role: "status" },
    notice ? t(notice) : "");
  notice = null;
  const category = select(data.categories.map((c) => [c.id, c.label]),
    data.categories[0].id);
  const limit = el("input", { inputMode: "decimal" });
  page.append(el("h2", {}, t("menu.budget")),
    el("form", {
      className: "bar",
      onsubmit: (event) => {
        event.preventDefault();
        const result = call("save_budget", Number(category.value), month,
          limit.value);
        if (result.error) {
          message.className = "message red";
          message.textContent = t(result.error);
          return;
        }
        notice = result.message;
        render();
      },
    },
      field(t("common.month"), select(data.months.map((m) => [m, m]), month,
        (value) => { state.budgetMonth = value; render(); })),
      field(t("common.category"), category), field(t("budget.limit"), limit),
      el("button", { className: "button primary" }, t("budget.set_limit"))),
    message,
    ...data.items.map((item) =>
      el("div", { className: "card" }, budgetRow(item))),
    data.items.length ? "" : el("p", { className: "muted" },
      t("common.no_data")));
}

function showAssistant() {
  const data = call("assistant");
  const colors = { critical: "red", warning: "amber", info: "blue" };
  const send = (text) => {
    if (!text.trim()) return;
    call("chat", text.trim());
    render();
    if (matchMedia("(min-width: 761px)").matches) $("chat-input").focus();
  };
  const examples = ["add", "spent", "afford", "daily", "saving", "top"]
    .map((name) => t(`assistant.example_${name}`));
  const input = el("input", {
    id: "chat-input", autocomplete: "off",
    placeholder: t("chat.placeholder"), "aria-label": t("chat.placeholder"),
  });
  const bubble = (text, side) => el("p", { className: `bubble ${side}` }, text);
  const messages = data.messages.flatMap(({ question, answer }) =>
    [bubble(question, "me"), bubble(answer, "bot")]);
  const log = el("div", { className: "log", role: "log" },
    bubble(t("chat.help"), "bot"), ...messages);
  page.append(el("h2", {}, t("menu.assistant")),
    el("div", { className: "assistant" },
      el("section", { className: "card chat" }, log,
        el("div", { className: "examples" },
          ...examples.map((text) => button(text, () => send(text), "small"))),
        el("form", {
          className: "chat-form",
          onsubmit: (event) => { event.preventDefault(); send(input.value); },
        }, input, el("button", { className: "button primary" },
          t("assistant.ask_button")))),
      el("section", {}, el("h3", { style: "margin-top:0" },
        t("assistant.alerts")),
        ...data.alerts.map((alert) => el("div", { className: "card alert" },
          el("b", { className: colors[alert.severity] },
            t(`assistant.severity.${alert.severity}`)), alert.message)),
        data.alerts.length ? "" : el("div", { className: "card alert green" },
          t("assistant.no_alerts")))));
  // Kéo tới câu hỏi mới nhất để thấy cả câu hỏi lẫn câu trả lời.
  if (messages.length) {
    log.scrollTop = messages.at(-2).offsetTop - log.offsetTop - 12;
  }
}

function renderShell() {
  document.documentElement.lang =
    { zh_TW: "zh-Hant", en: "en", vi: "vi" }[state.language];
  document.title = t("app.title");
  $("brand").textContent = t("app.title");
  $("language").value = state.language;
  $("menu").replaceChildren(...Object.entries(PAGES).map(([key, [, path]]) => {
    const item = el("button", {
      type: "button", disabled: !python,
      onclick: () => go(key),
    }, svg("svg", {
      viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
      "stroke-width": 2.2, "stroke-linecap": "round",
      "stroke-linejoin": "round", "aria-hidden": "true",
    }, svg("path", { d: path })), t(key));
    if (key === state.page) item.setAttribute("aria-current", "page");
    return item;
  }));
}

function render() {
  renderShell();
  document.body.classList.toggle("signing-in", state.signingIn);
  $("user").textContent = state.demo ? web("demoName") : state.user;
  $("account").hidden = false;
  $("account").textContent = state.demo
    ? `${t("auth.login")} / ${t("auth.register")}` : t("common.logout");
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
  const language = $("language").cloneNode(true);
  language.id = "login-language";
  language.value = state.language;
  language.addEventListener("change", () => changeLanguage(language.value));
  page.append(el("div", { className: "login" },
    el("div", { className: "card" },
      el("div", { className: "login-top" },
        document.querySelector(".logo svg").cloneNode(true),
        el("h2", {}, t("app.title"))),
      language,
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

$("language").addEventListener("change", (event) =>
  changeLanguage(event.target.value));
$("account").addEventListener("click", () => {
  if (!state.demo) { enter(call("demo")); return; }
  state.signingIn = true;
  render();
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
      alertUnsaved();
    });
}

function alertUnsaved() {
  const text = el("p", { className: "card red", role: "alert" },
    web("unsaved"));
  page.prepend(text);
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

async function start() {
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
