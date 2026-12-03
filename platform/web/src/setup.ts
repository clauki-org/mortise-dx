// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của trang thiết lập lần đầu /setup (ADR 0109): lời gọi /v1/setup theo
// contracts/workflow-api.openapi.json (kiểu ở đây chép đúng schema của hợp đồng) và quy tắc chọn gói. Trang mở khi
// chưa đăng nhập nên không gửi token; workflow-api đòi mã thiết lập và tự kiểm mọi thứ, trình duyệt chỉ gửi lựa chọn.
// SetupPage.tsx giữ trạng thái, SetupParts.tsx vẽ.

import { ApiError, callApi } from "./api";

export const SETUP_PATH = "/setup";

export type SetupApp = {
  app: string;
  name: string;
  description?: string | null;
  /** Gói phải chọn cùng thì gói này mới chạy */
  requires: string[];
  enabled: boolean;
};
export type SetupAdmin = { username: string; display_name: string; email: string | null };
export type SetupRequest = { code: string; org_name: string; apps: string[]; admin: SetupAdmin };
export type SetupDone = {
  org_name: string;
  apps: string[];
  user: { username: string; display_name: string; enabled: boolean };
  password: string;
};

/** Trạng thái trang: open, hay lý do đóng (không có bước thiết lập, đã xong) kèm lời của máy chủ. */
export type SetupGate = { open: true } | { open: false; done: boolean; message: string };

export async function fetchGate(): Promise<SetupGate> {
  try {
    await callApi<{ state: string }>("/v1/setup", undefined);
    return { open: true };
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 410)) {
      return { open: false, done: error.status === 410, message: error.message };
    }
    throw error;
  }
}

export const checkCode = (code: string) =>
  callApi<{ apps: SetupApp[] }>("/v1/setup/code", undefined, {
    method: "POST",
    body: JSON.stringify({ code }),
  });

export const completeSetup = (request: SetupRequest) =>
  callApi<SetupDone>("/v1/setup/complete", undefined, { method: "POST", body: JSON.stringify(request) });

/** Lỗi 410 của bất kỳ bước nào nghĩa là bản cài vừa được thiết lập ở nơi khác: trang chuyển sang trạng thái khóa. */
export const isClosed = (error: unknown) => error instanceof ApiError && error.status === 410;

/** Chọn hay bỏ một gói, kéo theo gói nó cần khi chọn và bỏ gói cần nó khi bỏ, để lựa chọn luôn gửi được. */
export function toggleApp(apps: SetupApp[], chosen: string[], app: string, on: boolean): string[] {
  const next = new Set(chosen);
  const add = (name: string) => {
    if (next.has(name)) return;
    next.add(name);
    for (const needed of apps.find((a) => a.app === name)?.requires ?? []) add(needed);
  };
  const drop = (name: string) => {
    if (!next.has(name)) return;
    next.delete(name);
    for (const user of apps.filter((a) => a.requires.includes(name))) drop(user.app);
  };
  if (on) add(app);
  else drop(app);
  return apps.map((a) => a.app).filter((name) => next.has(name));
}

/** Tên gói mà `app` cần, để ghi dưới ô chọn. */
export const requiredNames = (apps: SetupApp[], app: SetupApp) =>
  app.requires.map((name) => apps.find((a) => a.app === name)?.name ?? name);

/** Kiểm trước khi gửi, cùng giới hạn với workflow-api (user_rules.py, setup_rules.py); máy chủ vẫn kiểm lại. */
export function orgProblem(name: string): string | null {
  const trimmed = name.trim().replace(/\s+/g, " ");
  return trimmed.length < 1 || trimmed.length > 100 ? "Tên tổ chức dài 1 đến 100 ký tự." : null;
}

export function usernameProblem(username: string): string | null {
  return /^[a-z0-9][a-z0-9._-]{2,49}$/.test(username.trim().toLowerCase())
    ? null
    : "3 đến 50 ký tự: chữ thường không dấu, số, dấu chấm, gạch dưới, gạch ngang; ví dụ admin.bacha.";
}
