/* Local CSV/JSON import helpers for the standalone offline report. */
(function (root) {
  "use strict";
  const MAX_BYTES = 5 * 1024 * 1024;
  const MAX_ROWS = 5000;
  const REQUIRED = ["package_name", "name", "category", "installation_count", "average_score", "version", "last_update"];
  const COLUMNS = ["package_name", "name", "category", "sub_category", "installation_count", "average_score", "comment_count", "version", "last_update", "source"];

  function calendarDate(value) {
    if (!value || value === "0") return "";
    if (/^\d{9,10}$/.test(value)) {
      const options = { timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit" };
      return new Intl.DateTimeFormat("en-CA", options).format(new Date(Number(value) * 1000));
    }
    const date = new Date(value + "T00:00:00Z");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== value) {
      throw new Error("تاریخ نامعتبر است.");
    }
    return value;
  }

  function validateRecords(records) {
    if (!Array.isArray(records) || records.length > MAX_ROWS) throw new Error("حداکثر ۵۰۰۰ ردیف قابل پردازش است.");
    const seen = new Set();
    return records.map((record, index) => {
      if (!record || typeof record !== "object" || Array.isArray(record)) throw new Error("ساختار ردیف " + (index + 1) + " معتبر نیست.");
      for (const key of REQUIRED) {
        if (!(key in record)) throw new Error("ستون لازم در ردیف " + (index + 1) + " پیدا نشد: " + key);
      }
      const text = (key, max) => {
        const raw = record[key];
        if (raw != null && typeof raw !== "string" && !(key === "last_update" && Number.isSafeInteger(raw))) {
          throw new Error("مقدار متنی نامعتبر است.");
        }
        const value = raw == null ? "" : String(raw).trim();
        if (/[\u0000\u202A-\u202E\u2066-\u2069]/u.test(value)) throw new Error("مقدار متنی نامعتبر است.");
        if (value.length > max) throw new Error("مقدار یکی از ستون‌ها بیش از حد طولانی است.");
        return value;
      };
      const integer = (key) => {
        const raw = record[key] == null || record[key] === "" ? null : String(record[key]).trim();
        if (raw === null) return null;
        if (!/^\d+$/.test(raw) || !Number.isSafeInteger(Number(raw))) throw new Error("عدد نامعتبر در ستون " + key + "، ردیف " + (index + 1));
        return Number(raw);
      };
      const ratingRaw = record.average_score == null || record.average_score === "" ? null : String(record.average_score ?? "").trim();
      const rating = ratingRaw === null ? null : Number(ratingRaw);
      if (ratingRaw !== null && (!/^\d+(?:\.\d+)?$/.test(ratingRaw) || !Number.isFinite(rating) || rating < 0 || rating > 5)) {
        throw new Error("امتیاز باید عددی بین صفر و پنج باشد؛ ردیف " + (index + 1));
      }
      const packageName = text("package_name", 200);
      const name = text("name", 300);
      if (!/^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+$/.test(packageName) || !name) throw new Error("شناسه و نام برنامه در ردیف " + (index + 1) + " الزامی است.");
      const source = text("source", 64).toLowerCase() || "unknown";
      if (!["myket", "bazar", "unknown"].includes(source)) throw new Error("منبع داده معتبر نیست.");
      const identity = JSON.stringify([source, packageName]);
      if (seen.has(identity)) throw new Error("شناسه و منبع تکراری‌اند.");
      seen.add(identity);
      const downloads = integer("installation_count");
      const kind = record.download_kind ?? (downloads === null ? "unknown-value" : "unknown-quality");
      const validKinds = downloads === null ? ["unknown-value", "invalid"] : ["exact", "approximate", "lower_bound", "unknown-quality"];
      if (!validKinds.includes(kind)) throw new Error("وضعیت دقت با مقدار دانلود سازگار نیست.");
      return {
        package_name: packageName, name,
        category: text("category", 160) || "نامشخص",
        sub_category: text("sub_category", 160),
        installation_count: downloads,
        download_kind: kind,
        average_score: rating,
        comment_count: integer("comment_count"),
        version: text("version", 100),
        last_update: calendarDate(text("last_update", 64)),
        source
      };
    });
  }

  function parseCsv(source) {
    if (typeof source !== "string") throw new Error("محتوای CSV متنی نیست.");
    if (new TextEncoder().encode(source).length > MAX_BYTES) throw new Error("حجم فایل نباید از ۵ مگابایت بیشتر باشد.");
    const input = source.replace(/^\uFEFF/, "");
    const rows = [];
    let row = [], field = "", quoted = false, closedQuote = false;
    for (let i = 0; i < input.length; i++) {
      const ch = input[i];
      if (quoted) {
        if (ch === '"' && input[i + 1] === '"') { field += '"'; i++; }
        else if (ch === '"') { quoted = false; closedQuote = true; }
        else field += ch;
      } else if (closedQuote && ch !== "," && ch !== "\n" && ch !== "\r") {
        throw new Error("ساختار نقل‌قول CSV معتبر نیست.");
      } else if (ch === '"') {
        if (field !== "") throw new Error("نقل‌قول CSV در جای نامعتبر است.");
        quoted = true; closedQuote = false;
      } else if (ch === ",") {
        row.push(field); field = ""; closedQuote = false;
      } else if (ch === "\n" || ch === "\r") {
        if (ch === "\r" && input[i + 1] === "\n") i++;
        row.push(field);
        if (row.some((cell) => cell.trim() !== "")) rows.push(row);
        if (rows.length > MAX_ROWS + 1) throw new Error("حداکثر ۵۰۰۰ ردیف قابل پردازش است.");
        row = []; field = ""; closedQuote = false;
      } else {
        field += ch;
      }
    }
    if (quoted) throw new Error("یک مقدار CSV بسته نشده است.");
    row.push(field);
    if (row.some((cell) => cell.trim() !== "")) rows.push(row);
    if (!rows.length) throw new Error("فایل CSV خالی است.");
    const headers = rows.shift().map((item) => item.trim());
    if (headers.some((name) => !name)) throw new Error("نام ستون خالی است.");
    if (new Set(headers).size !== headers.length) throw new Error("نام ستون تکراری است.");
    for (const key of REQUIRED) if (!headers.includes(key)) throw new Error("ستون لازم پیدا نشد: " + key);
    if (rows.length > MAX_ROWS) throw new Error("حداکثر ۵۰۰۰ ردیف قابل پردازش است.");
    const records = rows.map((cells, index) => {
      if (cells.length !== headers.length) throw new Error("تعداد خانه‌های ردیف " + (index + 2) + " با سرستون‌ها سازگار نیست.");
      const item = {};
      headers.forEach((key, column) => { if (COLUMNS.includes(key)) item[key] = cells[column]; });
      return item;
    });
    return validateRecords(records);
  }

  function parseJson(source) {
    if (typeof source !== "string") throw new Error("محتوای JSON متنی نیست.");
    if (new TextEncoder().encode(source).length > MAX_BYTES) throw new Error("حجم فایل نباید از ۵ مگابایت بیشتر باشد.");
    let value;
    const input = source.replace(/^\uFEFF/, "");
    try { value = JSON.parse(input); } catch (_) { throw new Error("ساختار JSON قابل خواندن نیست."); }
    // Scan the already validated token stream before JSON.parse's last-key-wins result is used.
    const objects = [];
    for (const token of input.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}]/g)) {
      if (token[0] === "{") objects.push(new Set());
      else if (token[0] === "}") objects.pop();
      else if (token[0].endsWith(":")) {
        const key = JSON.parse(token[0].slice(0, -1));
        const keys = objects[objects.length - 1];
        if (keys.has(key)) throw new Error("کلید JSON تکراری است.");
        keys.add(key);
      }
    }
    let records = value;
    if (value && !Array.isArray(value) && typeof value === "object") {
      const keys = Object.keys(value);
      if (Object.hasOwn(value, "schema_version")) {
        if (value.schema_version !== 1 || keys.length !== 2 || !Object.hasOwn(value, "records")) {
          throw new Error("نسخه یا ساختار قرارداد JSON معتبر نیست.");
        }
        records = value.records;
      } else {
        records = keys.length === 1 && (value.records || value.app_details);
      }
    }
    if (!Array.isArray(records)) throw new Error("JSON باید آرایه‌ای از ردیف‌های app_details یا records باشد.");
    return validateRecords(records);
  }

  if (typeof module !== "undefined" && module.exports) module.exports = { parseCsv, parseJson, validateRecords, MAX_BYTES, MAX_ROWS };
  root.ReportImport = { parseCsv, parseJson, validateRecords, MAX_BYTES, MAX_ROWS };
})(typeof window !== "undefined" ? window : globalThis);

/* All interactions are local DOM operations. No network calls or storage. */
(function () {
  "use strict";
  if (typeof document === "undefined") return;
  const search = document.getElementById("search");
  const category = document.getElementById("category-filter");
  const sort = document.getElementById("sort-order");
  const tbody = document.querySelector("#apps tbody");
  const results = document.getElementById("results-count");
  const empty = document.getElementById("empty");
  const reset = document.getElementById("reset-filters");
  const emptyReset = document.getElementById("empty-reset");
  const theme = document.getElementById("theme-toggle");
  const importInput = document.getElementById("local-data-file");
  const importStatus = document.getElementById("local-data-status");
  const cancelData = document.getElementById("cancel-local-data");
  let importGeneration = 0;
  const resetData = document.getElementById("reset-local-data");
  const reportMode = document.querySelector(".report-mode");
  const categoryBars = document.querySelector(".category-bars");
  const metrics = Array.from(document.querySelectorAll(".metric-number"));
  const tableCount = document.querySelector(".table-count");
  const originalRows = Array.from(tbody.querySelectorAll("tr"));
  let activeRows = originalRows.slice();
  const originalOptions = Array.from(category.options).map((option) => option.cloneNode(true));
  const originalMode = reportMode.textContent;
  const originalCount = tableCount.textContent;
  const previous = document.getElementById("previous-page");
  const next = document.getElementById("next-page");
  const pageNumber = document.getElementById("report-page");
  const mobile = window.matchMedia("(max-width: 760px)");
  let page = 0;


  function normalize(value) {
    return String(value || "").normalize("NFKC")
      .replace(/ي/g, "ی").replace(/ك/g, "ک")
      .toLocaleLowerCase("fa-IR").trim();
  }
  function update() {
    const query = normalize(search.value);
    const selected = category.value;
    const order = sort.value;
    const rows = activeRows.slice();
    const numericKey = { installs: "installs", rating: "rating" }[order];
    if (numericKey) rows.sort((a, b) => {
      const first = a.dataset[numericKey];
      const second = b.dataset[numericKey];
      return Number(first === "") - Number(second === "") || Number(second) - Number(first);
    });
    else rows.sort((a, b) => a.dataset.name.localeCompare(b.dataset.name, "fa"));
    const matches = rows.filter((row) => {
      const matchesText = !query || normalize(row.dataset.search).includes(query);
      const matchesCategory = !selected || row.dataset.category === selected;
      return matchesText && matchesCategory;
    });
    const pageSize = mobile.matches ? 8 : 25;
    const pages = Math.max(1, Math.ceil(matches.length / pageSize));
    page = Math.min(page, pages - 1);
    tbody.replaceChildren(...matches.slice(page * pageSize, (page + 1) * pageSize));
    previous.disabled = page === 0;
    next.disabled = page === pages - 1;
    pageNumber.textContent = (page + 1).toLocaleString("fa-IR") + " از " + pages.toLocaleString("fa-IR");
    empty.hidden = matches.length !== 0;
    results.textContent = matches.length.toLocaleString("fa-IR") + " نتیجه از " + activeRows.length.toLocaleString("fa-IR") + " برنامه";
    updateSummary(matches.map((row) => ({
      category: row.dataset.category,
      average_score: row.dataset.rating === "" ? null : Number(row.dataset.rating)
    })));
  }
  function clearFilters() {
    search.value = ""; category.value = ""; sort.value = "name"; page = 0; update();
  }
  function textCell(value, className, dir) {
    const cell = document.createElement("td");
    cell.textContent = value;
    if (className) cell.className = className;
    if (dir) cell.dir = dir;
    return cell;
  }
  function renderRecord(record, index) {
    const tr = document.createElement("tr");
    tr.dataset.name = record.name;
    tr.dataset.search = [record.name, record.package_name, record.category, record.sub_category].join(" ");
    tr.dataset.category = record.category;
    tr.dataset.installs = String(record.installation_count ?? "");
    tr.dataset.rating = String(record.average_score ?? "");
    const appCell = textCell("", "app-cell");
    appCell.dataset.label = "اپلیکیشن";
    const details = document.createElement("div"); details.className = "app-details";
    const monogram = document.createElement("span"); monogram.className = "app-monogram tint-" + (index % 4);
    monogram.setAttribute("aria-hidden", "true"); monogram.textContent = record.name.slice(0, 1);
    const copy = document.createElement("span");
    const title = document.createElement("strong"); title.className = "app-title"; title.dir = "auto"; title.textContent = record.name;
    const packageName = document.createElement("small"); packageName.className = "app-package"; packageName.dir = "ltr"; packageName.textContent = record.package_name;
    copy.append(title, packageName); details.append(monogram, copy); appCell.replaceChildren(details); tr.append(appCell);
    const categoryCell = document.createElement("td"); categoryCell.dataset.label = "دسته‌بندی";
    const pill = document.createElement("span"); pill.className = "category-pill"; pill.dir = "auto"; pill.textContent = record.category;
    categoryCell.append(pill); tr.append(categoryCell);
    const downloadCell = textCell(record.installation_count?.toLocaleString("fa-IR") ?? "—", "data-num");
    downloadCell.dataset.label = "دانلود گزارش‌شده";
    const quality = document.createElement("small");
    quality.textContent = ({
      exact: "دقیق", approximate: "تقریباً", lower_bound: "حداقل",
      "unknown-quality": "دقت نامشخص", "unknown-value": "مقدار نامشخص", invalid: "نامعتبر"
    })[record.download_kind];
    downloadCell.append(" · ", quality);
    tr.append(downloadCell);
    const ratingCell = document.createElement("td"); ratingCell.dataset.label = "امتیاز";
    const ratingChip = document.createElement("span"); ratingChip.className = "rating-chip";
    const star = document.createElement("span"); star.className = "rating-star"; star.setAttribute("aria-hidden", "true"); star.textContent = "★";
    ratingChip.append(star, document.createTextNode(record.average_score === null ? "—" : record.average_score.toFixed(1)));
    ratingCell.append(ratingChip); tr.append(ratingCell);
    for (const [label, value, dir] of [
      ["نظرات", record.comment_count?.toLocaleString("fa-IR"), "auto"],
      ["نسخه", record.version, "auto"], ["به‌روزرسانی", record.last_update, "ltr"]
    ]) {
      const cell = textCell("", "data-num");
      cell.dataset.label = label;
      const isolated = document.createElement("bdi");
      isolated.textContent = value || "—";
      isolated.dir = value ? dir : "auto";
      cell.append(isolated);
      tr.append(cell);
    }
    return tr;
  }
  function updateSummary(records) {
    const categories = new Map(); let score = 0, rated = 0;
    for (const record of records) {
      categories.set(record.category, (categories.get(record.category) || 0) + 1);
      if (record.average_score !== null) { score += record.average_score; rated++; }
    }
    metrics[0].textContent = records.length.toLocaleString("fa-IR");
    metrics[1].textContent = categories.size.toLocaleString("fa-IR");
    metrics[2].textContent = rated ? (score / rated).toLocaleString("fa-IR", { maximumFractionDigits: 2 }) + " / ۵" : "نامشخص";
    categoryBars.replaceChildren();
    const sorted = Array.from(categories.entries()).sort((a, b) => b[1] - a[1]);
    for (const [label, count] of sorted) {
      const percent = records.length ? Math.round(100 * count / records.length) : 0;
      const item = document.createElement("div"); item.className = "category-row";
      const info = document.createElement("div"); info.className = "bar-info";
      const name = document.createElement("span"); name.dir = "auto"; name.textContent = label;
      const amount = document.createElement("span"); amount.textContent = count.toLocaleString("fa-IR") + " برنامه · " + percent.toLocaleString("fa-IR") + "٪";
      info.append(name, amount);
      const track = document.createElement("div"); track.className = "bar-track"; track.setAttribute("role", "meter");
      track.setAttribute("aria-label", label); track.setAttribute("aria-valuemin", "0"); track.setAttribute("aria-valuemax", "100"); track.setAttribute("aria-valuenow", String(percent));
      const fill = document.createElement("div"); fill.className = "bar-fill"; fill.style.setProperty("--bar", percent + "%");
      track.append(fill); item.append(info, track); categoryBars.append(item);
    }
    if (!sorted.length) { const note = document.createElement("p"); note.className = "section-helper"; note.textContent = "هیچ ردیفی در فایل نیست."; categoryBars.append(note); }
  }
  function applyRecords(records) {
    activeRows = records.map(renderRecord); tbody.replaceChildren(...activeRows);
    const options = [originalOptions[0]];
    for (const name of Array.from(new Set(records.map((record) => record.category))).sort((a, b) => a.localeCompare(b, "fa"))) {
      const option = document.createElement("option"); option.value = name; option.textContent = name; options.push(option);
    }
    category.replaceChildren(...options);
    tableCount.textContent = records.length.toLocaleString("fa-IR") + " برنامه";
    reportMode.textContent = "فایل محلی شما · بدون بارگذاری";
    importStatus.textContent = records.length.toLocaleString("fa-IR") + " ردیف فقط در این زبانه پردازش شد.";
    resetData.disabled = false; clearFilters();
  }
  function invalidateImport() {
    importGeneration += 1;
    importInput.value = "";
    cancelData.hidden = true;
  }
  function restoreReport() {
    invalidateImport();
    activeRows = originalRows.slice(); tbody.replaceChildren(...originalRows);
    category.replaceChildren(...originalOptions.map((option) => option.cloneNode(true)));
    reportMode.textContent = originalMode; tableCount.textContent = originalCount;
    resetData.disabled = true; importInput.value = "";
    importStatus.textContent = "گزارش اصلی بازیابی شد؛ هیچ فایلی ذخیره نشده است.";
    clearFilters();
  }
  importInput.addEventListener("change", async function () {
    const file = importInput.files && importInput.files[0]; if (!file) return;
    invalidateImport();
    const generation = importGeneration;
    if (file.size > window.ReportImport.MAX_BYTES) {
      importStatus.textContent = "حجم فایل نباید از ۵ مگابایت بیشتر باشد.";
      return;
    }
    cancelData.hidden = false;
    importStatus.textContent = "در حال خواندن فایل روی همین دستگاه…";
    try {
      const source = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      if (generation !== importGeneration) return;
      const extension = file.name.toLowerCase().split(".").pop();
      const records = extension === "json" ? window.ReportImport.parseJson(source) :
        extension === "csv" ? window.ReportImport.parseCsv(source) : (() => { throw new Error("فقط فایل CSV یا JSON پذیرفته می‌شود."); })();
      applyRecords(records);
    } catch (error) {
      if (generation === importGeneration) {
        importStatus.textContent = error instanceof Error ? error.message : "فایل قابل پردازش نیست.";
      }
    } finally {
      if (generation === importGeneration) invalidateImport();
    }
  });
  cancelData.addEventListener("click", function () {
    invalidateImport();
    importStatus.textContent = "خواندن فایل لغو شد؛ داده و فیلترهای قبلی حفظ شدند.";
    importInput.focus();
  });
  resetData.addEventListener("click", restoreReport);
  window.addEventListener("pagehide", restoreReport);
  function restartPages() { page = 0; update(); }
  search.addEventListener("input", restartPages);
  category.addEventListener("change", restartPages);
  sort.addEventListener("change", restartPages);
  mobile.addEventListener("change", restartPages);
  previous.addEventListener("click", () => { page--; update(); });
  next.addEventListener("click", () => { page++; update(); });
  update();
  reset.addEventListener("click", clearFilters); emptyReset.addEventListener("click", clearFilters);
  theme.addEventListener("click", function () {
    const dark = document.documentElement.getAttribute("data-theme") !== "dark";
    if (dark) document.documentElement.setAttribute("data-theme", "dark"); else document.documentElement.removeAttribute("data-theme");
    theme.setAttribute("aria-pressed", String(dark)); theme.title = dark ? "نمای روشن" : "نمای تیره";
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "/" || event.ctrlKey || event.altKey || event.metaKey || event.target.closest("input,textarea,select,[contenteditable]")) return;
    event.preventDefault(); search.focus();
  });
  update();
})();
