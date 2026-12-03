// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm chữ cho người đọc của trang "Nhật ký thay đổi" (auditNames.ts): nhãn bảng từ danh mục trên menu và từ bảng
// cố định của lõi, nhãn cột, khóa dòng bỏ đơn vị và rút gọn mã ngẫu nhiên, người sửa theo danh bạ.

import { describe, expect, it } from "vitest";
import { actorLabel, fieldLabel, rowKeyLabel, tableLabel, tableNames } from "./auditNames";
import { directoryOf } from "./directory";
import type { MenuItem } from "./menu";

const item = (config: unknown): MenuItem => ({
  app: "kho",
  app_name: "Kho",
  item: "issues",
  label: "Phiếu xuất",
  component: "catalog",
  config,
  roles: null,
  icon: null,
  on_menu: true,
});

const names = tableNames([
  item({
    source: "app_kho_issues",
    fields: [
      { name: "code", label: "Số phiếu" },
      { name: "store.name", label: "Kho" },
    ],
    detail: { children: [{ id: "lines", label: "Dòng hàng", source: "app_kho_issue_lines", fields: [] }] },
  }),
  item("không phải đối tượng"),
]);

describe("nhãn bảng và cột", () => {
  it("bảng của gói lấy nhãn danh mục kèm tên ứng dụng, bảng con lấy nhãn của loại con", () => {
    expect(tableLabel(names, "app_kho.issues")).toBe("Phiếu xuất (Kho)");
    expect(tableLabel(names, "app_kho.issue_lines")).toBe("Dòng hàng");
  });

  it("bảng của lõi có nhãn cố định, bảng lạ giữ tên gốc", () => {
    expect(tableLabel(names, "core.notifications")).toBe("Thông báo");
    expect(tableLabel(names, "app_khac.bang")).toBe("app_khac.bang");
    expect(tableLabel(names, "app_kho.bang_phu")).toBe("Dữ liệu của Kho");
  });

  it("cột lấy nhãn trường của danh mục, rồi cột chung, không thì tên cột", () => {
    expect(fieldLabel(names, "app_kho.issues", "code")).toBe("Số phiếu");
    expect(fieldLabel(names, "app_kho.issues", "tenant_id")).toBe("Đơn vị");
    expect(fieldLabel(names, "app_kho.issues", "store.name")).toBe("store.name");
    expect(fieldLabel(names, "app_kho.issues", "note")).toBe("note");
  });
});

describe("khóa dòng và người sửa", () => {
  it("bỏ đơn vị, giữ giá trị, rút gọn mã ngẫu nhiên", () => {
    expect(rowKeyLabel({ tenant_id: "xa-a", code: "CS01" })).toBe("CS01");
    expect(rowKeyLabel({ id: "741b8b66-0087-41da-8e3a-6e7e96e0747c" })).toBe("741b8b66…");
    expect(rowKeyLabel({ id: 5 })).toBe("5");
    expect(rowKeyLabel(null)).toBe("");
  });

  it("họ tên trong danh bạ, mã lạ rút gọn, tài khoản CSDL là hệ thống", () => {
    const sub = "72cad7a0-4b11-44a1-8f3a-9167501bd0de";
    const directory = directoryOf([{ sub, username: "admin.a", display_name: "Nguyễn Văn A" }]);
    expect(actorLabel(directory, sub, "tenant_admin")).toBe("Nguyễn Văn A (Quản trị đơn vị)");
    expect(actorLabel(directoryOf([]), sub, null)).toBe("Tài khoản 72cad7a0…");
    expect(actorLabel(directory, "workflow_api", null)).toBe("Hệ thống");
  });
});
