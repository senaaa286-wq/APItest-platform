let mode = "login";

const $ = (selector) => document.querySelector(selector);
const buttons = Array.from(document.querySelectorAll("[data-auth-mode]"));

function setMessage(text, type = "") {
  const message = $("#auth-message");
  message.textContent = text;
  message.className = type;
}

function setMode(nextMode) {
  mode = nextMode;
  buttons.forEach((button) => button.classList.toggle("active", button.dataset.authMode === mode));
  $("#auth-title").textContent = mode === "login" ? "欢迎回来" : "创建账号";
  $("#auth-submit").textContent = mode === "login" ? "登录" : "注册并登录";
  $("#password").autocomplete = mode === "login" ? "current-password" : "new-password";
  setMessage(mode === "login" ? "初始账号：admin，密码：123456" : "注册成功后会自动登录");
}

async function requestAuth(path, payload) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || "操作失败");
  }
  return data;
}

buttons.forEach((button) => button.addEventListener("click", () => setMode(button.dataset.authMode)));

$("#auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = {
    username: $("#username").value.trim(),
    password: $("#password").value,
  };
  try {
    setMessage(mode === "login" ? "正在登录..." : "正在注册...");
    await requestAuth(mode === "login" ? "/api/auth/login" : "/api/auth/register", payload);
    setMessage(mode === "login" ? "登录成功，正在进入平台..." : "注册成功，正在进入平台...", "success");
    window.setTimeout(() => {
      window.location.href = "/";
    }, 350);
  } catch (error) {
    setMessage(`${mode === "login" ? "登录" : "注册"}失败：${error.message}`, "error");
  }
});
