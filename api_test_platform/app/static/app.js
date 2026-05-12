const state = {
  user: null,
  projects: [],
  environments: [],
  test_cases: [],
  suites: [],
  runs: [],
  examples: { extractors: [], assertions: [] },
  editingProjectId: null,
  editingEnvId: null,
  editingCaseId: null,
};

const methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"];

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function pretty(value) {
  return JSON.stringify(value, null, 2);
}

function asArray(value) {
  return Array.isArray(value) ? value : [];
}

function asObject(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function showToast(message, type = "success") {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.remove("success", "error", "info");
  toast.classList.add(type);
  toast.classList.add("show");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.remove("show"), 2600);
}

function setStatus(message) {
  $("#status").textContent = message;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    if (response.status === 401) {
      window.location.href = "/login";
      throw new Error("请先登录");
    }
    const detail = typeof data === "object" ? data.detail : data;
    throw new Error(detail || `请求失败：${response.status}`);
  }
  return data;
}

function readJson(id, fallback) {
  const raw = $(id).value.trim();
  if (!raw) return fallback;
  return JSON.parse(raw);
}

function setMethodOptions(selectId) {
  const element = $(selectId);
  element.innerHTML = methods.map((method) => `<option value="${method}">${method}</option>`).join("");
}

function projectName(projectId) {
  return state.projects.find((project) => project.id === projectId)?.name || `#${projectId}`;
}

function fillProjectSelect(selector, selectedValue) {
  const select = $(selector);
  const value = selectedValue || select.value || state.projects[0]?.id || "";
  select.innerHTML = state.projects
    .map((project) => `<option value="${project.id}">${escapeHtml(project.name)}</option>`)
    .join("");
  if (value) select.value = String(value);
}

function fillEnvironmentSelect(selector, projectId = null, allowEmpty = false) {
  const select = $(selector);
  const current = select.value;
  const environments = projectId
    ? state.environments.filter((env) => env.project_id === Number(projectId))
    : state.environments;
  const empty = allowEmpty ? '<option value="">不使用环境</option>' : "";
  select.innerHTML =
    empty +
    environments
      .map((env) => `<option value="${env.id}">${escapeHtml(projectName(env.project_id))} / ${escapeHtml(env.name)}</option>`)
      .join("");
  if (current && environments.some((env) => String(env.id) === current)) {
    select.value = current;
  }
}

function renderDashboard() {
  $("#current-user").textContent = state.user ? `当前用户：${state.user.username}` : "未登录";
  $("#stat-projects").textContent = state.projects.length;
  $("#stat-envs").textContent = state.environments.length;
  $("#stat-cases").textContent = state.test_cases.length;
  $("#stat-suites").textContent = state.suites.length;
  $("#recent-runs").innerHTML = state.runs.slice(0, 8).map(runRow).join("") || emptyRow(7, "暂无执行记录");
}

function renderProjects() {
  $("#project-table").innerHTML =
    state.projects
      .map(
        (project) => `
          <tr>
            <td>${project.id}</td>
            <td>${escapeHtml(project.name)}</td>
            <td>${escapeHtml(project.description)}</td>
            <td>${escapeHtml(project.created_at)}</td>
            <td>
              <div class="action-row">
                <button class="secondary" data-action="edit-project" data-id="${project.id}">编辑</button>
                <button class="danger" data-action="delete-project" data-id="${project.id}">删除</button>
              </div>
            </td>
          </tr>
        `,
      )
      .join("") || emptyRow(5, "暂无项目");
}

function resetProjectForm() {
  state.editingProjectId = null;
  $("#project-form-title").textContent = "新建项目";
  $("#project-submit").textContent = "创建项目";
  $("#cancel-project-edit").classList.add("hidden");
  $("#project-name").value = "";
  $("#project-description").value = "";
}

function editProject(projectId) {
  const project = state.projects.find((item) => item.id === projectId);
  if (!project) {
    showToast("项目不存在或已被删除", "error");
    return;
  }
  state.editingProjectId = projectId;
  $("#project-name").value = project.name;
  $("#project-description").value = project.description || "";
  $("#project-form-title").textContent = `编辑项目 #${projectId}`;
  $("#project-submit").textContent = "更新项目";
  $("#cancel-project-edit").classList.remove("hidden");
  switchPage("projects");
  $("#project-name").focus();
  showToast("已进入项目编辑", "info");
}

function renderEnvironments() {
  fillProjectSelect("#env-project");
  $("#env-table").innerHTML =
    state.environments
      .map(
        (env) => `
          <tr>
            <td>${env.id}</td>
            <td>${escapeHtml(projectName(env.project_id))}</td>
            <td>${escapeHtml(env.name)}</td>
            <td class="code-cell">${escapeHtml(env.base_url)}</td>
            <td class="code-cell">${escapeHtml(pretty(env.variables))}</td>
            <td>
              <div class="action-row">
                <button class="secondary" data-action="edit-env" data-id="${env.id}">编辑</button>
                <button class="danger" data-action="delete-env" data-id="${env.id}">删除</button>
              </div>
            </td>
          </tr>
        `,
      )
      .join("") || emptyRow(6, "暂无环境");
}

function resetEnvForm() {
  state.editingEnvId = null;
  $("#env-form-title").textContent = "新建环境";
  $("#env-submit").textContent = "保存环境";
  $("#cancel-env-edit").classList.add("hidden");
  fillProjectSelect("#env-project");
  $("#env-name").value = "";
  $("#env-base-url").value = "";
  $("#env-variables").value = "{}";
}

function editEnv(envId) {
  const environment = state.environments.find((item) => item.id === envId);
  if (!environment) {
    showToast("环境不存在或已被删除", "error");
    return;
  }
  state.editingEnvId = envId;
  fillProjectSelect("#env-project", environment.project_id);
  $("#env-name").value = environment.name;
  $("#env-base-url").value = environment.base_url;
  $("#env-variables").value = pretty(environment.variables);
  $("#env-form-title").textContent = `编辑环境 #${envId}`;
  $("#env-submit").textContent = "更新环境";
  $("#cancel-env-edit").classList.remove("hidden");
  switchPage("environments");
  $("#env-name").focus();
  showToast("已进入环境编辑", "info");
}

function renderDebug() {
  fillEnvironmentSelect("#debug-env", null, true);
}

function renderCases() {
  fillProjectSelect("#case-project");
  $("#case-table").innerHTML =
    state.test_cases
      .map(
        (testCase) => `
          <tr>
            <td>${testCase.id}</td>
            <td>${escapeHtml(projectName(testCase.project_id))}</td>
            <td>${escapeHtml(testCase.name)}</td>
            <td><span class="method">${escapeHtml(testCase.method)}</span></td>
            <td class="code-cell">${escapeHtml(testCase.path)}</td>
            <td>${asArray(testCase.extractors).length}</td>
            <td>${asArray(testCase.assertions).length}</td>
            <td>
              <div class="action-row">
                <button class="secondary" data-action="edit-case" data-id="${testCase.id}">编辑</button>
                <button class="danger" data-action="delete-case" data-id="${testCase.id}">删除</button>
              </div>
            </td>
          </tr>
        `,
      )
      .join("") || emptyRow(8, "暂无用例");
}

function resetCaseForm() {
  state.editingCaseId = null;
  $("#case-form-title").textContent = "新建用例";
  $("#case-submit").textContent = "保存用例";
  $("#cancel-case-edit").classList.add("hidden");
  $("#case-name").value = "";
  $("#case-path").value = "";
  $("#case-body").value = "";
  $("#case-headers").value = "{}";
  $("#case-query").value = "{}";
  $("#case-extractors").value = "[]";
  $("#case-assertions").value = "[]";
  fillProjectSelect("#case-project");
  $("#case-method").value = "GET";
}

function editCase(caseId) {
  const testCase = state.test_cases.find((item) => item.id === caseId);
  if (!testCase) {
    showToast("用例不存在或已被删除", "error");
    return;
  }
  state.editingCaseId = caseId;
  fillProjectSelect("#case-project", testCase.project_id);
  $("#case-method").value = testCase.method;
  $("#case-name").value = testCase.name;
  $("#case-path").value = testCase.path;
  $("#case-headers").value = pretty(asObject(testCase.headers));
  $("#case-query").value = pretty(asObject(testCase.query_params));
  $("#case-body").value = testCase.body || "";
  $("#case-extractors").value = pretty(asArray(testCase.extractors));
  $("#case-assertions").value = pretty(asArray(testCase.assertions));
  $("#case-form-title").textContent = `编辑用例 #${caseId}`;
  $("#case-submit").textContent = "更新用例";
  $("#cancel-case-edit").classList.remove("hidden");
  switchPage("cases");
  $("#case-name").focus();
  showToast("已进入用例编辑", "info");
}

function renderSuiteCaseList() {
  const projectId = Number($("#suite-project").value || state.projects[0]?.id || 0);
  const cases = state.test_cases.filter((testCase) => testCase.project_id === projectId);
  $("#suite-case-list").innerHTML =
    cases
      .map(
        (testCase) => `
          <label class="check-row">
            <input type="checkbox" name="suite-case" value="${testCase.id}">
            <span>${escapeHtml(testCase.name)} <small>${escapeHtml(testCase.method)} ${escapeHtml(testCase.path)}</small></span>
          </label>
        `,
      )
      .join("") || '<div class="empty">暂无可选用例</div>';
}

function envSelectForSuite(suite) {
  const envs = state.environments.filter((env) => env.project_id === suite.project_id);
  if (!envs.length) return '<span class="empty">暂无环境</span>';
  return `
    <div class="run-controls">
      <select data-suite-env="${suite.id}">
        ${envs.map((env) => `<option value="${env.id}">${escapeHtml(env.name)}</option>`).join("")}
      </select>
      <button data-action="run-suite" data-id="${suite.id}">执行</button>
    </div>
  `;
}

function renderSuites() {
  fillProjectSelect("#suite-project");
  renderSuiteCaseList();
  $("#suite-table").innerHTML =
    state.suites
      .map(
        (suite) => `
          <tr>
            <td>${suite.id}</td>
            <td>${escapeHtml(projectName(suite.project_id))}</td>
            <td>${escapeHtml(suite.name)}</td>
            <td>${suite.case_ids.length}</td>
            <td>${envSelectForSuite(suite)}</td>
            <td><button class="danger" data-action="delete-suite" data-id="${suite.id}">删除</button></td>
          </tr>
        `,
      )
      .join("") || emptyRow(6, "暂无套件");
}

function runRow(run) {
  return `
    <tr data-action="open-report" data-id="${run.id}">
      <td>${run.id}</td>
      <td><span class="badge ${run.status}">${run.status === "passed" ? "通过" : "失败"}</span></td>
      <td>${run.total}</td>
      <td>${run.passed}</td>
      <td>${run.failed}</td>
      <td>${run.duration_ms} ms</td>
      <td>${escapeHtml(run.created_at)}</td>
    </tr>
  `;
}

function renderReports() {
  $("#report-table").innerHTML = state.runs.map(runRow).join("") || emptyRow(7, "暂无报告");
}

function renderAll() {
  renderDashboard();
  renderProjects();
  renderEnvironments();
  renderDebug();
  renderCases();
  renderSuites();
  renderReports();
}

function emptyRow(colspan, text) {
  return `<tr><td colspan="${colspan}" class="empty">${text}</td></tr>`;
}

async function loadBootstrap() {
  setStatus("同步中");
  const data = await api("/api/bootstrap");
  Object.assign(state, data);
  renderAll();
  setStatus("已连接");
}

function switchPage(pageId) {
  $$(".nav-button").forEach((button) => button.classList.toggle("active", button.dataset.page === pageId));
  $$(".page").forEach((page) => page.classList.toggle("active", page.id === pageId));
  $("#page-title").textContent = document.querySelector(`[data-page="${pageId}"]`)?.textContent || "总览";
}

function formPayload(formName) {
  if (formName === "project") {
    return {
      name: $("#project-name").value,
      description: $("#project-description").value,
    };
  }
  if (formName === "environment") {
    return {
      project_id: Number($("#env-project").value),
      name: $("#env-name").value,
      base_url: $("#env-base-url").value,
      variables: readJson("#env-variables", {}),
    };
  }
  if (formName === "debug") {
    const envId = $("#debug-env").value;
    return {
      environment_id: envId ? Number(envId) : null,
      method: $("#debug-method").value,
      url: $("#debug-url").value,
      headers: readJson("#debug-headers", {}),
      query_params: readJson("#debug-query", {}),
      body: $("#debug-body").value,
    };
  }
  if (formName === "case") {
    return {
      project_id: Number($("#case-project").value),
      name: $("#case-name").value,
      method: $("#case-method").value,
      path: $("#case-path").value,
      headers: readJson("#case-headers", {}),
      query_params: readJson("#case-query", {}),
      body: $("#case-body").value,
      extractors: readJson("#case-extractors", []),
      assertions: readJson("#case-assertions", []),
    };
  }
  if (formName === "suite") {
    return {
      project_id: Number($("#suite-project").value),
      name: $("#suite-name").value,
      case_ids: $$('input[name="suite-case"]:checked').map((item) => Number(item.value)),
    };
  }
  return {};
}

async function createRecord(path, payload, successMessage) {
  await api(path, { method: "POST", body: JSON.stringify(payload) });
  await loadBootstrap();
  showToast(successMessage, "success");
}

async function updateRecord(path, payload, successMessage) {
  await api(path, { method: "PUT", body: JSON.stringify(payload) });
  await loadBootstrap();
  showToast(successMessage, "success");
}

async function deleteRecord(path, successMessage) {
  if (!window.confirm("确认删除？")) {
    showToast("已取消删除", "info");
    return false;
  }
  await api(path, { method: "DELETE" });
  await loadBootstrap();
  showToast(successMessage, "success");
  return true;
}

async function openReport(runId) {
  const report = await api(`/api/reports/${runId}`);
  $("#report-detail").innerHTML = `
    <div class="result-title">
      <strong>报告 #${report.id}</strong>
      <span class="badge ${report.status}">${report.status === "passed" ? "通过" : "失败"}</span>
    </div>
    <p>项目：${escapeHtml(report.project?.name || "")}</p>
    <p>环境：${escapeHtml(report.environment?.name || "")}</p>
    <p>总数 ${report.total}，通过 ${report.passed}，失败 ${report.failed}，耗时 ${report.duration_ms} ms</p>
    ${report.results
      .map(
        (result) => `
          <div class="result-item">
            <div class="result-title">
              <strong>${escapeHtml(result.case_name)}</strong>
              <span class="badge ${result.status}">${result.status === "passed" ? "通过" : "失败"}</span>
            </div>
            <pre>${escapeHtml(
              pretty({
                request: result.request_data,
                response: {
                  status_code: result.response_data.status_code,
                  elapsed_ms: result.response_data.elapsed_ms,
                  json: result.response_data.json,
                  body: String(result.response_data.body || "").slice(0, 1200),
                },
                assertions: result.assertions,
                extracted: result.extracted,
                error: result.error,
              }),
            )}</pre>
          </div>
        `,
      )
      .join("")}
  `;
  switchPage("reports");
  showToast("报告详情已打开", "success");
}

function bindEvents() {
  $$(".nav-button").forEach((button) => button.addEventListener("click", () => switchPage(button.dataset.page)));
  $$("[data-page-jump]").forEach((button) => button.addEventListener("click", () => switchPage(button.dataset.pageJump)));

  $("#project-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const payload = formPayload("project");
      if (state.editingProjectId) {
        const editingId = state.editingProjectId;
        await updateRecord(`/api/projects/${editingId}`, payload, "项目已更新，相关位置已同步刷新");
      } else {
        await createRecord("/api/projects", payload, "项目已创建");
      }
      resetProjectForm();
    } catch (error) {
      showToast(`项目操作失败：${error.message}`, "error");
    }
  });

  $("#env-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const payload = formPayload("environment");
      if (state.editingEnvId) {
        const editingId = state.editingEnvId;
        await updateRecord(`/api/environments/${editingId}`, payload, "环境已更新，相关位置已同步刷新");
      } else {
        await createRecord("/api/environments", payload, "环境已保存");
      }
      resetEnvForm();
    } catch (error) {
      showToast(`环境操作失败：${error.message}`, "error");
    }
  });

  $("#debug-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      $("#debug-output").textContent = "请求中";
      const result = await api("/api/debug", { method: "POST", body: JSON.stringify(formPayload("debug")) });
      $("#debug-output").textContent = pretty(result);
      showToast(result.ok ? "请求发送成功" : `请求发送失败：${result.error || "请查看响应结果"}`, result.ok ? "success" : "error");
    } catch (error) {
      $("#debug-output").textContent = error.message;
      showToast(`请求发送失败：${error.message}`, "error");
    }
  });

  $("#case-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const payload = formPayload("case");
      if (state.editingCaseId) {
        const editingId = state.editingCaseId;
        await updateRecord(`/api/test-cases/${editingId}`, payload, "用例已更新");
      } else {
        await createRecord("/api/test-cases", payload, "用例已保存");
      }
      resetCaseForm();
    } catch (error) {
      showToast(`用例操作失败：${error.message}`, "error");
    }
  });

  $("#suite-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await createRecord("/api/suites", formPayload("suite"), "套件已保存");
      $("#suite-name").value = "";
    } catch (error) {
      showToast(`套件操作失败：${error.message}`, "error");
    }
  });

  $("#suite-project").addEventListener("change", renderSuiteCaseList);
  $("#fill-extractor-example").addEventListener("click", () => {
    $("#case-extractors").value = pretty(state.examples.extractors);
    showToast("变量提取示例已填入", "success");
  });
  $("#fill-assertion-example").addEventListener("click", () => {
    $("#case-assertions").value = pretty(state.examples.assertions);
    showToast("断言示例已填入", "success");
  });
  $("#cancel-project-edit").addEventListener("click", () => {
    resetProjectForm();
    showToast("已取消项目编辑", "info");
  });
  $("#cancel-env-edit").addEventListener("click", () => {
    resetEnvForm();
    showToast("已取消环境编辑", "info");
  });
  $("#cancel-case-edit").addEventListener("click", () => {
    resetCaseForm();
    showToast("已取消用例编辑", "info");
  });
  $("#clear-debug").addEventListener("click", () => {
    $("#debug-output").textContent = "等待请求";
    showToast("响应结果已清空", "success");
  });
  $("#refresh-reports").addEventListener("click", async () => {
    try {
      await loadBootstrap();
      showToast("报告列表已刷新", "success");
    } catch (error) {
      showToast(`刷新报告失败：${error.message}`, "error");
    }
  });
  $("#logout-button").addEventListener("click", async () => {
    try {
      await api("/api/auth/logout", { method: "POST", body: JSON.stringify({}) });
      showToast("退出登录成功", "success");
      window.location.href = "/login";
    } catch (error) {
      showToast(`退出登录失败：${error.message}`, "error");
    }
  });

  document.body.addEventListener("click", async (event) => {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    const action = target.dataset.action;
    const id = Number(target.dataset.id);
    try {
      if (action === "edit-project") editProject(id);
      if (action === "delete-project") {
        const deleted = await deleteRecord(`/api/projects/${id}`, "项目已删除，相关位置已同步刷新");
        if (deleted && state.editingProjectId === id) resetProjectForm();
      }
      if (action === "edit-env") editEnv(id);
      if (action === "delete-env") {
        const deleted = await deleteRecord(`/api/environments/${id}`, "环境已删除，相关位置已同步刷新");
        if (deleted && state.editingEnvId === id) resetEnvForm();
      }
      if (action === "edit-case") editCase(id);
      if (action === "delete-case") {
        const deleted = await deleteRecord(`/api/test-cases/${id}`, "用例已删除");
        if (deleted && state.editingCaseId === id) resetCaseForm();
      }
      if (action === "delete-suite") await deleteRecord(`/api/suites/${id}`, "套件已删除");
      if (action === "open-report") await openReport(id);
      if (action === "run-suite") {
        const envId = document.querySelector(`[data-suite-env="${id}"]`)?.value;
        if (!envId) throw new Error("请先创建运行环境");
        setStatus("执行中");
        const report = await api(`/api/suites/${id}/run`, {
          method: "POST",
          body: JSON.stringify({ environment_id: Number(envId) }),
        });
        await loadBootstrap();
        await openReport(report.id);
        showToast(report.status === "passed" ? "套件执行完成：全部通过" : "套件执行完成：存在失败用例", report.status === "passed" ? "success" : "error");
      }
    } catch (error) {
      setStatus("已连接");
      showToast(`操作失败：${error.message}`, "error");
    }
  });
}

function init() {
  setMethodOptions("#debug-method");
  setMethodOptions("#case-method");
  bindEvents();
  loadBootstrap().catch((error) => {
    setStatus("连接失败");
    showToast(`平台初始化失败：${error.message}`, "error");
  });
}

init();
