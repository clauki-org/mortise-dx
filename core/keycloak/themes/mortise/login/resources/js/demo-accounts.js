/*
 * SPDX-FileCopyrightText: 2026 Mortise DX contributors
 * SPDX-License-Identifier: Apache-2.0
 *
 * Khung "Tài khoản demo" dưới ô đăng nhập của bản demo (ADR 0113). theme.properties nạp tệp này ở mọi trang của theme;
 * chỉ trang có ô tên và mật khẩu mới hỏi workflow-api (/v1/demo-accounts, cùng origin qua cổng) bản cài có mở danh
 * sách không. Bản cài không đặt MORTISE_DEMO_PIN nhận {"enabled": false} và trang giữ nguyên. Danh sách và mật khẩu
 * demo chỉ về sau khi nhập đúng mã PIN; bấm một tài khoản thì điền tên, mật khẩu rồi gửi biểu mẫu của Keycloak như
 * người gõ tay, nên OTP và mọi bước sau vẫn do Keycloak hỏi. Mẫu trang (ftl) và id ô nhập không đổi. Bản cài chỉ chạy
 * trên máy này nhận {"pin": false}: khung mở sẵn danh sách và ô mật khẩu điền sẵn mật khẩu demo, không hỏi mã. Trang
 * nhập OTP điền sẵn mã OTP demo hiện tại (/v1/demo-accounts/otp), người dùng chỉ bấm "Đăng nhập": ở bản cài cục bộ
 * không cần mã; bản cài có mã PIN thì gửi kèm mã người xem đã nhập đúng ở trang trước (giữ trong sessionStorage của
 * thẻ, không vào URL hay log). Trang gửi kèm tên đăng nhập Keycloak hiện trên trang OTP, máy chủ chỉ trả mã cho tài
 * khoản demo còn khóa OTP chung; tài khoản khác giữ ô trống. Trang cài OTP lần đầu (mã QR) không bao giờ điền sẵn.
 * Tên vai trò lấy từ role_labels của danh sách, theo thương hiệu của org (ADR 0117), để trang đăng nhập và giao diện
 * gọi một vai trò cùng một tên.
 */
(() => {
  "use strict";

  const API = "/v1/demo-accounts";
  // Trang nhập OTP là một lần tải trang khác của Keycloak, nên mã PIN đúng phải được giữ lại cho nó. sessionStorage
  // chỉ sống trong thẻ đang mở, đóng thẻ là mất, và trang đăng nhập xóa mã mỗi lần mở; mã không vào URL, cookie hay
  // log. Không xóa ngay sau khi điền OTP: Keycloak từ chối mã thì trang OTP mở lại và cần mã PIN để điền lần nữa.
  const PIN_KEY = "mortise-demo-pin";
  // Chỉ dùng khi phản hồi không có role_labels; phải trùng tên trung tính của core/workflow-api/app/role_labels.py.
  const ROLES = {
    tenant_admin: "Quản trị đơn vị",
    manager: "Người duyệt",
    rollup_reader: "Xem số tổng hợp",
    user: "Thành viên",
  };
  // Đường tài nguyên có phiên bản của Keycloak, lấy từ chính thẻ script: CSS của khung chỉ tải khi khung hiện.
  const base = document.currentScript ? document.currentScript.src.replace(/\/js\/[^/]*$/, "") : "";
  // Ô người dùng đã bấm hay gõ phím vào. Ghi từ sớm, trước khi lời gọi điền sẵn trả về, để biết ô nào không được đè.
  const interacted = new WeakSet();
  document.addEventListener("pointerdown", (event) => interacted.add(event.target), true);
  document.addEventListener("keydown", (event) => interacted.add(event.target), true);

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function start() {
    // Chỉ ô OTP của trang nhập mã (login-otp.ftl). Trang cài OTP lần đầu có ô #totp trong #kc-totp-settings-form:
    // mã ở đó phải tính từ khóa mới hiện trên trang, mã của khóa chung chỉ làm Keycloak báo sai mã.
    const otp = document.querySelector("#kc-otp-login-form #otp");
    if (otp) {
      fillOtp(otp);
      return;
    }
    const form = document.getElementById("kc-form-login");
    if (!form || !document.getElementById("username") || !document.getElementById("password")) return;
    // Mã PIN chỉ cần cho trang OTP ngay sau lần đăng nhập này; khung hỏi lại mã ở mỗi lần mở trang đăng nhập.
    forget();
    fetch(API, { cache: "no-store", credentials: "omit" })
      .then((response) => (response.ok ? response.json() : null))
      .then((state) => {
        if (state && state.enabled) panel(form, state.pin !== false);
      })
      .catch(() => undefined);
  }

  function panel(form, needsPin) {
    if (base) {
      const css = el("link");
      css.rel = "stylesheet";
      css.href = `${base}/css/demo-accounts.css`;
      document.head.append(css);
    }
    const box = el("section", "mortise-demo");
    box.setAttribute("aria-label", "Tài khoản demo");
    const toggle = el("button", "mortise-demo__toggle", "Tài khoản demo");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    const body = el("div", "mortise-demo__body");
    body.id = "mortise-demo-body";
    body.hidden = true;
    toggle.setAttribute("aria-controls", body.id);
    toggle.addEventListener("click", () => {
      body.hidden = !body.hidden;
      toggle.setAttribute("aria-expanded", String(!body.hidden));
      const input = body.querySelector("input");
      if (!body.hidden && input) input.focus();
    });
    box.append(toggle, body);
    form.after(box);
    if (needsPin) {
      body.append(pinForm(body));
      return;
    }
    body.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    const status = el("p", "mortise-demo__error");
    status.setAttribute("role", "alert");
    body.append(status);
    load({}, (data) => {
      status.replaceWith(list(data));
      const password = document.getElementById("password");
      if (password && untouched(password)) password.value = data.password;
    }, (message) => {
      status.textContent = message;
    });
  }

  function pinForm(body) {
    const form = el("form", "mortise-demo__pin");
    form.noValidate = true;
    const label = el("label", "mortise-demo__label", "Mã PIN 4 số");
    label.htmlFor = "mortise-demo-pin";
    const input = el("input", "mortise-demo__input");
    input.id = "mortise-demo-pin";
    input.type = "password";
    input.inputMode = "numeric";
    input.autocomplete = "off";
    input.maxLength = 4;
    const button = el("button", "mortise-demo__open", "Mở danh sách");
    button.type = "submit";
    const error = el("p", "mortise-demo__error");
    error.setAttribute("role", "alert");
    form.append(label, input, button, error);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const pin = input.value.trim();
      if (!/^[0-9]{4}$/.test(pin)) {
        error.textContent = "Mã PIN gồm đúng 4 chữ số.";
        return;
      }
      open(pin, body, { form, error, button });
    });
    return form;
  }

  function open(pin, body, parts) {
    parts.error.textContent = "";
    parts.button.disabled = true;
    load(
      { pin },
      (data) => {
        remember(pin);
        parts.form.replaceWith(list(data));
        const first = body.querySelector("button");
        if (first) first.focus();
      },
      (message) => {
        parts.error.textContent = message;
      },
    ).finally(() => {
      parts.button.disabled = false;
    });
  }

  // Hỏi danh sách; done nhận danh sách, fail nhận câu báo lỗi để hiện cho người xem.
  function load(payload, done, fail) {
    return fetch(API, {
      method: "POST",
      cache: "no-store",
      credentials: "omit",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then((response) =>
        response
          .json()
          .catch(() => null)
          .then((data) => ({ ok: response.ok, status: response.status, data })),
      )
      .then(({ ok, status, data }) => {
        if (ok && data) {
          done(data);
          return;
        }
        fail(
          (data && data.error) ||
            (status === 429 ? "Thử quá nhiều lần; chờ một phút rồi thử lại." : "Không mở được danh sách; thử lại sau."),
        );
      })
      .catch(() => {
        fail("Không kết nối được máy chủ; thử lại sau.");
      });
  }

  function list(data) {
    const wrap = el("div", "mortise-demo__list");
    if (!data.accounts.length) {
      wrap.append(el("p", "mortise-demo__empty", "Bản cài chưa có tài khoản demo nào đang bật."));
      return wrap;
    }
    wrap.append(el("p", "mortise-demo__hint", "Bấm một tài khoản để đăng nhập."));
    const units = new Map();
    for (const account of data.accounts) {
      if (!units.has(account.unit)) units.set(account.unit, []);
      units.get(account.unit).push(account);
    }
    for (const [unit, accounts] of units) {
      const group = el("div", "mortise-demo__unit");
      group.append(el("h2", "mortise-demo__unit-name", unit));
      const items = el("ul", "mortise-demo__accounts");
      for (const account of accounts) {
        const item = el("li");
        const button = el("button", "mortise-demo__account");
        button.type = "button";
        button.append(
          el("span", "mortise-demo__name", account.username),
          el("span", "mortise-demo__role", roleLabel(account, data.role_labels)),
        );
        if (account.otp) button.append(el("span", "mortise-demo__otp", "Cần mã OTP"));
        button.addEventListener("click", () => signIn(account.username, data.password));
        item.append(button);
        items.append(item);
      }
      group.append(items);
      wrap.append(group);
    }
    return wrap;
  }

  // Chỉ điền sẵn ô còn trống mà người dùng chưa bấm, chưa gõ vào. Ô đang được gõ mà bị gán giá trị thì phần gõ tiếp
  // nối vào sau, mật khẩu thành hai lần mật khẩu demo và Keycloak báo sai mật khẩu. Ô có con trỏ vì trang tự đặt
  // (autofocus, như ô OTP của Keycloak) vẫn được điền: coi nó là đã bấm thì trang OTP không bao giờ điền sẵn mã.
  function untouched(input) {
    if (input.value || interacted.has(input)) return false;
    return document.activeElement !== input || input.autofocus;
  }

  // Trang nhập OTP: bản cài cục bộ không đặt mã trả mã OTP ngay; bản cài có mã PIN trả khi kèm đúng mã. Chỉ tài khoản
  // demo còn khóa OTP chung nhận mã: tài khoản có khóa riêng mà điền mã chung thì Keycloak báo sai mã. Nơi khác 404 và
  // ô để trống như thường.
  function fillOtp(input) {
    // Tên đăng nhập Keycloak hiện ở ô chỉ đọc trên trang OTP (template.ftl của keycloak.v2). Không có tên thì không
    // biết tài khoản nào, để trống.
    const shown = document.getElementById("kc-attempted-username");
    const username = shown ? shown.value.trim() : "";
    if (!username) return;
    const pin = recall();
    fetch(`${API}/otp`, {
      method: "POST",
      cache: "no-store",
      credentials: "omit",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pin ? { pin, username } : { username }),
    })
      .then((response) => {
        // Mã đã giữ mà bị từ chối (đã đổi mã PIN): bỏ đi. Giữ lại thì mỗi lần mở trang OTP tốn một lượt sai chung
        // của cả bản cài, tới lúc khóa danh sách của mọi người xem.
        if (response.status === 403) forget();
        return response.ok ? response.json() : null;
      })
      .then((data) => {
        if (!data || !data.code || !untouched(input)) return;
        input.value = data.code;
        const login = document.getElementById("kc-login");
        if (login) login.focus();
      })
      .catch(() => undefined);
  }

  function remember(pin) {
    try {
      sessionStorage.setItem(PIN_KEY, pin);
    } catch {
      // Trình duyệt chặn lưu trữ: trang OTP không điền sẵn, người xem nhập mã từ ứng dụng OTP.
    }
  }

  function recall() {
    try {
      return sessionStorage.getItem(PIN_KEY);
    } catch {
      return null;
    }
  }

  function forget() {
    try {
      sessionStorage.removeItem(PIN_KEY);
    } catch {
      // Không đọc được thì cũng không có gì để xóa.
    }
  }

  // Quản trị đơn vị gốc là quản trị cả org: tên riêng giúp người xem chọn đúng tài khoản để mở các trang của org.
  function roleLabel(account, labels) {
    if (account.role === "tenant_admin" && account.root) return "Quản trị tổ chức";
    return (labels && labels[account.role]) || ROLES[account.role] || account.role;
  }

  function signIn(username, password) {
    document.getElementById("username").value = username;
    document.getElementById("password").value = password;
    const login = document.getElementById("kc-login");
    if (login) login.click();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
