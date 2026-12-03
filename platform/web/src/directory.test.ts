// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm danh bạ người dùng (directory.ts): họ tên theo tên đăng nhập và mã tài khoản, không có thì giữ giá trị đã lưu.

import { describe, expect, it } from "vitest";
import { directoryOf, personName } from "./directory";

describe("personName", () => {
  const directory = directoryOf([
    { sub: "s1", username: "admin.a", display_name: "Nguyễn Văn A" },
    { sub: "s2", username: "user.a", display_name: " " },
    { sub: "s3", username: "lạ", display_name: 1 as unknown as string },
  ]);

  it("tên đăng nhập có trong danh bạ thì hiện họ tên", () => {
    expect(personName(directory, "admin.a")).toBe("Nguyễn Văn A");
    expect(directory.bySub.get("s1")).toBe("Nguyễn Văn A");
  });

  it("không có trong danh bạ hay không có tên hiển thị thì giữ tên đăng nhập", () => {
    expect(personName(directory, "user.a")).toBe("user.a");
    expect(personName(directory, "nguoi.khac")).toBe("nguoi.khac");
    expect(personName(directory, null)).toBeNull();
  });
});
