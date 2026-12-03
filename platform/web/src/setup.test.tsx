// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm trang thiết lập lần đầu (setup.ts, SetupParts.tsx, ADR 0109): lời gọi không mang token và gửi mã trong thân,
// 404 và 410 thành màn hình đóng chứ không phải lỗi, chọn gói kéo theo gói nó cần và bỏ gói cần nó, kiểm tên org và
// tên đăng nhập như máy chủ, ba bước ghi đúng chữ, mật khẩu tạm hiện kèm lời cảnh báo. Dựng ra HTML bằng
// react-dom/server.

import { MantineProvider } from "@mantine/core";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ClosedView, CodeStep, DoneView, OrgStep, StepHeader } from "./SetupParts";
import { checkCode, completeSetup, fetchGate, orgProblem, type SetupApp, toggleApp, usernameProblem } from "./setup";

const html = (node: ReactNode) =>
  renderToStaticMarkup(<MantineProvider>{node}</MantineProvider>).replace(/<style[^>]*>[^<]*<\/style>/g, "");

const apps: SetupApp[] = [
  { app: "supplies", name: "Kho", requires: [], enabled: false },
  { app: "field", name: "Hiện trường", requires: ["supplies"], enabled: false },
  { app: "letters", name: "Công văn", description: "Sổ văn bản đến, đi", requires: [], enabled: false },
];

const reply = (status: number, body: unknown) =>
  vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

afterEach(() => vi.unstubAllGlobals());

describe("trang thiết lập: API", () => {
  it("mở khi máy chủ trả open", async () => {
    vi.stubGlobal("fetch", reply(200, { state: "open" }));
    expect(await fetchGate()).toEqual({ open: true });
  });

  it("404 và 410 là trang đóng kèm lời của máy chủ, không phải lỗi", async () => {
    vi.stubGlobal("fetch", reply(410, { error: "Bản cài đã thiết lập xong, trang này đã khóa." }));
    expect(await fetchGate()).toEqual({
      open: false,
      done: true,
      message: "Bản cài đã thiết lập xong, trang này đã khóa.",
    });
    vi.stubGlobal("fetch", reply(404, { error: "Bản cài này không có bước thiết lập." }));
    expect(await fetchGate()).toMatchObject({ open: false, done: false });
  });

  it("gửi mã trong thân, không token", async () => {
    const fetch = reply(200, { apps });
    vi.stubGlobal("fetch", fetch);
    await checkCode("ABCD-EFGH");
    const [path, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(path).toBe("/v1/setup/code");
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
    expect(JSON.parse(String(init.body))).toEqual({ code: "ABCD-EFGH" });
  });

  it("mã sai báo lời của máy chủ", async () => {
    vi.stubGlobal("fetch", reply(403, { error: "Mã thiết lập không đúng; còn 9 lần thử." }));
    await expect(
      completeSetup({
        code: "x",
        org_name: "Org",
        apps: [],
        admin: { username: "a.b", display_name: "A", email: null },
      }),
    ).rejects.toThrow("còn 9 lần thử");
  });
});

describe("trang thiết lập: chọn gói và kiểm dữ liệu", () => {
  it("chọn gói kéo theo gói nó cần, bỏ gói cần thì bỏ gói dùng", () => {
    const withField = toggleApp(apps, [], "field", true);
    expect(withField).toEqual(["supplies", "field"]);
    expect(toggleApp(apps, withField, "supplies", false)).toEqual([]);
    expect(toggleApp(apps, withField, "field", false)).toEqual(["supplies"]);
  });

  it("tên org và tên đăng nhập theo giới hạn của máy chủ", () => {
    expect(orgProblem("  ")).not.toBeNull();
    expect(orgProblem("Công ty Điện lạnh Bắc Hà")).toBeNull();
    expect(usernameProblem("admin.bacha")).toBeNull();
    expect(usernameProblem("Quản Trị")).not.toBeNull();
    expect(usernameProblem("ab")).not.toBeNull();
  });
});

describe("trang thiết lập: giao diện", () => {
  it("ghi bước hiện tại trên tổng số bước", () => {
    expect(html(<StepHeader step={1} />)).toContain("Bước 2/3: Tên tổ chức và ứng dụng");
  });

  it("ô mã không tự điền và nút tắt khi chưa nhập", () => {
    const page = html(<CodeStep code="" busy={false} onCode={() => {}} onNext={() => {}} />);
    expect(page).toContain("Mã thiết lập");
    expect(page).toMatch(/autocomplete="off"/i);
    expect(page).toMatch(/<button[^>]*disabled/);
  });

  it("gói ghi gói nó cần", () => {
    const page = html(
      <OrgStep
        orgName=""
        orgError={null}
        apps={apps}
        chosen={["supplies"]}
        onOrgName={() => {}}
        onToggle={() => {}}
        onBack={() => {}}
        onNext={() => {}}
      />,
    );
    expect(page).toContain("Cần ứng dụng Kho");
    expect(page).toContain("Sổ văn bản đến, đi");
  });

  it("màn hình xong hiện mật khẩu tạm một lần", () => {
    const page = html(
      <DoneView
        done={{
          org_name: "Công ty Điện lạnh Bắc Hà",
          apps: ["supplies", "letters"],
          user: { username: "admin.bacha", display_name: "Quản trị", enabled: true },
          password: "abcdEFGH234567",
        }}
        onSignIn={() => {}}
      />,
    );
    expect(page).toContain("abcdEFGH234567");
    expect(page).toContain("chỉ hiện một lần");
    expect(page).toContain("với 2 ứng dụng");
  });

  it("tài khoản chưa bật được thì báo nhờ người vận hành", () => {
    const done = {
      org_name: "Org",
      apps: [],
      user: { username: "admin.bacha", display_name: "Quản trị", enabled: false },
      password: "abcdEFGH234567",
    };
    expect(html(<DoneView done={done} onSignIn={() => {}} />)).toContain("Tài khoản chưa bật được");
    expect(
      html(<DoneView done={{ ...done, user: { ...done.user, enabled: true } }} onSignIn={() => {}} />),
    ).not.toContain("chưa bật được");
  });

  it("trang đã khóa ghi lý do", () => {
    expect(html(<ClosedView done message="Đã khóa." onHome={() => {}} />)).toContain("Bản cài đã thiết lập");
  });
});
