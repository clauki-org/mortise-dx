// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử tên gọi vai trò theo bản cài (roleLabels.ts, ADR 0117): mỗi mẫu cài ra đúng tên của mình qua cùng đường đọc
// thương hiệu như main.tsx, bản cài không ghi tên thì tên trung tính, tên sai bỏ cả tệp, và câu có tên vai trò giữa
// câu viết thường chữ đầu.

import { afterEach, describe, expect, it } from "vitest";
import blank from "../../../presets/blank/brand/branding.json?raw";
import chinhQuyen from "../../../presets/chinh-quyen/brand/branding.json?raw";
import dienMatTroi from "../../../presets/dien-mat-troi/brand/branding.json?raw";
import { DEFAULT_BRANDING, parseBranding } from "./branding";
import { advise } from "./loginAdvice";
import {
  parseRoleLabels,
  ROLE_LABEL_DEFAULTS,
  roleLabel,
  roleNoun,
  roleOptions,
  setRoleLabels,
  shownRoles,
} from "./roleLabels";

const userLabelOf = (raw: string) => parseBranding(JSON.parse(raw))?.roleLabels.user;

afterEach(() => setRoleLabels(ROLE_LABEL_DEFAULTS));

describe("tên vai trò theo mẫu cài", () => {
  it("chính quyền gọi Cán bộ, công ty gọi Nhân viên, bản cài trắng và bản không mẫu gọi Thành viên", () => {
    expect(userLabelOf(chinhQuyen)).toBe("Cán bộ");
    expect(userLabelOf(dienMatTroi)).toBe("Nhân viên");
    expect(userLabelOf(blank)).toBe("Thành viên");
    expect(DEFAULT_BRANDING.roleLabels).toEqual(ROLE_LABEL_DEFAULTS);
  });

  it("ba vai trò còn lại giữ tên trung tính ở mọi mẫu", () => {
    for (const raw of [chinhQuyen, dienMatTroi, blank]) {
      const labels = parseBranding(JSON.parse(raw))?.roleLabels;
      expect(labels?.manager).toBe("Người duyệt");
      expect(labels?.tenant_admin).toBe("Quản trị đơn vị");
      expect(labels?.rollup_reader).toBe("Xem số tổng hợp");
    }
  });
});

describe("parseRoleLabels", () => {
  it("khóa không ghi lấy tên trung tính", () => {
    expect(parseRoleLabels(undefined)).toEqual(ROLE_LABEL_DEFAULTS);
    expect(parseRoleLabels({ manager: "Lãnh đạo" })).toEqual({ ...ROLE_LABEL_DEFAULTS, manager: "Lãnh đạo" });
  });

  it("khóa lạ, chữ rỗng hay quá dài thì sai, và parseBranding bỏ cả tệp", () => {
    for (const bad of [{ chairman: "Chủ tịch" }, { user: " " }, { user: "x".repeat(41) }, ["Cán bộ"], "Cán bộ"]) {
      expect(parseRoleLabels(bad)).toBeNull();
    }
    expect(
      parseBranding({ name: "Bản cài", short_name: "Bản cài", color: "blue", role_labels: { chairman: "Chủ tịch" } }),
    ).toBeNull();
  });
});

describe("roleLabel", () => {
  it("dùng tên đã đặt cho bốn vai trò của lõi, vai trò của gói hiện đúng mã", () => {
    setRoleLabels({ ...ROLE_LABEL_DEFAULTS, user: "Nhân viên" });
    expect(roleLabel("user")).toBe("Nhân viên");
    expect(roleNoun("user")).toBe("nhân viên");
    expect(roleNoun("tenant_admin")).toBe("quản trị đơn vị");
    expect(roleLabel("custodian")).toBe("custodian");
    expect(roleOptions()[0]).toEqual({ value: "user", label: "Nhân viên" });
    expect(shownRoles(["offline_access", "manager", "user"])).toEqual(["user", "manager"]);
  });

  it("câu tư vấn đăng nhập gọi vai trò theo tên của bản cài", () => {
    setRoleLabels({ ...ROLE_LABEL_DEFAULTS, user: "Nhân viên" });
    const advice = advise({
      approvers: 0,
      protectedApps: [],
      children: 0,
      current: { otp: "approvers", passkey: false },
      secureContext: true,
    });
    const text = JSON.stringify(advice);
    expect(text).toContain("Nhân viên chỉ cần mật khẩu; ai biết mật khẩu của một nhân viên");
    expect(text).not.toContain("Cán bộ");
  });
});
