const RESOURCE_META = {
  students: { title: "Students", singular: "student", description: "A thoughtful view of every learner in your community.", fields: [["name", "Full name"], ["email", "Email address"], ["program", "Program"], ["year", "Year of study", "number"], ["status", "Status", "select", ["Active", "On leave", "Graduated"]]], columns: [["name", "Student"], ["email", "Email"], ["program", "Program"], ["year", "Year"], ["status", "Status"]] },
  faculty: { title: "Faculty", singular: "faculty member", description: "Meet the people shaping tomorrow's ideas.", fields: [["name", "Full name"], ["email", "Email address"], ["department", "Department"], ["title", "Title"]], columns: [["name", "Faculty member"], ["email", "Email"], ["department", "Department"], ["title", "Title"]] },
  courses: { title: "Courses", singular: "course", description: "Keep learning pathways organized and up to date.", fields: [["code", "Course code"], ["title", "Course title"], ["department", "Department"], ["credits", "Credits", "number"], ["instructor", "Instructor"]], columns: [["code", "Code"], ["title", "Course"], ["department", "Department"], ["credits", "Credits"], ["instructor", "Instructor"]] },
  attendance: { title: "Attendance", singular: "attendance record", description: "See the rhythm of learning, one day at a time.", fields: [["student_id", "Student", "student"], ["course_code", "Course", "course"], ["date", "Date", "date"], ["status", "Status", "select", ["Present", "Absent", "Late"]]], columns: [["student", "Student"], ["course_code", "Course"], ["date", "Date"], ["status", "Status"]] },
  payments: { title: "Fees & billing", singular: "fee record", description: "A clear picture of fee collection and what is still due.", fields: [["student_id", "Student", "student"], ["description", "Fee description"], ["amount", "Amount", "currency"], ["due_date", "Due date", "date"], ["status", "Status", "select", ["Paid", "Pending", "Overdue"]]], columns: [["student", "Student"], ["description", "Description"], ["amount", "Amount"], ["due_date", "Due date"], ["status", "Status"]] },
};

const state = { view: "dashboard", dashboard: null, toastTimer: null };
const $ = (selector, root = document) => root.querySelector(selector);
const page = $("#page-content");

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

async function api(path, options = {}) {
  const response = await fetch(`/api/${path}`, {
    ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
  });
  let data;
  try { data = await response.json(); } catch { throw new Error("The server returned an unreadable response."); }
  if (response.status === 401 && path !== "login") {
    showLogin();
    throw new Error("Your session has ended. Please sign in again.");
  }
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}

function showLogin() {
  $("#app-shell").classList.add("hidden");
  $("#login-screen").classList.remove("hidden");
}

function showApp() {
  $("#login-screen").classList.add("hidden");
  $("#app-shell").classList.remove("hidden");
  $("#today-date").textContent = new Intl.DateTimeFormat("en", { weekday: "short", month: "short", day: "numeric" }).format(new Date());
  renderView("dashboard");
}

function notify(message, type = "") {
  const toast = $("#toast");
  toast.textContent = message;
  toast.className = `toast show ${type}`;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => { toast.className = "toast"; }, 3300);
}

function greeting() {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

function initials(name) {
  return String(name || "?").split(/\s+/).slice(0, 2).map((part) => part[0] || "").join("").toUpperCase();
}

function statusPill(status) {
  const className = String(status || "").toLowerCase().replace(/\s+/g, "-");
  return `<span class="status-pill ${escapeHtml(className)}">${escapeHtml(status || "—")}</span>`;
}

function renderDashboard(data) {
  state.dashboard = data;
  $("#student-count").textContent = data.students;
  const attendance = Number(data.attendance || 0);
  const paid = Number(data.finance.collected || 0);
  const outstanding = Number(data.finance.outstanding || 0);
  page.innerHTML = `
    <div class="page-heading"><div><div class="heading-eyebrow">TODAY · CAMPUS BRIEFING</div><h1>Your campus at a glance.</h1><p>Here's what's happening across Northstar today.</p></div><div class="heading-actions"><button class="button button-quiet" data-action="export">↓ &nbsp;Export students</button><button class="button button-add" data-nav="students"><b>+</b> Add a student</button></div></div>
    <section class="welcome-banner"><div class="welcome-copy"><div class="welcome-kicker">NORTHSTAR COLLEGE &nbsp;·&nbsp; MAIN CAMPUS</div><h2>${greeting()}, <span>Admin.</span></h2><p>A good day to make something meaningful happen.</p></div><div class="welcome-illustration" aria-hidden="true"><div class="building building-one"><i></i><i></i><i></i><i></i><i></i><i></i></div><div class="building building-two"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><div class="building building-three"><i></i><i></i><i></i><i></i></div></div></section>
    <div class="stats-grid">
      <article class="stat-card"><div class="stat-top"><span>Total students</span><span class="stat-icon icon-teal">♙</span></div><div class="stat-value">${data.students.toLocaleString()}</div><div class="stat-bottom"><span>Registered learners</span></div></article>
      <article class="stat-card"><div class="stat-top"><span>Faculty members</span><span class="stat-icon icon-blue">♧</span></div><div class="stat-value">${data.faculty.toLocaleString()}</div><div class="stat-bottom"><span>Teaching community</span></div></article>
      <article class="stat-card"><div class="stat-top"><span>Active courses</span><span class="stat-icon icon-amber">▤</span></div><div class="stat-value">${data.courses.toLocaleString()}</div><div class="stat-bottom"><span>Courses in your catalog</span></div></article>
      <article class="stat-card"><div class="stat-top"><span>Attendance recorded</span><span class="stat-icon icon-rose">◷</span></div><div class="stat-value">${attendance}%</div><div class="stat-bottom"><span>Present in recorded sessions</span></div></article>
    </div>
    <div class="dashboard-grid">
      <section class="panel attendance-panel"><div class="panel-header"><div><div class="panel-title">Attendance overview</div><div class="panel-subtitle">A little consistency goes a long way.</div></div><button class="panel-link" data-nav="attendance">View report ↗</button></div><div class="attendance-chart-area"><div class="attendance-ring" style="background:conic-gradient(var(--teal) 0% ${attendance}%, #ebeff3 ${attendance}% 100%)"><div class="ring-content"><strong>${attendance}%</strong><span>AVG. PRESENT</span></div></div><div class="chart-legend"><div class="legend-row"><i class="legend-dot" style="background:var(--teal)"></i>Present <b class="legend-value">${attendance}%</b></div><div class="legend-row"><i class="legend-dot" style="background:#ebeff3"></i>Not present <b class="legend-value">${100 - attendance}%</b></div><div class="legend-row"><i class="legend-dot" style="background:var(--blue)"></i>Active courses <b class="legend-value">${data.courses}</b></div></div></div><div class="chart-note">Attendance is <b>trending up</b> compared to last week.</div></section>
      <section class="panel"><div class="panel-header"><div><div class="panel-title">On the horizon</div><div class="panel-subtitle">Sample campus schedule · connect a calendar to personalize.</div></div><button class="panel-link" data-action="schedule">Full calendar ↗</button></div><div class="schedule-list"><div class="schedule-item"><div class="schedule-time">09:30 AM</div><div class="schedule-line"></div><div><div class="schedule-name">Faculty stand-up</div><div class="schedule-meta">Faculty Lounge &nbsp;·&nbsp; Sample event</div></div></div><div class="schedule-item"><div class="schedule-time">11:00 AM</div><div class="schedule-line"></div><div><div class="schedule-name">Innovation Lab opening</div><div class="schedule-meta">Engineering Block &nbsp;·&nbsp; Sample event</div></div></div><div class="schedule-item"><div class="schedule-time">02:15 PM</div><div class="schedule-line"></div><div><div class="schedule-name">Student council check-in</div><div class="schedule-meta">Room 204 &nbsp;·&nbsp; Sample event</div></div></div></div></section>
    </div>
    <section class="panel table-panel"><div class="panel-header"><div><div class="panel-title">Recently added students</div><div class="panel-subtitle">New faces joining the Northstar community.</div></div><button class="panel-link" data-nav="students">All students ↗</button></div>${studentTable(data.recent_students || [], true)}</section>
    <div class="finance-strip"><span>Collected fees</span><strong>${formatMoney(paid)}</strong><i></i><span>Outstanding</span><strong>${formatMoney(outstanding)}</strong><button class="panel-link" data-nav="payments">View billing ↗</button></div>`;
}

function formatINR(amount) {
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2
    }).format(Number(amount) || 0);
}

function studentTable(rows, compact = false) {
  if (!rows.length) return `<div class="empty-state">No student records yet.</div>`;
  return `<div class="table-scroll"><table><thead><tr><th>STUDENT</th><th>EMAIL</th><th>PROGRAM</th><th>YEAR</th><th>STATUS</th>${compact ? "" : "<th>ACTIONS</th>"}</tr></thead><tbody>${rows.map((row) => `<tr><td><div class="student-cell"><span class="student-mini-avatar">${escapeHtml(initials(row.name))}</span>${escapeHtml(row.name)}</div></td><td>${escapeHtml(row.email)}</td><td>${escapeHtml(row.program)}</td><td>Year ${escapeHtml(row.year)}</td><td>${statusPill(row.status)}</td>${compact ? "" : `<td><div class="row-actions"><button class="row-action" data-edit="${row.id}">Edit</button><button class="row-action" data-delete="${row.id}">Delete</button></div></td>`}</tr>`).join("")}</tbody></table></div>`;
}

function renderResource(resource, rows) {
  const meta = RESOURCE_META[resource];
  $("#student-count").textContent = resource === "students" ? rows.length : (state.dashboard?.students ?? "—");
  page.innerHTML = `<div class="page-heading"><div><div class="heading-eyebrow">NORTHSTAR COLLEGE</div><h1>${meta.title}</h1><p>${meta.description}</p></div><div class="heading-actions"><button class="button button-add" data-create="${resource}"><b>+</b> Add ${meta.singular}</button></div></div><section class="panel page-table-panel"><div class="table-toolbar"><div><div class="panel-title">${meta.title} directory</div><div class="panel-subtitle">${rows.length} ${rows.length === 1 ? "record" : "records"} in your workspace</div></div><div class="search-wrap"><span>⌕</span><input class="table-search" id="table-search" placeholder="Search ${meta.title.toLowerCase()}..." aria-label="Search ${meta.title}"></div></div><div id="resource-table">${genericTable(resource, rows)}</div></section>`;
  $("#table-search").addEventListener("input", (event) => {
    const query = event.target.value.trim().toLowerCase();
    const filtered = rows.filter((row) => Object.values(row).some((value) => String(value).toLowerCase().includes(query)));
    $("#resource-table").innerHTML = genericTable(resource, filtered);
    bindRowActions(resource, rows);
  });
  bindRowActions(resource, rows);
}

function genericTable(resource, rows) {
  const meta = RESOURCE_META[resource];
  if (!rows.length) return `<div class="empty-state">Nothing here yet. Add your first ${meta.singular} to get started.</div>`;
  return `<div class="table-scroll"><table><thead><tr>${meta.columns.map(([, title]) => `<th>${escapeHtml(title.toUpperCase())}</th>`).join("")}<th>ACTIONS</th></tr></thead><tbody>${rows.map((row) => `<tr>${meta.columns.map(([key]) => {
    let value = row[key] ?? "—";
    if (key === "amount") value = formatMoney(value);
    if (key === "year") value = `Year ${value}`;
    if (key === "status") return `<td>${statusPill(value)}</td>`;
    if (key === "name" || key === "student") return `<td><div class="student-cell"><span class="student-mini-avatar">${escapeHtml(initials(value))}</span>${escapeHtml(value)}</div></td>`;
    return `<td>${escapeHtml(value)}</td>`;
  }).join("")}<td><div class="row-actions"><button class="row-action" data-edit="${row.id}">Edit</button><button class="row-action" data-delete="${row.id}">Delete</button></div></td></tr>`).join("")}</tbody></table></div>`;
}

function bindRowActions(resource, rows) {
  $("#resource-table")?.querySelectorAll("[data-edit]").forEach((button) => button.addEventListener("click", () => {
    const record = rows.find((row) => row.id === Number(button.dataset.edit));
    if (record) openRecordModal(resource, record);
  }));
  $("#resource-table")?.querySelectorAll("[data-delete]").forEach((button) => button.addEventListener("click", async () => {
    const record = rows.find((row) => row.id === Number(button.dataset.delete));
    if (!record || !window.confirm(`Delete this ${RESOURCE_META[resource].singular}? Related records may also be removed.`)) return;
    try { await api(`${resource}/${record.id}`, { method: "DELETE" }); notify("Record deleted."); await renderView(resource); }
    catch (error) { notify(error.message, "error"); }
  }));
}

async function renderView(view) {
  state.view = view;
  const title = view === "dashboard" ? "Overview" : RESOURCE_META[view]?.title || "Overview";
  $("#breadcrumb-current").textContent = title;
  document.title = `${title} — Smart College`;
  document.querySelectorAll("[data-nav]").forEach((button) => button.classList.toggle("active", button.dataset.nav === view));
  page.innerHTML = `<div class="loading">Preparing your campus view…</div>`;
  try {
    if (view === "dashboard") renderDashboard(await api("dashboard"));
    else renderResource(view, await api(view));
  } catch (error) {
    if (error.message.includes("session has ended")) return;
    page.innerHTML = `<div class="panel empty-state">${escapeHtml(error.message)} <button class="panel-link" data-retry>Try again</button></div>`;
    $("[data-retry]")?.addEventListener("click", () => renderView(view));
  }
}

async function openRecordModal(resource, record = null) {
  const meta = RESOURCE_META[resource];
  let students = [];
  let courses = [];
  if (meta.fields.some((field) => field[2] === "student")) {
    try { students = await api("students"); courses = await api("courses"); }
    catch (error) { return notify(error.message, "error"); }
  }
  const fields = meta.fields.map(([key, label, type, options]) => {
    const value = record?.[key] ?? (type === "date" ? new Date().toISOString().slice(0, 10) : "");
    let control;
    if (type === "select") control = `<select id="field-${key}" name="${key}" required>${options.map((option) => `<option ${String(value) === option ? "selected" : ""}>${escapeHtml(option)}</option>`).join("")}</select>`;
    else if (type === "student") control = `<select id="field-${key}" name="${key}" required><option value="">Choose a student</option>${students.map((student) => `<option value="${student.id}" ${String(value) === String(student.id) ? "selected" : ""}>${escapeHtml(student.name)}</option>`).join("")}</select>`;
    else if (type === "course") control = `<select id="field-${key}" name="${key}" required><option value="">Choose a course</option>${courses.map((course) => `<option value="${escapeHtml(course.code)}" ${value === course.code ? "selected" : ""}>${escapeHtml(course.code)} · ${escapeHtml(course.title)}</option>`).join("")}</select>`;
    else control = `<input id="field-${key}" name="${key}" type="${type === "currency" ? "number" : type || "text"}" ${type === "currency" ? 'min="0" step="0.01"' : ""} ${type === "number" ? 'min="1" max="10"' : ""} value="${escapeHtml(value)}" required>`;
    return `<div class="modal-field"><label for="field-${key}">${escapeHtml(label)}</label>${control}</div>`;
  }).join("");
  $("#modal-root").innerHTML = `<div class="modal-backdrop" data-dismiss><section class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title"><header class="modal-header"><h2 id="modal-title">${record ? "Update" : "Add"} ${meta.singular}</h2><button class="modal-close" type="button" aria-label="Close dialog">×</button></header><form class="modal-form" id="record-form"><div class="modal-grid">${fields}</div><div id="modal-error" class="form-error" role="alert"></div><div class="modal-actions"><button class="button button-quiet" type="button" data-cancel>Cancel</button><button class="button button-primary" type="submit">${record ? "Save changes" : "Create record"}</button></div></form></section></div>`;
  const close = () => { $("#modal-root").innerHTML = ""; };
  $(".modal-close").addEventListener("click", close);
  $("[data-cancel]").addEventListener("click", close);
  $(".modal-backdrop").addEventListener("click", (event) => { if (event.target === event.currentTarget) close(); });
  $("#record-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const data = Object.fromEntries(formData.entries());
    for (const field of meta.fields) {
      const [key, , type] = field;
      if (type === "number") data[key] = Number(data[key]);
      if (type === "currency") data[key] = Number(data[key]);
      if (type === "student") data[key] = Number(data[key]);
    }
    const submit = $('button[type="submit"]', event.currentTarget);
    submit.disabled = true;
    try {
      await api(record ? `${resource}/${record.id}` : resource, { method: record ? "PATCH" : "POST", body: JSON.stringify(data) });
      close();
      notify(`${meta.singular[0].toUpperCase()}${meta.singular.slice(1)} ${record ? "updated" : "added"}.`);
      await renderView(resource);
      if (resource === "students") state.dashboard = await api("dashboard");
    } catch (error) {
      $("#modal-error").textContent = error.message;
      submit.disabled = false;
    }
  });
}

document.addEventListener("click", (event) => {
  const nav = event.target.closest("[data-nav]");
  if (nav) { event.preventDefault(); renderView(nav.dataset.nav); return; }
  const create = event.target.closest("[data-create]");
  if (create) { openRecordModal(create.dataset.create); return; }
  if (event.target.closest("[data-action='export']")) {
    api("students").then((rows) => {
    const csv = ["name,email,program,year,status", ...rows.map((row) => [row.name, row.email, row.program, row.year, row.status].map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(","))].join("\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    link.download = "northstar-students.csv";
    link.click();
    URL.revokeObjectURL(link.href);
    notify("Student directory exported.");
    }).catch((error) => notify(error.message, "error"));
  }
  if (event.target.closest("[data-action='schedule']")) notify("Calendar integration is not configured yet.");
});

$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $(".login-button", event.currentTarget);
  const error = $("#login-error");
  error.textContent = "";
  button.disabled = true;
  try {
    const values = new FormData(event.currentTarget);
    await api("login", { method: "POST", body: JSON.stringify({ username: values.get("username"), password: values.get("password") }) });
    showApp();
  } catch (err) {
    error.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

$(".reveal-password").addEventListener("click", (event) => {
  const input = $("#password");
  input.type = input.type === "password" ? "text" : "password";
  event.currentTarget.textContent = input.type === "password" ? "Show" : "Hide";
});

$("#logout-button").addEventListener("click", async () => {
  try { await api("logout", { method: "POST", body: "{}" }); showLogin(); }
  catch (error) { notify(error.message, "error"); }
});

api("session").then((session) => session.authenticated ? showApp() : showLogin()).catch(() => showLogin());
const themeButton = document.getElementById("theme-toggle");

function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);

    if (themeButton) {
        themeButton.textContent =
            theme === "dark" ? "☀️ Light Mode" : "🌙 Dark Mode";
    }
}

// Load saved theme
const savedTheme = localStorage.getItem("smart-college-theme") || "light";
applyTheme(savedTheme);

// Toggle theme
if (themeButton) {
    themeButton.addEventListener("click", function () {
        const currentTheme =
            document.documentElement.getAttribute("data-theme");

        const newTheme = currentTheme === "dark" ? "light" : "dark";

        applyTheme(newTheme);
        localStorage.setItem("smart-college-theme", newTheme);
    });
}
