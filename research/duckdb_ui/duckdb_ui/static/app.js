const $ = (id) => document.getElementById(id);

async function api(path, { method = "GET", body } = {}) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!data.ok) {
    const msg = data.error || `Request failed (${res.status})`;
    const details = data.details ? `\n\n${data.details}` : "";
    throw new Error(msg + details);
  }
  return data;
}

const state = {
  roots: [],
  browsePath: null,
  browseParent: null,
  dbs: [],
  activeDbId: null,
  connected: false,

  // Jobs UI
  activeTab: "duckdb",
  jobs: {
    artifactsRoots: [],
    artifactsRoot: null,
    manifestPath: "",
    manifestOffset: 0,
    manifestTotal: 0,
    pageLimit: 200,
    list: [],
    activeJobId: null,
    sortKey: "roi",
    sortDir: "desc",
    selected: new Set(),
    lastOpenedSelectedIdx: 0,
  },

  manifestBrowsePath: null,
  manifestBrowseParent: null,

  // Docs UI
  docs: {
    roots: [],
    root: null,
    tree: null,
    activePath: null,
    toc: [],
    openDirs: new Set(),
  },
};

function lsGet(key, fallback = null) {
  try {
    const v = localStorage.getItem(key);
    return v === null ? fallback : v;
  } catch (_) {
    return fallback;
  }
}

function lsSet(key, value) {
  try {
    localStorage.setItem(key, String(value));
  } catch (_) {
    // ignore
  }
}

function _setStatusFilter(v) {
  const sel = $("jobsFilterStatus");
  if (sel) sel.value = v;
  renderManifestTable();
}

function _clearSelection() {
  state.jobs.selected = new Set();
  state.jobs.lastOpenedSelectedIdx = 0;
  renderManifestTable();
}

function fmtNum(x, { digits = 2, suffix = "" } = {}) {
  if (x === null || x === undefined || x === "") return "";
  const n = Number(x);
  if (Number.isFinite(n)) return `${n.toFixed(digits)}${suffix}`;
  return String(x);
}

function fmtPct(x) {
  return fmtNum(x, { digits: 2, suffix: "%" });
}

function chipClass(status) {
  if (status === "ok") return "chip chip--ok";
  if (status === "running") return "chip chip--running";
  if (status === "error_or_incomplete") return "chip chip--error";
  if (status === "missing") return "chip chip--muted";
  return "chip chip--muted";
}

function _getManifestRowsFiltered() {
  const statusFilter = $("jobsFilterStatus").value || "all";
  const q = ($("jobsFilterSearch").value || "").trim().toLowerCase();
  return (state.jobs.list || []).filter((j) => {
    if (statusFilter !== "all" && j.status !== statusFilter) return false;
    if (!q) return true;
    const hay = `${j.label || ""} ${j.job_id || ""} ${j.params_id || ""} ${j.scenario_id || ""} ${(j.tags || []).join(" ")}`.toLowerCase();
    return hay.includes(q);
  });
}

function _sortRows(rows) {
  const key = state.jobs.sortKey || "roi";
  const dir = state.jobs.sortDir || "desc";
  const mul = dir === "asc" ? 1 : -1;
  const get = (r) => {
    const m = r.headline || {};
    if (key === "roi") return Number(m.roi);
    if (key === "netProfit") return Number(m.netProfit);
    if (key === "profitFactor") return Number(m.profitFactor);
    if (key === "totalTrades") return Number(m.totalTrades);
    if (key === "maxEquityDrawdownPercent") return Number(m.maxEquityDrawdownPercent);
    if (key === "status") return String(r.status || "");
    return String(r[key] || "");
  };
  return rows.slice().sort((a, b) => {
    const av = get(a);
    const bv = get(b);
    const an = typeof av === "number" && Number.isFinite(av);
    const bn = typeof bv === "number" && Number.isFinite(bv);
    if (an && bn) return mul * (av - bv);
    if (an && !bn) return -1;
    if (!an && bn) return 1;
    return mul * String(av).localeCompare(String(bv));
  });
}

function renderManifestTable() {
  const table = $("manifestTable");
  if (!table) return;
  table.innerHTML = "";

  const wrap = document.querySelector("#manifestTablePane .tableWrap");
  const compact = !!($("jobsCompact") && $("jobsCompact").checked);
  if (wrap) wrap.classList.toggle("tableWrap--compact", compact);

  const rows = _sortRows(_getManifestRowsFiltered());
  const off = state.jobs.manifestOffset || 0;
  const tot = state.jobs.manifestTotal || 0;
  $("manifestTableMeta").textContent = tot ? `showing ${off + 1}-${Math.min(off + (state.jobs.list || []).length, tot)} of ${tot}` : "";

  const headers = [
    { k: "_sel", label: "" },
    { k: "status", label: "status" },
    { k: "label", label: "label" },
    { k: "roi", label: "ROI" },
    { k: "netProfit", label: "Net" },
    { k: "profitFactor", label: "PF" },
    { k: "totalTrades", label: "Trades" },
    { k: "maxEquityDrawdownPercent", label: "MaxEqDD%" },
    { k: "job_id", label: "job_id" },
  ];

  const thead = document.createElement("thead");
  const trh = document.createElement("tr");
  for (const h of headers) {
    const th = document.createElement("th");
    if (h.k === "_sel") {
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.title = "Select all on this page";
      const pageIds = rows.map((r) => r.job_id);
      const all = pageIds.length > 0 && pageIds.every((id) => state.jobs.selected.has(id));
      cb.checked = all;
      cb.onclick = (ev) => {
        ev.stopPropagation();
        const next = new Set(state.jobs.selected);
        if (cb.checked) {
          for (const id of pageIds) next.add(id);
        } else {
          for (const id of pageIds) next.delete(id);
        }
        state.jobs.selected = next;
        renderManifestTable();
      };
      th.appendChild(cb);
    } else {
      th.textContent = h.label + (state.jobs.sortKey === h.k ? (state.jobs.sortDir === "asc" ? " ▲" : " ▼") : "");
      th.onclick = () => {
        if (state.jobs.sortKey === h.k) {
          state.jobs.sortDir = state.jobs.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.jobs.sortKey = h.k;
          state.jobs.sortDir = h.k === "label" || h.k === "status" ? "asc" : "desc";
        }
        renderManifestTable();
      };
    }
    trh.appendChild(th);
  }
  thead.appendChild(trh);
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  if (!rows.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 9;
    td.className = "muted";
    td.textContent = "No rows (load a manifest, or adjust filters/search).";
    tr.appendChild(td);
    tbody.appendChild(tr);
  }
  for (const r of rows) {
    const m = r.headline || {};
    const tr = document.createElement("tr");
    if (r.job_id === state.jobs.activeJobId) tr.className = "row--active";
    tr.onclick = () => selectJob(r.job_id).catch((e) => alert(e.message));

    const cells = [
      { v: r.job_id, sel: true },
      { v: r.status, chip: true },
      { v: r.label || "" },
      { v: m.roi !== undefined ? fmtPct(m.roi) : "" },
      { v: m.netProfit !== undefined ? fmtNum(m.netProfit, { digits: 2 }) : "" },
      { v: m.profitFactor !== undefined ? fmtNum(m.profitFactor, { digits: 2 }) : "" },
      { v: m.totalTrades !== undefined ? String(m.totalTrades) : "" },
      { v: m.maxEquityDrawdownPercent !== undefined ? fmtPct(m.maxEquityDrawdownPercent) : "" },
      { v: r.job_id },
    ];

    for (const c of cells) {
      const td = document.createElement("td");
      if (c.sel) {
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = state.jobs.selected.has(c.v);
        cb.onclick = (ev) => {
          ev.stopPropagation();
          const next = new Set(state.jobs.selected);
          if (cb.checked) next.add(c.v);
          else next.delete(c.v);
          state.jobs.selected = next;
        };
        td.appendChild(cb);
      } else if (c.chip) {
        const span = document.createElement("span");
        span.className = chipClass(String(c.v));
        span.textContent = String(c.v);
        td.appendChild(span);
      } else {
        td.textContent = c.v === null || c.v === undefined ? "" : String(c.v);
      }
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
}

function setRunMeta(text) {
  $("runMeta").textContent = text || "";
}

function setResultMeta(text) {
  $("resultMeta").textContent = text || "";
}

function setConnStatus(text) {
  $("connStatus").textContent = text || "";
}

function setDbStatus(text) {
  $("dbStatus").textContent = text || "";
}

function setStatusDetail(text) {
  $("statusDetail").textContent = text || "";
}

function currentDb() {
  return state.dbs.find((d) => d.db_id === state.activeDbId) || null;
}

function updateButtons() {
  // Hide/show DB buttons based on tab.
  const isDuckdb = state.activeTab === "duckdb";
  $("btnAddDb").style.display = isDuckdb ? "" : "none";
  $("btnRemoveDb").style.display = isDuckdb ? "" : "none";
  $("btnDisconnect").style.display = isDuckdb ? "" : "none";

  const db = currentDb();
  const hasDb = !!db;
  const isConnected = !!(db && db.connected);

  $("btnConnect").disabled = !hasDb || isConnected;
  $("btnConnectSnapshot").disabled = !hasDb || isConnected;
  $("btnDisconnect").disabled = !hasDb || !isConnected;
  $("btnRemoveDb").disabled = !hasDb;
  $("btnRun").disabled = !hasDb || !isConnected;
  $("btnLoadSchema").disabled = !hasDb || !isConnected;
}

function renderDbList() {
  const el = $("dbList");
  el.innerHTML = "";
  if (state.dbs.length === 0) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.textContent = "No databases added yet.";
    el.appendChild(empty);
    setDbStatus("No DB selected");
    setConnStatus("Disconnected");
    setStatusDetail("");
    $("schema").innerHTML = "";
    $("results").innerHTML = "";
    updateButtons();
    return;
  }

  for (const db of state.dbs) {
    const item = document.createElement("div");
    item.className = "item" + (db.db_id === state.activeDbId ? " item--active" : "");
    item.onclick = () => selectDb(db.db_id);

    const left = document.createElement("div");

    const title = document.createElement("div");
    title.className = "item__title";
    title.textContent = db.label || db.path.split("/").slice(-1)[0];
    left.appendChild(title);

    const sub = document.createElement("div");
    sub.className = "item__sub";
    sub.textContent = db.path;
    left.appendChild(sub);

    const meta = document.createElement("div");
    meta.className = "item__meta";
    meta.textContent = db.connected ? (db.read_only ? "connected (ro)" : "connected (rw)") : "disconnected";

    item.appendChild(left);
    item.appendChild(meta);
    el.appendChild(item);
  }

  const db = currentDb();
  if (db) {
    setDbStatus(db.path);
    setConnStatus(db.connected ? (db.read_only ? "Connected (read-only)" : "Connected (read-write)") : "Disconnected");
  }
  updateButtons();
}

async function refreshDbList() {
  const data = await api("/api/db/list");
  state.dbs = data.dbs || [];
  if (state.activeDbId && !state.dbs.find((d) => d.db_id === state.activeDbId)) {
    state.activeDbId = null;
  }
  if (!state.activeDbId && state.dbs.length > 0) {
    state.activeDbId = state.dbs[0].db_id;
  }
  renderDbList();
}

async function selectDb(dbId) {
  state.activeDbId = dbId;
  renderDbList();
  $("schema").innerHTML = "";
  $("results").innerHTML = "";
  setResultMeta("");
  setRunMeta("");
  setStatusDetail("");

  // Probe lock status (best-effort).
  try {
    const res = await api("/api/db/probe", { method: "POST", body: { db_id: dbId } });
    if (res.locked) {
      setConnStatus("Disconnected • locked/unavailable");
      const msg = res.error ? String(res.error) : "Unknown error";
      setStatusDetail(msg);
    } else {
      const db = currentDb();
      if (db && !db.connected) setConnStatus("Disconnected • available");
    }
  } catch (e) {
    console.warn(e);
  }
  updateButtons();
}

function renderTable(columns, rows) {
  const table = document.createElement("table");
  const thead = document.createElement("thead");
  const trh = document.createElement("tr");
  for (const c of columns) {
    const th = document.createElement("th");
    th.textContent = c;
    trh.appendChild(th);
  }
  thead.appendChild(trh);
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  for (const r of rows) {
    const tr = document.createElement("tr");
    for (const cell of r) {
      const td = document.createElement("td");
      td.textContent = cell === null || cell === undefined ? "" : String(cell);
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  return table;
}

async function connect({ snapshotIfLocked } = { snapshotIfLocked: false }) {
  const db = currentDb();
  if (!db) return;
  setRunMeta("");
  setResultMeta("");
  setStatusDetail("");
  $("results").innerHTML = "";
  $("schema").innerHTML = "";
  setConnStatus("Connecting…");

  try {
    await api("/api/db/connect", {
      method: "POST",
      body: { db_id: db.db_id, mode: "read_only", open_snapshot_if_locked: !!snapshotIfLocked },
    });
    await refreshDbList();
    setConnStatus("Connected (read-only)");
    await loadSchema();
  } catch (e) {
    setConnStatus("Disconnected");
    setStatusDetail(e.message);
    alert(e.message);
  }
  updateButtons();
}

async function disconnect() {
  const db = currentDb();
  if (!db) return;
  setConnStatus("Disconnecting…");
  setStatusDetail("");
  try {
    await api("/api/db/disconnect", { method: "POST", body: { db_id: db.db_id } });
    await refreshDbList();
    setConnStatus("Disconnected");
    $("schema").innerHTML = "";
  } catch (e) {
    setStatusDetail(e.message);
    alert(e.message);
  }
  updateButtons();
}

async function removeActiveDb() {
  const db = currentDb();
  if (!db) return;
  if (!confirm("Remove this DB from the list? (File will not be deleted)")) return;
  setStatusDetail("");
  try {
    // Ensure we drop any connection first.
    await api("/api/db/disconnect", { method: "POST", body: { db_id: db.db_id } });
  } catch (_) {
    // Ignore; we still want to remove the entry.
  }
  try {
    await api("/api/db/remove", { method: "POST", body: { db_id: db.db_id } });
    await refreshDbList();
    const next = currentDb();
    if (next) await selectDb(next.db_id);
  } catch (e) {
    setStatusDetail(e.message);
    alert(e.message);
  }
}

async function loadSchema() {
  const db = currentDb();
  if (!db) return;
  setRunMeta("Loading schema…");
  setStatusDetail("");
  try {
    const res = await api("/api/schema", { method: "POST", body: { db_id: db.db_id } });
    renderSchema(res.schema);
    setRunMeta("");
  } catch (e) {
    setRunMeta("");
    setStatusDetail(e.message);
    alert(e.message);
  }
}

async function loadColumns(tableSchema, tableName) {
  const db = currentDb();
  if (!db) return;
  const res = await api("/api/columns", {
    method: "POST",
    body: { db_id: db.db_id, table_schema: tableSchema, table_name: tableName },
  });
  return res.columns || [];
}

function renderSchema(schema) {
  const el = $("schema");
  el.innerHTML = "";
  if (!schema || !schema.schemas) {
    el.innerHTML = '<div class="muted">No schema.</div>';
    return;
  }
  const schemas = Object.keys(schema.schemas).sort();
  if (schemas.length === 0) {
    el.innerHTML = '<div class="muted">No tables found.</div>';
    return;
  }

  for (const s of schemas) {
    const box = document.createElement("div");
    box.className = "schema__schema";

    const title = document.createElement("div");
    title.className = "schema__schemaTitle";
    title.textContent = s;
    box.appendChild(title);

    const tables = schema.schemas[s].tables || [];
    for (const t of tables) {
      const row = document.createElement("div");
      row.className = "schema__table";
      row.textContent = `${t.name} (${t.type})`;
      row.onclick = async () => {
        $("sql").value = `select * from "${s}"."${t.name}" limit 100;`;
        $("sql").focus();
        try {
          const cols = await loadColumns(s, t.name);
          const rendered = cols.map((c) => `${c.name}: ${c.type}${c.nullable ? "" : " (not null)"}`).join(", ");
          setStatusDetail(rendered ? `Columns: ${rendered}` : "");
        } catch (e) {
          setStatusDetail(e.message);
        }
      };
      box.appendChild(row);
    }
    el.appendChild(box);
  }
}

async function runQuery() {
  const db = currentDb();
  if (!db) return;
  const sql = $("sql").value || "";
  const maxRows = parseInt($("maxRows").value || "1000", 10);

  setRunMeta("Running…");
  setResultMeta("");
  $("results").innerHTML = "";

  try {
    const res = await api("/api/query", { method: "POST", body: { db_id: db.db_id, sql, max_rows: maxRows } });
    const cols = res.columns || [];
    const rows = res.rows || [];

    if (cols.length === 0) {
      $("results").innerHTML = '<div class="muted">OK (no result set)</div>';
      setResultMeta("");
    } else {
      $("results").appendChild(renderTable(cols, rows));
      setResultMeta(`${rows.length} rows • ${cols.length} cols${res.truncated ? " (truncated)" : ""}`);
    }
    setRunMeta(`${res.elapsed_ms} ms`);
  } catch (e) {
    setRunMeta("");
    alert(e.message);
  }
}

async function openBrowseDialog() {
  const dlg = $("dlgBrowse");
  dlg.showModal();
  await ensureRoots();
  const root = $("rootSelect").value || state.roots[0];
  await browseTo(root);
}

async function ensureRoots() {
  if (state.roots.length > 0) return;
  const res = await api("/api/fs/roots");
  state.roots = res.roots || [];
  const sel = $("rootSelect");
  sel.innerHTML = "";
  for (const r of state.roots) {
    const opt = document.createElement("option");
    opt.value = r;
    opt.textContent = r;
    sel.appendChild(opt);
  }
}

async function ensureRootsForSelect(selectEl) {
  await ensureRoots();
  selectEl.innerHTML = "";
  for (const r of state.roots) {
    const opt = document.createElement("option");
    opt.value = r;
    opt.textContent = r;
    selectEl.appendChild(opt);
  }
}

async function browseTo(path) {
  const res = await api(`/api/fs/list?path=${encodeURIComponent(path)}`);
  state.browsePath = res.path;
  state.browseParent = res.parent;
  $("browsePath").textContent = res.path;
  $("btnUp").disabled = !res.parent;

  const list = $("browseList");
  list.innerHTML = "";

  for (const e of res.entries || []) {
    const item = document.createElement("div");
    item.className = "item";
    const title = document.createElement("div");
    title.className = "item__title";
    title.textContent = e.name;
    const sub = document.createElement("div");
    sub.className = "item__sub";
    sub.textContent = e.type === "dir" ? "Directory" : "DuckDB file";
    const left = document.createElement("div");
    left.appendChild(title);
    left.appendChild(sub);
    const meta = document.createElement("div");
    meta.className = "item__meta";
    meta.textContent = e.type === "dir" ? "open" : "add";
    item.appendChild(left);
    item.appendChild(meta);

    item.onclick = async () => {
      if (e.type === "dir") {
        await browseTo(e.path);
      } else {
        await addDb(e.path);
      }
    };
    list.appendChild(item);
  }
}

async function addDb(path) {
  try {
    const res = await api("/api/db/add", { method: "POST", body: { path } });
    await refreshDbList();
    await selectDb(res.db.db_id);
  } catch (e) {
    alert(e.message);
  }
}

// ---------------- Docs (markdown viewer) ----------------

async function initDocsRoots() {
  const res = await api("/api/fs/roots");
  state.docs.roots = res.roots || [];
  const sel = $("docsRoot");
  if (!sel) return;
  sel.innerHTML = "";
  for (const r of state.docs.roots) {
    const opt = document.createElement("option");
    opt.value = r;
    opt.textContent = r;
    sel.appendChild(opt);
  }
  const saved = lsGet("docs.root", "");
  const root = saved && state.docs.roots.includes(saved) ? saved : state.docs.roots[0];
  if (root) {
    sel.value = root;
    $("docsRootPath").value = root;
    await docsLoadTree(root);
  }
}

function _filterTree(node, q) {
  q = (q || "").trim().toLowerCase();
  if (!q) return node;
  if (!node) return null;
  const name = String(node.name || "").toLowerCase();
  if (node.type === "file") {
    return name.includes(q) ? node : null;
  }
  const kids = (node.children || []).map((c) => _filterTree(c, q)).filter(Boolean);
  if (name.includes(q) || kids.length) return { ...node, children: kids };
  return null;
}

function _docsOpenKey(root) {
  return `docs.openDirs:${String(root || "")}`;
}

function _loadDocsOpenDirs(root) {
  try {
    const raw = lsGet(_docsOpenKey(root), "[]");
    const arr = JSON.parse(raw);
    if (Array.isArray(arr)) return new Set(arr.map(String));
  } catch (_) {
    // ignore
  }
  return new Set();
}

function _saveDocsOpenDirs(root, set) {
  try {
    const arr = Array.from(set || []);
    lsSet(_docsOpenKey(root), JSON.stringify(arr));
  } catch (_) {
    // ignore
  }
}

function _ensureFileAncestorsOpen(filePath) {
  const root = String(state.docs.root || "");
  if (!root) return;
  let cur = _pathDir(String(filePath || ""));
  const next = new Set(state.docs.openDirs || []);
  // Walk upwards and add ancestors until we reach root.
  while (cur && cur.length >= root.length) {
    next.add(cur);
    if (cur === root) break;
    const p = _pathDir(cur);
    if (p === cur) break;
    cur = p;
  }
  state.docs.openDirs = next;
  _saveDocsOpenDirs(root, next);
}

async function docsLoadTree(root) {
  const res = await api(`/api/md/tree?root=${encodeURIComponent(root)}&max_depth=10&max_nodes=4000`);
  state.docs.root = res.root;
  state.docs.tree = res.tree;
  state.docs.openDirs = _loadDocsOpenDirs(res.root);
  lsSet("docs.root", res.root);
  if ($("docsPath")) $("docsPath").textContent = res.root || "";
  if ($("docsStatus")) $("docsStatus").textContent = res.stats && res.stats.truncated ? "Tree truncated (cap hit)" : "Tree loaded";
  if ($("btnDocsRefresh")) $("btnDocsRefresh").disabled = false;
  if ($("btnDocsUp")) $("btnDocsUp").disabled = !res.root || res.root === "/" || res.root.length < 2;
  renderDocsTree();
}

function renderDocsTree() {
  const el = $("docsList");
  if (!el) return;
  const prevScroll = el.scrollTop;
  el.innerHTML = "";
  const q = $("docsSearch") ? $("docsSearch").value : "";
  const root = _filterTree(state.docs.tree, q);
  if (!root) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.textContent = "No matches.";
    el.appendChild(empty);
    return;
  }

  const forceOpen = !!String(q || "").trim();

  const renderNode = (node, depth) => {
    if (node.type === "file") {
      const item = document.createElement("div");
      item.className = "item" + (node.path === state.docs.activePath ? " item--active" : "");
      item.style.paddingLeft = `${10 + depth * 12}px`;
      item.title = node.path || node.name || "";
      const left = document.createElement("div");
      left.style.flex = "1";
      left.style.minWidth = "0";
      const title = document.createElement("div");
      title.className = "item__title";
      title.textContent = node.name;
      left.appendChild(title);
      item.appendChild(left);
      const meta = document.createElement("div");
      meta.className = "item__meta";
      meta.textContent = "md";
      item.appendChild(meta);
      item.onclick = () => openMarkdown(node.path).catch((err) => alert(err.message));
      return item;
    }

    const details = document.createElement("details");
    details.className = "tree__dir";
    details.open = depth === 0 || forceOpen || (state.docs.openDirs && state.docs.openDirs.has(node.path));

    const summary = document.createElement("summary");
    summary.className = "tree__summary";
    summary.style.paddingLeft = `${6 + depth * 12}px`;
    summary.textContent = node.name || "(dir)";
    summary.title = node.path || node.name || "";
    details.appendChild(summary);
    details.ontoggle = () => {
      const open = !!details.open;
      const next = new Set(state.docs.openDirs || []);
      if (open) next.add(node.path);
      else next.delete(node.path);
      state.docs.openDirs = next;
      _saveDocsOpenDirs(state.docs.root, next);
    };

    const kids = node.children || [];
    if (!kids.length) {
      const empty = document.createElement("div");
      empty.className = "muted";
      empty.style.paddingLeft = `${22 + depth * 12}px`;
      empty.textContent = "empty";
      details.appendChild(empty);
    } else {
      for (const c of kids) details.appendChild(renderNode(c, depth + 1));
    }
    return details;
  };

  el.appendChild(renderNode(root, 0));
  el.scrollTop = prevScroll;
}

function renderDocsToc(toc) {
  const el = $("docsToc");
  if (!el) return;
  el.innerHTML = "";
  toc = toc || [];
  if (!toc.length) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.textContent = "No headings.";
    el.appendChild(empty);
    return;
  }
  for (const h of toc) {
    const item = document.createElement("div");
    item.className = "item";
    const left = document.createElement("div");
    const title = document.createElement("div");
    title.className = "item__title";
    title.textContent = h.text || "";
    title.style.fontWeight = "700";
    title.style.fontSize = "12px";
    title.style.paddingLeft = `${Math.max(0, (Number(h.level || 1) - 1) * 10)}px`;
    left.appendChild(title);
    item.appendChild(left);
    item.onclick = () => {
      const node = document.getElementById(h.id);
      if (node) node.scrollIntoView({ behavior: "smooth", block: "start" });
    };
    el.appendChild(item);
  }
}

function _slugify(text) {
  return String(text || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function _pathDir(p) {
  const s = String(p || "");
  const i = s.lastIndexOf("/");
  return i >= 0 ? s.slice(0, i) : s;
}

function _joinPath(baseDir, rel) {
  // Minimal unix path join + normalize for ../
  const parts = (baseDir + "/" + rel).split("/").filter((x) => x && x !== ".");
  const out = [];
  for (const p of parts) {
    if (p === "..") out.pop();
    else out.push(p);
  }
  return "/" + out.join("/");
}

function _rewriteMarkdownLinks(contentEl, baseDir) {
  // Images
  for (const img of contentEl.querySelectorAll("img")) {
    const src = img.getAttribute("src") || "";
    if (!src || src.startsWith("http:") || src.startsWith("https:") || src.startsWith("data:")) continue;
    const abs = src.startsWith("/") ? src : _joinPath(baseDir, src);
    img.setAttribute("src", `/api/jobs/file?path=${encodeURIComponent(abs)}`); // reuse existing safe root gating
  }
  // Anchors
  for (const a of contentEl.querySelectorAll("a")) {
    const href = a.getAttribute("href") || "";
    if (!href) continue;
    if (href.startsWith("#")) continue;
    if (href.startsWith("http:") || href.startsWith("https:")) continue;
    const abs = href.startsWith("/") ? href : _joinPath(baseDir, href);
    if (abs.toLowerCase().endsWith(".md")) {
      a.onclick = (ev) => {
        ev.preventDefault();
        openMarkdown(abs).catch((err) => alert(err.message));
      };
    } else {
      a.setAttribute("href", `/api/jobs/file?path=${encodeURIComponent(abs)}`);
      a.setAttribute("target", "_blank");
      a.setAttribute("rel", "noreferrer");
    }
  }
}

async function openMarkdown(path) {
  const res = await api("/api/md/render", { method: "POST", body: { path } });
  state.docs.activePath = res.path;
  lsSet("docs.lastPath", res.path);
  if ($("docsTitle")) $("docsTitle").textContent = res.path;
  const content = $("docsContent");
  if (!content) return;
  content.innerHTML = res.html || "";

  // Add ids to headings based on TOC ids.
  const toc = res.toc || [];
  const used = new Set(Array.from(content.querySelectorAll("[id]")).map((n) => n.id));
  for (const h of toc) {
    if (!h.text) continue;
    let id = h.id || _slugify(h.text);
    if (!id) continue;
    let k = 1;
    while (used.has(id)) {
      k += 1;
      id = `${h.id || _slugify(h.text)}-${k}`;
    }
    // find first matching heading text without id
    const nodes = content.querySelectorAll(`h${h.level || 2}`);
    for (const n of nodes) {
      if (!n.id && (n.textContent || "").trim() === String(h.text).trim()) {
        n.id = id;
        used.add(id);
        break;
      }
    }
  }
  renderDocsToc(toc);
  _ensureFileAncestorsOpen(res.path);
  renderDocsTree();
  // Keep selection visible (without forcing scroll to top).
  try {
    const el = $("docsList");
    const active = el ? el.querySelector(".item--active") : null;
    if (active && active.scrollIntoView) active.scrollIntoView({ block: "nearest" });
  } catch (_) {
    // ignore
  }

  // Wire "open raw"
  const btn = $("btnDocsOpenExternal");
  if (btn) {
    btn.disabled = false;
    btn.onclick = () => window.open(`/api/jobs/file?path=${encodeURIComponent(res.path)}`, "_blank");
  }

  _rewriteMarkdownLinks(content, res.base_dir || _pathDir(res.path));
}

function setTab(tab) {
  state.activeTab = tab;
  const isDuckdb = tab === "duckdb";
  const isJobs = tab === "jobs";
  const isDocs = tab === "docs";
  $("pageDuckdb").style.display = isDuckdb ? "" : "none";
  $("pageJobs").style.display = isJobs ? "" : "none";
  if ($("pageDocs")) $("pageDocs").style.display = isDocs ? "" : "none";
  $("btnTabDuckdb").classList.toggle("btn--tab-active", isDuckdb);
  $("btnTabJobs").classList.toggle("btn--tab-active", isJobs);
  if ($("btnTabDocs")) $("btnTabDocs").classList.toggle("btn--tab-active", isDocs);
  updateButtons();
}
function _svgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}

function jobsArtifactsRoot() {
  return $("jobsArtifactsRoot").value || state.jobs.artifactsRoot || null;
}

async function refreshArtifactsRoots() {
  const res = await api("/api/jobs/artifacts_roots");
  state.jobs.artifactsRoots = res.artifacts_roots || [];
  const sel = $("jobsArtifactsRoot");
  sel.innerHTML = "";
  for (const p of state.jobs.artifactsRoots) {
    const opt = document.createElement("option");
    opt.value = p;
    opt.textContent = p;
    sel.appendChild(opt);
  }
  const saved = lsGet("jobs.artifactsRoot", "");
  if (!state.jobs.artifactsRoot && saved) state.jobs.artifactsRoot = saved;
  if (!state.jobs.artifactsRoot && state.jobs.artifactsRoots.length > 0) {
    state.jobs.artifactsRoot = state.jobs.artifactsRoots[0];
    sel.value = state.jobs.artifactsRoot;
  } else if (state.jobs.artifactsRoot) {
    sel.value = state.jobs.artifactsRoot;
  }
  const ar = jobsArtifactsRoot();
  $("jobsStatus").textContent = ar ? ar : "No artifacts root selected";
}

function renderJobsList() {
  // Kept for older callsites; manifest table is now the primary job browser.
  renderManifestTable();
}

async function refreshRecentJobs() {
  const ar = jobsArtifactsRoot();
  if (!ar) throw new Error("Select an artifacts root first");
  $("jobsStatus").textContent = `Loading recent from ${ar}…`;
  const res = await api(`/api/jobs/recent?artifacts_root=${encodeURIComponent(ar)}&limit=120`);
  const jobs = res.jobs || [];
  state.jobs.manifestTotal = 0;
  state.jobs.manifestOffset = 0;
  state.jobs.list = jobs.map((j) => ({
    job_id: j.job_id,
    status: j.status,
    label: "",
    strategy_id: "",
    build_id: "",
    params_id: "",
    scenario_id: "",
    tags: [],
    headline: j.headline || {},
  }));
  renderManifestTable();
  $("jobsStatus").textContent = `Recent jobs • ${ar}`;
}

async function refreshManifestSummary() {
  const ar = jobsArtifactsRoot();
  const mp = ($("jobsManifestPath").value || "").trim();
  if (!ar || !mp) return;
  $("manifestError").textContent = "";
  const res = await api("/api/jobs/manifest/summary", { method: "POST", body: { manifest_path: mp, artifacts_root: ar } });
  const box = $("manifestSummary");
  box.style.display = "";
  const total = res.total || 0;
  const c = res.counts || {};
  const ok = c.ok || 0;
  const running = c.running || 0;
  const error = c.error || 0;
  const remaining = c.remaining || 0;
  const pct = total ? Math.round((ok / total) * 1000) / 10 : 0;
  $("manifestProgressBar").style.width = `${pct}%`;
  $("manifestCounts").textContent = `ok=${ok}  running=${running}  error=${error}  remaining=${remaining}  total=${total}`;
  if ($("manifestRemainingCount")) $("manifestRemainingCount").textContent = `(${remaining})`;
  const eta = res.eta_seconds;
  if (eta !== null && eta !== undefined) {
    const mins = Math.max(0, Math.round(Number(eta) / 60));
    $("manifestEta").textContent = `ETA ~${mins} min`;
  } else {
    $("manifestEta").textContent = "ETA n/a";
  }
  const recent = res.recent_completed || [];
  $("manifestRecent").textContent = recent.length ? `recent: ${recent.join(", ")}` : "";
}

function renderManifestList(elId, items, { kind } = { kind: "" }) {
  const el = $(elId);
  el.innerHTML = "";
  if (!items || !items.length) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.textContent = "—";
    el.appendChild(empty);
    return;
  }
  for (const it of items) {
    const item = document.createElement("div");
    item.className = "item";
    if (kind === "running" && it.health && it.health.stalled) item.classList.add("item--warn");

    const left = document.createElement("div");
    const title = document.createElement("div");
    title.className = "item__title";
    title.textContent = it.label ? it.label : it.job_id;
    left.appendChild(title);

    const sub = document.createElement("div");
    sub.className = "item__sub";
    if (kind === "running" && it.health) {
      const idle = it.health.idle_seconds != null ? Math.round(it.health.idle_seconds) : null;
      const age = it.health.age_seconds != null ? Math.round(it.health.age_seconds) : null;
      const parts = [];
      if (it.health.stalled) parts.push("stalled");
      if (idle != null) parts.push(`idle=${idle}s`);
      if (age != null) parts.push(`age=${age}s`);
      sub.textContent = parts.join(" • ");
    } else {
      sub.textContent = (it.tags && it.tags.length) ? it.tags.join(" ") : "";
    }
    left.appendChild(sub);

    const meta = document.createElement("div");
    meta.className = chipClass(it.status);
    meta.textContent = it.status === "error_or_incomplete" ? "error" : it.status;

    item.appendChild(left);
    item.appendChild(meta);
    item.onclick = () => selectJob(it.job_id).catch((e) => alert(e.message));
    el.appendChild(item);
  }
}

async function refreshManifestOverview() {
  const ar = jobsArtifactsRoot();
  const mp = ($("jobsManifestPath").value || "").trim();
  if (!ar || !mp) return;
  try {
    const res = await api("/api/jobs/manifest/overview", {
      method: "POST",
      body: {
        manifest_path: mp,
        artifacts_root: ar,
        stalled_after_seconds: 600,
        limit_running: 15,
        limit_remaining: 5,
        limit_errors: 15,
        include_stderr_tail: false,
      },
    });
    const lists = res.lists || {};
    renderManifestList("manifestRunning", lists.running || [], { kind: "running" });
    renderManifestList("manifestRemaining", lists.remaining || [], { kind: "remaining" });
    renderManifestList("manifestErrors", lists.errors || [], { kind: "errors" });
    $("manifestError").textContent = "";
  } catch (e) {
    // Make failures visible; otherwise it looks like the UI is "doing nothing".
    if ($("manifestError")) $("manifestError").textContent = `overview error: ${e.message || String(e)}`;
  }
}

async function hydrateHeadlinesForVisible() {
  const ar = jobsArtifactsRoot();
  if (!ar) return;
  const ids = (state.jobs.list || []).slice(0, 250).map((j) => j.job_id);
  if (!ids.length) return;
  const res = await api("/api/jobs/headlines", { method: "POST", body: { artifacts_root: ar, job_ids: ids } });
  const map = res.headlines || {};
  for (const j of state.jobs.list) {
    if (map[j.job_id]) j.headline = map[j.job_id];
  }
  renderJobsList();
}

async function loadManifestPage({ resetOffset } = { resetOffset: false }) {
  const ar = jobsArtifactsRoot();
  if (!ar) throw new Error("Select an artifacts root first");
  const mp = ($("jobsManifestPath").value || "").trim();
  if (!mp) throw new Error("Manifest path is required");
  lsSet("jobs.artifactsRoot", ar);
  lsSet("jobs.manifestPath", mp);

  if (resetOffset) state.jobs.manifestOffset = 0;
  const offset = state.jobs.manifestOffset || 0;
  const limit = state.jobs.pageLimit || 200;

  $("jobsStatus").textContent = "Loading manifest…";
  const res = await api("/api/jobs/manifest/list", {
    method: "POST",
    body: { manifest_path: mp, artifacts_root: ar, offset, limit },
  });
  state.jobs.manifestTotal = res.total || 0;
  state.jobs.list = (res.jobs || []).map((j) => ({ ...j, headline: {} }));
  state.jobs.activeJobId = null;
  if ($("manifestTitle")) $("manifestTitle").textContent = mp;
  if ($("manifestRemainingDetails")) $("manifestRemainingDetails").open = false;
  renderManifestTable();
  $("jobsStatus").textContent = `Manifest loaded • ${ar}`;

  $("btnJobsPrev").disabled = offset <= 0;
  $("btnJobsNext").disabled = offset + limit >= (state.jobs.manifestTotal || 0);
  if ($("btnManifestPrevR")) $("btnManifestPrevR").disabled = offset <= 0;
  if ($("btnManifestNextR")) $("btnManifestNextR").disabled = offset + limit >= (state.jobs.manifestTotal || 0);

  await refreshManifestSummary().catch(() => {});
  await refreshManifestOverview().catch(() => {});
  await hydrateHeadlinesForVisible().catch(() => {});
}

function setJobView(view) {
  const tabs = ["Overview", "Params", "Logs", "Files"];
  for (const t of tabs) {
    $("tab" + t).classList.toggle("tab--active", t.toLowerCase() === view);
    $("jobView" + t).style.display = t.toLowerCase() === view ? "" : "none";
  }
}

function renderCards(summary) {
  const el = $("jobCards");
  el.innerHTML = "";
  const cards = [
    { k: "ROI", v: summary && summary.roi !== undefined ? fmtPct(summary.roi) : "" },
    { k: "Net", v: summary && summary.netProfit !== undefined ? fmtNum(summary.netProfit, { digits: 2 }) : "" },
    { k: "PF", v: summary && summary.profitFactor !== undefined ? fmtNum(summary.profitFactor, { digits: 2 }) : "" },
    { k: "Trades", v: summary && summary.totalTrades !== undefined ? String(summary.totalTrades) : "" },
    { k: "MaxEqDD%", v: summary && summary.maxEquityDrawdownPercent !== undefined ? fmtPct(summary.maxEquityDrawdownPercent) : "" },
    { k: "Symbol", v: summary && summary.symbol ? String(summary.symbol) : "" },
    { k: "Period", v: summary && summary.period ? String(summary.period) : "" },
    { k: "cBot", v: summary && summary.cBotName ? String(summary.cBotName) : "" },
  ];
  for (const c of cards) {
    const box = document.createElement("div");
    box.className = "card";
    const l = document.createElement("div");
    l.className = "card__label";
    l.textContent = c.k;
    const v = document.createElement("div");
    v.className = "card__value";
    v.textContent = c.v || "—";
    box.appendChild(l);
    box.appendChild(v);
    el.appendChild(box);
  }
}

function renderParams(params) {
  const el = $("jobParams");
  el.innerHTML = "";
  if (!params) {
    el.innerHTML = '<div class="muted">No resolved_params.json</div>';
    return;
  }
  const keys = Object.keys(params).sort((a, b) => a.localeCompare(b));
  for (const k of keys) {
    const dk = document.createElement("div");
    dk.className = "kv__k";
    dk.textContent = k;
    const dv = document.createElement("div");
    dv.className = "kv__v";
    dv.textContent = String(params[k]);
    el.appendChild(dk);
    el.appendChild(dv);
  }
}

function renderFiles(files) {
  const el = $("jobFiles");
  el.innerHTML = "";
  if (!files || !files.length) {
    el.innerHTML = '<div class="muted">No files</div>';
    return;
  }
  for (const f of files) {
    const item = document.createElement("div");
    item.className = "item";
    const left = document.createElement("div");
    const title = document.createElement("div");
    title.className = "item__title";
    title.textContent = f.name;
    const sub = document.createElement("div");
    sub.className = "item__sub";
    sub.textContent = f.path;
    left.appendChild(title);
    left.appendChild(sub);
    const meta = document.createElement("div");
    meta.className = "item__meta";
    meta.textContent = "open";
    item.appendChild(left);
    item.appendChild(meta);
    item.onclick = () => {
      window.open(`/api/jobs/file?path=${encodeURIComponent(f.path)}`, "_blank");
    };
    el.appendChild(item);
  }
}

function renderEquityChart(points) {
  // Legacy entrypoint; replaced by interactive chart implementation below.
  if (window.__equityChart) {
    window.__equityChart.setPoints(points || []);
    return;
  }
}

function initEquityChart() {
  const svg = $("equityChart");
  if (!svg) return null;
  const container = svg.parentElement;
  if (!container) return null;

  const NS = "http://www.w3.org/2000/svg";
  const padTop = 10;
  const padRight = 10;
  const padBottom = 26;
  const padLeft = 64;

  const state = {
    points: [],
    // domain (x = timestamp ms)
    fitX0: null,
    fitX1: null,
    x0: null,
    x1: null,
    dragging: false,
    dragClientX: 0,
    dragX0: 0,
    dragX1: 0,
    // last render mapping
    w: 800,
    h: 260,
    ymin: 0,
    ymax: 1,
    visible: [],
    hover: null, // {t,b}
  };

  function setMeta(text) {
    const el = $("chartMeta");
    if (el) el.textContent = text || "";
  }

  function setViewBox(w, h) {
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.setAttribute("width", "100%");
    svg.setAttribute("height", "100%");
  }

  function fmtDate(tsMs) {
    try {
      const d = new Date(tsMs);
      if (Number.isNaN(d.getTime())) return "";
      // If zoomed far in, include time; otherwise date only.
      return d.toISOString().replace("T", " ").replace("Z", "");
    } catch (_) {
      return "";
    }
  }

  function fmtShortDate(tsMs, spanMs) {
    const d = new Date(tsMs);
    if (Number.isNaN(d.getTime())) return "";
    const yyyy = d.getUTCFullYear();
    const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
    const dd = String(d.getUTCDate()).padStart(2, "0");
    const hh = String(d.getUTCHours()).padStart(2, "0");
    const mi = String(d.getUTCMinutes()).padStart(2, "0");
    if (spanMs <= 6 * 3600_000) return `${hh}:${mi}`;
    if (spanMs <= 5 * 24 * 3600_000) return `${mm}-${dd} ${hh}:${mi}`;
    return `${yyyy}-${mm}-${dd}`;
  }

  function niceTicks(min, max, targetCount) {
    // returns tick values between min/max (inclusive)
    if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return [min, max];
    const span = max - min;
    const rough = span / Math.max(1, targetCount);
    const pow10 = Math.pow(10, Math.floor(Math.log10(rough)));
    const steps = [1, 2, 5, 10];
    let step = pow10;
    for (const s of steps) {
      const cand = s * pow10;
      if (cand >= rough) {
        step = cand;
        break;
      }
    }
    const start = Math.ceil(min / step) * step;
    const out = [];
    for (let v = start; v <= max + 1e-9; v += step) out.push(v);
    // ensure endpoints if close
    if (!out.length) return [min, max];
    return out;
  }

  function xTicks(x0, x1, target) {
    // heuristic: choose ticks in seconds/minutes/hours/days
    const span = x1 - x0;
    const approx = span / Math.max(1, target);
    const steps = [
      60_000,
      5 * 60_000,
      15 * 60_000,
      30 * 60_000,
      60 * 60_000,
      2 * 60 * 60_000,
      6 * 60 * 60_000,
      12 * 60 * 60_000,
      24 * 60 * 60_000,
      2 * 24 * 60 * 60_000,
      7 * 24 * 60 * 60_000,
      14 * 24 * 60 * 60_000,
      30 * 24 * 60 * 60_000,
    ];
    let step = steps[0];
    for (const s of steps) {
      if (s >= approx) {
        step = s;
        break;
      }
      step = s;
    }
    const start = Math.ceil(x0 / step) * step;
    const out = [];
    for (let t = start; t <= x1 + 1e-9; t += step) out.push(t);
    return out;
  }

  function fit() {
    const xs = state.points.map((p) => Number(p.t)).filter(Number.isFinite);
    if (!xs.length) {
      state.fitX0 = state.fitX1 = state.x0 = state.x1 = null;
      render();
      return;
    }
    state.fitX0 = Math.min(...xs);
    state.fitX1 = Math.max(...xs);
    state.x0 = state.fitX0;
    state.x1 = state.fitX1;
    render();
  }

  function reset() {
    state.x0 = state.fitX0;
    state.x1 = state.fitX1;
    render();
  }

  function clampDomain() {
    if (state.fitX0 == null || state.fitX1 == null || state.x0 == null || state.x1 == null) return;
    const minSpan = Math.max(60_000, (state.fitX1 - state.fitX0) / 500); // at least 1m or ~0.2%
    let x0 = state.x0;
    let x1 = state.x1;
    if (x1 - x0 < minSpan) {
      const mid = (x0 + x1) / 2;
      x0 = mid - minSpan / 2;
      x1 = mid + minSpan / 2;
    }
    if (x0 < state.fitX0) {
      const d = state.fitX0 - x0;
      x0 += d;
      x1 += d;
    }
    if (x1 > state.fitX1) {
      const d = x1 - state.fitX1;
      x0 -= d;
      x1 -= d;
    }
    state.x0 = Math.max(state.fitX0, x0);
    state.x1 = Math.min(state.fitX1, x1);
  }

  function visiblePoints() {
    if (state.x0 == null || state.x1 == null) return [];
    const x0 = state.x0;
    const x1 = state.x1;
    const out = [];
    for (const p of state.points) {
      const t = Number(p.t);
      if (!Number.isFinite(t)) continue;
      if (t < x0 || t > x1) continue;
      const b = Number(p.balance);
      if (!Number.isFinite(b)) continue;
      out.push({ t, b });
    }
    return out;
  }

  function render() {
    const w = Math.max(300, Math.floor(container.clientWidth || 800));
    const h = Math.max(160, Math.floor(container.clientHeight || 260));
    setViewBox(w, h);
    svg.innerHTML = "";
    state.w = w;
    state.h = h;

    if (!state.points.length) {
      const t = document.createElementNS(NS, "text");
      t.setAttribute("x", "16");
      t.setAttribute("y", "26");
      t.setAttribute("fill", "#475569");
      t.setAttribute("font-size", "14");
      t.textContent = "No equity points";
      svg.appendChild(t);
      setMeta("");
      return;
    }

    if (state.x0 == null || state.x1 == null) {
      fit();
      return;
    }
    clampDomain();

    const pts = visiblePoints();
    state.visible = pts;
    if (!pts.length) {
      const t = document.createElementNS(NS, "text");
      t.setAttribute("x", "16");
      t.setAttribute("y", "26");
      t.setAttribute("fill", "#475569");
      t.setAttribute("font-size", "14");
      t.textContent = "No points in view (reset).";
      svg.appendChild(t);
      setMeta("");
      return;
    }

    const ys = pts.map((p) => p.b);
    const ymin = Math.min(...ys);
    const ymax = Math.max(...ys);
    state.ymin = ymin;
    state.ymax = ymax;
    const x0 = state.x0;
    const x1 = state.x1;

    const sx = (x) => padLeft + ((x - x0) / Math.max(1, x1 - x0)) * (w - padLeft - padRight);
    const sy = (y) => h - padBottom - ((y - ymin) / Math.max(1e-9, ymax - ymin)) * (h - padTop - padBottom);

    // axes + grid
    const grid = document.createElementNS(NS, "g");
    const xTickVals = xTicks(x0, x1, 6);
    const yTickVals = niceTicks(ymin, ymax, 4);

    for (const xt of xTickVals) {
      const x = sx(xt);
      const ln = document.createElementNS(NS, "line");
      ln.setAttribute("x1", x);
      ln.setAttribute("x2", x);
      ln.setAttribute("y1", padTop);
      ln.setAttribute("y2", h - padBottom);
      ln.setAttribute("stroke", "rgba(148,163,184,0.22)");
      ln.setAttribute("stroke-width", "1");
      grid.appendChild(ln);
    }
    for (const yt of yTickVals) {
      const y = sy(yt);
      const ln = document.createElementNS(NS, "line");
      ln.setAttribute("x1", padLeft);
      ln.setAttribute("x2", w - padRight);
      ln.setAttribute("y1", y);
      ln.setAttribute("y2", y);
      ln.setAttribute("stroke", "rgba(148,163,184,0.22)");
      ln.setAttribute("stroke-width", "1");
      grid.appendChild(ln);
    }
    svg.appendChild(grid);

    const axes = document.createElementNS(NS, "g");
    // x axis
    const xAxis = document.createElementNS(NS, "line");
    xAxis.setAttribute("x1", padLeft);
    xAxis.setAttribute("x2", w - padRight);
    xAxis.setAttribute("y1", h - padBottom);
    xAxis.setAttribute("y2", h - padBottom);
    xAxis.setAttribute("stroke", "rgba(15,23,42,0.4)");
    xAxis.setAttribute("stroke-width", "1");
    axes.appendChild(xAxis);
    // y axis
    const yAxis = document.createElementNS(NS, "line");
    yAxis.setAttribute("x1", padLeft);
    yAxis.setAttribute("x2", padLeft);
    yAxis.setAttribute("y1", padTop);
    yAxis.setAttribute("y2", h - padBottom);
    yAxis.setAttribute("stroke", "rgba(15,23,42,0.4)");
    yAxis.setAttribute("stroke-width", "1");
    axes.appendChild(yAxis);

    const spanMs = x1 - x0;
    for (const xt of xTickVals) {
      const x = sx(xt);
      const t = document.createElementNS(NS, "text");
      t.setAttribute("x", x);
      t.setAttribute("y", h - 8);
      t.setAttribute("text-anchor", "middle");
      t.setAttribute("fill", "rgba(71,85,105,0.9)");
      t.setAttribute("font-size", "11");
      t.textContent = fmtShortDate(xt, spanMs);
      axes.appendChild(t);
    }
    for (const yt of yTickVals) {
      const y = sy(yt);
      const t = document.createElementNS(NS, "text");
      t.setAttribute("x", padLeft - 8);
      t.setAttribute("y", y + 4);
      t.setAttribute("text-anchor", "end");
      t.setAttribute("fill", "rgba(71,85,105,0.9)");
      t.setAttribute("font-size", "11");
      t.textContent = fmtNum(yt, { digits: 0 });
      axes.appendChild(t);
    }
    svg.appendChild(axes);

    // equity path
    let d = "";
    for (let i = 0; i < pts.length; i++) {
      const x = pts[i].t;
      const y = pts[i].b;
      d += `${d ? "L" : "M"}${sx(x).toFixed(2)},${sy(y).toFixed(2)} `;
    }
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", d.trim());
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "rgba(37, 99, 235, 0.9)");
    path.setAttribute("stroke-width", "2");
    svg.appendChild(path);

    // crosshair overlay
    const ch = document.createElementNS(NS, "g");
    ch.setAttribute("id", "crosshair");
    const vln = document.createElementNS(NS, "line");
    const hln = document.createElementNS(NS, "line");
    const dot = document.createElementNS(NS, "circle");
    const label = document.createElementNS(NS, "text");

    vln.setAttribute("stroke", "rgba(15,23,42,0.35)");
    vln.setAttribute("stroke-width", "1");
    hln.setAttribute("stroke", "rgba(15,23,42,0.18)");
    hln.setAttribute("stroke-width", "1");
    dot.setAttribute("r", "3.5");
    dot.setAttribute("fill", "rgba(37, 99, 235, 0.95)");
    label.setAttribute("fill", "rgba(15,23,42,0.75)");
    label.setAttribute("font-size", "12");
    label.setAttribute("x", String(padLeft + 6));
    label.setAttribute("y", String(padTop + 14));
    ch.appendChild(vln);
    ch.appendChild(hln);
    ch.appendChild(dot);
    ch.appendChild(label);
    svg.appendChild(ch);

    // Apply current hover state
    if (state.hover) {
      const hx = sx(state.hover.t);
      const hy = sy(state.hover.b);
      vln.setAttribute("x1", hx);
      vln.setAttribute("x2", hx);
      vln.setAttribute("y1", padTop);
      vln.setAttribute("y2", h - padBottom);
      hln.setAttribute("x1", padLeft);
      hln.setAttribute("x2", w - padRight);
      hln.setAttribute("y1", hy);
      hln.setAttribute("y2", hy);
      dot.setAttribute("cx", hx);
      dot.setAttribute("cy", hy);
      label.textContent = `${fmtShortDate(state.hover.t, spanMs)}  balance=${fmtNum(state.hover.b, { digits: 2 })}`;
      ch.style.display = "";
    } else {
      ch.style.display = "none";
    }

    const span = Math.round((x1 - x0) / 1000);
    setMeta(`zoom: ${Math.round((state.fitX1 - state.fitX0) / Math.max(1, x1 - x0))}× • window: ${span}s`);
  }

  function setPoints(points) {
    state.points = Array.isArray(points) ? points : [];
    fit();
  }

  // interactions: wheel zoom (x), drag pan (x)
  svg.addEventListener(
    "wheel",
    (ev) => {
      if (state.x0 == null || state.x1 == null || state.fitX0 == null || state.fitX1 == null) return;
      ev.preventDefault();
      const rect = svg.getBoundingClientRect();
      const px = (ev.clientX - rect.left) / Math.max(1, rect.width);
      const focus = state.x0 + px * (state.x1 - state.x0);
      const factor = ev.deltaY > 0 ? 1.15 : 0.87;
      const span = (state.x1 - state.x0) * factor;
      state.x0 = focus - span * px;
      state.x1 = state.x0 + span;
      render();
    },
    { passive: false }
  );

  svg.addEventListener("mousedown", (ev) => {
    if (state.x0 == null || state.x1 == null) return;
    state.dragging = true;
    state.dragClientX = ev.clientX;
    state.dragX0 = state.x0;
    state.dragX1 = state.x1;
  });
  window.addEventListener("mousemove", (ev) => {
    if (!state.dragging) return;
    const rect = svg.getBoundingClientRect();
    const dx = ev.clientX - state.dragClientX;
    const dt = (-dx / Math.max(1, rect.width)) * (state.dragX1 - state.dragX0);
    state.x0 = state.dragX0 + dt;
    state.x1 = state.dragX1 + dt;
    render();
  });
  window.addEventListener("mouseup", () => {
    state.dragging = false;
  });
  svg.addEventListener("dblclick", () => reset());

  svg.addEventListener("mousemove", (ev) => {
    if (!state.visible || !state.visible.length || state.x0 == null || state.x1 == null) return;
    const rect = svg.getBoundingClientRect();
    const px = (ev.clientX - rect.left - padLeft) / Math.max(1, rect.width - padLeft - padRight);
    const tx = state.x0 + Math.max(0, Math.min(1, px)) * (state.x1 - state.x0);

    // nearest by time (linear scan is fine for <=400 points)
    let best = null;
    let bestD = Infinity;
    for (const p of state.visible) {
      const d = Math.abs(p.t - tx);
      if (d < bestD) {
        bestD = d;
        best = p;
      }
    }
    state.hover = best;
    render();
  });
  svg.addEventListener("mouseleave", () => {
    state.hover = null;
    render();
  });

  const fitBtn = $("btnChartFit");
  const resetBtn = $("btnChartReset");
  if (fitBtn) fitBtn.onclick = () => fit();
  if (resetBtn) resetBtn.onclick = () => reset();

  // resize observer
  const ro = new ResizeObserver(() => render());
  ro.observe(container);

  render();
  return { setPoints, fit, reset, render };
}

async function selectJob(jobId) {
  const ar = jobsArtifactsRoot();
  if (!ar) return;
  state.jobs.activeJobId = jobId;
  renderManifestTable();
  $("btnJobRefresh").disabled = false;
  $("jobDetailMeta").textContent = jobId;
  $("jobStatusChip").className = "chip chip--muted";
  $("jobStatusChip").textContent = "loading…";
  $("jobOverviewJson").textContent = "";
  $("stdoutBox").textContent = "";
  $("stderrBox").textContent = "";
  $("logsMeta").textContent = "";

  const includeDb = !!$("jobsDbEnrich").checked;
  const snapshot = !!$("jobsDbSnapshot").checked;
  const res = await api("/api/jobs/job", {
    method: "POST",
    body: { job_id: jobId, artifacts_root: ar, include_db: includeDb, open_snapshot_if_locked: snapshot, include_equity: true },
  });

  const job = res.job || {};
  $("jobStatusChip").className = chipClass(job.status);
  $("jobStatusChip").textContent = job.status || "unknown";
  renderCards(job.report_summary || job.headline || {});
  renderParams(job.resolved_params || null);
  renderFiles(job.files || []);
  if (!window.__equityChart) window.__equityChart = initEquityChart();
  if (window.__equityChart) window.__equityChart.setPoints(job.equity || []);

  $("stdoutBox").textContent = (job.tails && job.tails.stdout ? job.tails.stdout.join("\n") : "");
  $("stderrBox").textContent = (job.tails && job.tails.stderr ? job.tails.stderr.join("\n") : "");

  const tp = job.report_summary && job.report_summary.testingPeriod && job.report_summary.testingPeriod.formatted;
  $("jobOverviewMeta").textContent = tp ? String(tp) : "";
  $("jobOverviewJson").textContent = JSON.stringify(job.report_summary || job.headline || {}, null, 2);

  const reportHtml = (job.files || []).find((f) => f.name === "report.html");
  $("btnOpenReportHtml").disabled = !reportHtml;
  $("btnOpenReportHtml").onclick = () => {
    if (!reportHtml) return;
    window.open(`/api/jobs/file?path=${encodeURIComponent(reportHtml.path)}`, "_blank");
  };

  // enable log buttons
  const stdout = (job.files || []).find((f) => f.name === "stdout.log");
  const stderr = (job.files || []).find((f) => f.name === "stderr.log");
  $("btnTailStdout").disabled = !stdout;
  $("btnTailStderr").disabled = !stderr;
  $("btnTailStdout").onclick = () => tailFile(stdout && stdout.path, 160, $("stdoutBox"));
  $("btnTailStderr").onclick = () => tailFile(stderr && stderr.path, 160, $("stderrBox"));

  setJobView("overview");

  // cbotset path (in Params tab)
  const c = job.cbotset || {};
  const canonical = c.canonical || "";
  const used = c.used || "";
  const chosen = canonical || used || "";
  const input = $("cbotsetPath");
  const note = $("cbotsetPathNote");
  const btn = $("btnCopyCbotset");
  if (input) input.value = chosen;
  if (btn) btn.disabled = !chosen;
  if (note) {
    if (canonical && used && canonical !== used) {
      note.textContent = `used: ${used}`;
    } else if (used && !canonical) {
      note.textContent = "from job raw/meta.json";
    } else if (canonical) {
      note.textContent = "canonical: artifacts/materialized_cbotsets/…";
    } else {
      note.textContent = "";
    }
  }
  if (btn) {
    btn.onclick = async () => {
      if (!chosen) return;
      try {
        await navigator.clipboard.writeText(chosen);
        btn.textContent = "Copied";
        setTimeout(() => (btn.textContent = "Copy"), 900);
      } catch (_) {
        // Fallback: select text for manual copy.
        if (input) {
          input.focus();
          input.select();
        }
      }
    };
  }
}

async function refreshActiveJob() {
  if (!state.jobs.activeJobId) return;
  await selectJob(state.jobs.activeJobId);
}

async function tailFile(path, n, targetEl) {
  if (!path) return;
  const res = await api("/api/jobs/file/tail", { method: "POST", body: { path, n } });
  targetEl.textContent = (res.lines || []).join("\n");
  $("logsMeta").textContent = `tail ${n} @ ${new Date().toLocaleTimeString()}`;
}

async function openManifestDialog() {
  const dlg = $("dlgPickManifest");
  dlg.showModal();
  await ensureRootsForSelect($("manifestRootSelect"));
  const root = $("manifestRootSelect").value || state.roots[0];
  await manifestBrowseTo(root);
}

async function manifestBrowseTo(path) {
  const res = await api(`/api/fs/list?path=${encodeURIComponent(path)}&exts=.jsonl`);
  state.manifestBrowsePath = res.path;
  state.manifestBrowseParent = res.parent;
  $("manifestBrowsePath").textContent = res.path;
  $("btnManifestUp").disabled = !res.parent;

  const list = $("manifestBrowseList");
  list.innerHTML = "";
  for (const e of res.entries || []) {
    const item = document.createElement("div");
    item.className = "item";
    const title = document.createElement("div");
    title.className = "item__title";
    title.textContent = e.name;
    const sub = document.createElement("div");
    sub.className = "item__sub";
    sub.textContent = e.type === "dir" ? "Directory" : "Manifest (.jsonl)";
    const left = document.createElement("div");
    left.appendChild(title);
    left.appendChild(sub);
    const meta = document.createElement("div");
    meta.className = "item__meta";
    meta.textContent = e.type === "dir" ? "open" : "select";
    item.appendChild(left);
    item.appendChild(meta);
    item.onclick = async () => {
      if (e.type === "dir") {
        await manifestBrowseTo(e.path);
      } else {
        $("jobsManifestPath").value = e.path;
        $("dlgPickManifest").close();
      }
    };
    list.appendChild(item);
  }
}

function wireUi() {
  $("btnTabDuckdb").onclick = () => setTab("duckdb");
  $("btnTabJobs").onclick = () => setTab("jobs");
  if ($("btnTabDocs")) $("btnTabDocs").onclick = () => setTab("docs");

  $("btnAddDb").onclick = openBrowseDialog;
  $("btnRemoveDb").onclick = removeActiveDb;
  $("btnConnect").onclick = () => connect({ snapshotIfLocked: false });
  $("btnConnectSnapshot").onclick = () => connect({ snapshotIfLocked: true });
  $("btnDisconnect").onclick = disconnect;
  $("btnRun").onclick = runQuery;
  $("btnLoadSchema").onclick = loadSchema;

  $("rootSelect").onchange = async () => {
    await browseTo($("rootSelect").value);
  };
  $("btnUp").onclick = async () => {
    if (state.browseParent) await browseTo(state.browseParent);
  };

  // Jobs UI wiring
  $("jobsArtifactsRoot").onchange = async () => {
    state.jobs.artifactsRoot = $("jobsArtifactsRoot").value || null;
    lsSet("jobs.artifactsRoot", state.jobs.artifactsRoot || "");
    $("jobsStatus").textContent = state.jobs.artifactsRoot ? state.jobs.artifactsRoot : "No artifacts root selected";
  };
  $("btnJobsRefreshRecent").onclick = () => refreshRecentJobs().catch((e) => alert(e.message));
  $("btnJobsBrowseManifest").onclick = () => openManifestDialog().catch((e) => alert(e.message));
  $("btnJobsLoadManifest").onclick = () => loadManifestPage({ resetOffset: true }).catch((e) => alert(e.message));
  $("btnJobsPrev").onclick = () => {
    state.jobs.manifestOffset = Math.max(0, (state.jobs.manifestOffset || 0) - (state.jobs.pageLimit || 200));
    loadManifestPage({ resetOffset: false }).catch((e) => alert(e.message));
  };
  $("btnJobsNext").onclick = () => {
    state.jobs.manifestOffset = (state.jobs.manifestOffset || 0) + (state.jobs.pageLimit || 200);
    loadManifestPage({ resetOffset: false }).catch((e) => alert(e.message));
  };

  if ($("btnManifestPrevR")) {
    $("btnManifestPrevR").onclick = () => $("btnJobsPrev").onclick();
  }
  if ($("btnManifestNextR")) {
    $("btnManifestNextR").onclick = () => $("btnJobsNext").onclick();
  }

  if ($("jobsPageSize")) {
    $("jobsPageSize").onchange = () => {
      const n = parseInt($("jobsPageSize").value || "200", 10);
      state.jobs.pageLimit = Number.isFinite(n) ? n : 200;
      lsSet("jobs.pageLimit", state.jobs.pageLimit);
      loadManifestPage({ resetOffset: false }).catch((e) => alert(e.message));
    };
  }

  if ($("jobsCompact")) {
    $("jobsCompact").onchange = () => {
      lsSet("jobs.compact", $("jobsCompact").checked ? "1" : "0");
      renderManifestTable();
    };
  }

  // quick filter chips
  $("chipAll").onclick = () => _setStatusFilter("all");
  $("chipRunning").onclick = () => _setStatusFilter("running");
  $("chipError").onclick = () => _setStatusFilter("error_or_incomplete");
  $("chipMissing").onclick = () => _setStatusFilter("missing");
  $("chipOk").onclick = () => _setStatusFilter("ok");

  // selection tools
  $("btnClearSelection").onclick = _clearSelection;
  $("btnSelectTopN").onclick = () => {
    const n = Math.max(1, Math.min(5000, parseInt($("jobsSelectTopN").value || "25", 10)));
    const rows = _sortRows(_getManifestRowsFiltered()).slice(0, n);
    state.jobs.selected = new Set(rows.map((r) => r.job_id));
    state.jobs.lastOpenedSelectedIdx = 0;
    renderManifestTable();
  };
  $("btnOpenNextSelected").onclick = () => {
    const ids = Array.from(state.jobs.selected);
    if (!ids.length) return alert("No selected jobs");
    // deterministic order: current table sort order
    const sorted = _sortRows(_getManifestRowsFiltered()).map((r) => r.job_id).filter((id) => state.jobs.selected.has(id));
    if (!sorted.length) return alert("No selected jobs in current filter");
    const i = state.jobs.lastOpenedSelectedIdx || 0;
    const next = sorted[i % sorted.length];
    state.jobs.lastOpenedSelectedIdx = (i + 1) % sorted.length;
    selectJob(next).catch((e) => alert(e.message));
  };
  $("btnJobRefresh").onclick = () => refreshActiveJob().catch((e) => alert(e.message));

  $("jobsFilterStatus").onchange = renderJobsList;
  $("jobsFilterSearch").oninput = renderJobsList;

  $("btnManifestRefresh").onclick = () => {
    refreshManifestSummary().catch(() => {});
    refreshManifestOverview().catch(() => {});
  };

  // Resizer between manifest table and detail.
  const splitter = $("splitter");
  const tablePane = $("manifestTablePane");
  const detailPane = $("jobDetailPane");
  if (detailPane) detailPane.style.flex = "1 1 auto";

  const savedH = parseInt(lsGet("jobs.tablePaneHeightPx", "420"), 10);
  if (tablePane) {
    // Clamp persisted height to available space so the detail pane never disappears.
    const minH = 220;
    const minDetail = 260;
    const panelBody = tablePane.parentElement; // panel__body
    const avail = panelBody ? panelBody.getBoundingClientRect().height : window.innerHeight - 220;
    const maxH = Math.max(minH, avail - minDetail);
    let h = Number.isFinite(savedH) ? savedH : 360;
    h = Math.max(minH, Math.min(h, maxH));
    tablePane.style.height = `${h}px`;
  }

  let drag = null;
  if (splitter && tablePane) {
    splitter.onmousedown = (ev) => {
      drag = { y: ev.clientY, h: tablePane.getBoundingClientRect().height };
      document.body.style.cursor = "row-resize";
      ev.preventDefault();
    };
    splitter.ondblclick = () => {
      // Reset to default.
      const h = 360;
      tablePane.style.height = `${h}px`;
      lsSet("jobs.tablePaneHeightPx", h);
    };
    window.addEventListener("mousemove", (ev) => {
      if (!drag) return;
      const dy = ev.clientY - drag.y;
      const next = Math.max(160, Math.min(drag.h + dy, window.innerHeight - 220));
      tablePane.style.height = `${next}px`;
    });
    window.addEventListener("mouseup", () => {
      if (!drag) return;
      const h = Math.round(tablePane.getBoundingClientRect().height);
      lsSet("jobs.tablePaneHeightPx", h);
      drag = null;
      document.body.style.cursor = "";
    });
  }

  // detail tabs
  $("tabOverview").onclick = () => setJobView("overview");
  $("tabParams").onclick = () => setJobView("params");
  $("tabLogs").onclick = () => setJobView("logs");
  $("tabFiles").onclick = () => setJobView("files");

  $("manifestRootSelect").onchange = async () => {
    await manifestBrowseTo($("manifestRootSelect").value);
  };
  $("btnManifestUp").onclick = async () => {
    if (state.manifestBrowseParent) await manifestBrowseTo(state.manifestBrowseParent);
  };

  // Docs splitter (TOC pane height)
  const docsSplitter = $("docsSplitter");
  const docsTocPane = $("docsTocPane");
  const docsToc = $("docsToc");
  const btnDocsTocToggle = $("btnDocsTocToggle");
  const _restoreDocsTocHeight = () => {
    if (!docsTocPane) return;
    const saved = parseInt(lsGet("docs.tocPaneHeightPx", "180"), 10);
    const h = Number.isFinite(saved) ? Math.max(120, Math.min(saved, 520)) : 180;
    docsTocPane.style.height = `${h}px`;
  };
  _restoreDocsTocHeight();
  let docsDrag = null;
  if (docsSplitter && docsTocPane) {
    docsSplitter.onmousedown = (ev) => {
      docsDrag = { y: ev.clientY, h: docsTocPane.getBoundingClientRect().height };
      document.body.style.cursor = "row-resize";
      ev.preventDefault();
    };
    docsSplitter.ondblclick = () => {
      const h = 180;
      docsTocPane.style.height = `${h}px`;
      lsSet("docs.tocPaneHeightPx", h);
    };
    window.addEventListener("mousemove", (ev) => {
      if (!docsDrag) return;
      const dy = ev.clientY - docsDrag.y;
      const next = Math.max(120, Math.min(docsDrag.h + dy, window.innerHeight - 220));
      docsTocPane.style.height = `${next}px`;
    });
    window.addEventListener("mouseup", () => {
      if (!docsDrag) return;
      const h = Math.round(docsTocPane.getBoundingClientRect().height);
      lsSet("docs.tocPaneHeightPx", h);
      docsDrag = null;
      document.body.style.cursor = "";
    });
  }

  // Docs TOC minimize
  const applyTocCollapsed = (collapsed) => {
    lsSet("docs.tocCollapsed", collapsed ? "1" : "0");
    if (btnDocsTocToggle) btnDocsTocToggle.textContent = collapsed ? "Show TOC" : "Minimize TOC";
    if (collapsed) {
      if (docsTocPane) {
        const h = Math.round(docsTocPane.getBoundingClientRect().height);
        if (h) lsSet("docs.tocPaneHeightPx", h);
        docsTocPane.style.display = "none";
      }
      if (docsSplitter) docsSplitter.style.display = "none";
    } else {
      if (docsTocPane) docsTocPane.style.display = "";
      if (docsSplitter) docsSplitter.style.display = "";
      _restoreDocsTocHeight();
      if (docsToc) docsToc.style.display = "";
    }
  };
  const tocCollapsed = lsGet("docs.tocCollapsed", "0") === "1";
  applyTocCollapsed(tocCollapsed);
  if (btnDocsTocToggle) {
    btnDocsTocToggle.onclick = () => applyTocCollapsed(!(lsGet("docs.tocCollapsed", "0") === "1"));
  }

  // Docs focus mode (full screen within app)
  const btnDocsFocus = $("btnDocsFocus");
  const applyDocsFocus = (on) => {
    lsSet("docs.focus", on ? "1" : "0");
    document.body.classList.toggle("docs-focus", !!on);
    if (btnDocsFocus) btnDocsFocus.textContent = on ? "Exit full screen" : "Full screen";
  };
  applyDocsFocus(lsGet("docs.focus", "0") === "1");
  if (btnDocsFocus) {
    btnDocsFocus.onclick = () => applyDocsFocus(!(lsGet("docs.focus", "0") === "1"));
  }

  // Docs UI wiring
  if ($("docsRoot")) {
    $("docsRoot").onchange = async () => {
      const root = $("docsRoot").value;
      lsSet("docs.root", root);
      if ($("docsRootPath")) $("docsRootPath").value = root;
      await docsLoadTree(root);
    };
  }
  if ($("btnDocsUp")) {
    $("btnDocsUp").onclick = async () => {
      const r = String(state.docs.root || "");
      if (!r) return;
      const parent = _pathDir(r);
      if ($("docsRootPath")) $("docsRootPath").value = parent;
      await docsLoadTree(parent);
    };
  }
  if ($("btnDocsRefresh")) {
    $("btnDocsRefresh").onclick = async () => {
      const r = String($("docsRootPath") ? $("docsRootPath").value : state.docs.root || "");
      if (r) await docsLoadTree(r);
    };
  }
  if ($("btnDocsUseRoot")) {
    $("btnDocsUseRoot").onclick = async () => {
      const r = String($("docsRootPath") ? $("docsRootPath").value : "").trim();
      if (r) await docsLoadTree(r);
    };
  }
  if ($("docsSearch")) {
    $("docsSearch").oninput = () => renderDocsTree();
  }

}

async function boot() {
  wireUi();
  setTab("duckdb");
  await refreshDbList();
  const db = currentDb();
  if (db) await selectDb(db.db_id);

  // Jobs defaults
  await refreshArtifactsRoots().catch(() => {});
  const mp = lsGet("jobs.manifestPath", "");
  if (mp && $("jobsManifestPath")) $("jobsManifestPath").value = mp;
  const pl = parseInt(lsGet("jobs.pageLimit", "200"), 10);
  if (Number.isFinite(pl) && pl > 0) state.jobs.pageLimit = pl;
  if ($("jobsPageSize")) $("jobsPageSize").value = String(state.jobs.pageLimit);
  if ($("jobsCompact")) $("jobsCompact").checked = lsGet("jobs.compact", "0") === "1";

  // Docs defaults
  if ($("docsRoot")) {
    await initDocsRoots().catch(() => {});
    const last = lsGet("docs.lastPath", "");
    if (last) openMarkdown(last).catch(() => {});
  }

}

function syncTopbarHeight() {
  const el = document.querySelector(".topbar");
  if (!el) return;
  const h = el.getBoundingClientRect().height;
  document.documentElement.style.setProperty("--topbarH", `${Math.ceil(h)}px`);
}

let _manifestTimer = null;
setInterval(() => {
  try {
    if ($("manifestAuto") && $("manifestAuto").checked) {
      refreshManifestSummary().catch(() => {});
      refreshManifestOverview().catch(() => {});
    }
    if ($("jobAutoRefresh") && $("jobAutoRefresh").checked && state.jobs.activeJobId) {
      // Only refresh if user is on logs tab or wants it; cheap enough to reuse job endpoint.
      refreshActiveJob().catch(() => {});
    }
  } catch (_) {
    // ignore
  }
}, 5000);

boot().catch((e) => {
  console.error(e);
  alert(e.message || String(e));
});

// Keep layout height accurate when topbar wraps.
syncTopbarHeight();
window.addEventListener("resize", () => {
  syncTopbarHeight();
});

