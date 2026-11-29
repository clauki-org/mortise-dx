// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần tư vấn của trang "Đăng nhập" (loginAdvice.ts, ADR 0079): luật nào khớp với dữ liệu nào, mỗi luật có lý do và
// điều đổi lại, lời khuyên cố định với cùng dữ liệu; cảnh báo khi đổi khớp điều kiện máy chủ dùng để hỏi lại hay chặn.

import { describe, expect, it } from "vitest";
import { type AdviceFacts, advise, changeWarnings } from "./loginAdvice";
import type { LoginUnit, Me } from "./loginPolicy";

const quiet: AdviceFacts = {
  approvers: 0,
  protectedApps: [],
  children: 0,
  current: { otp: "approvers", passkey: false },
  secureContext: true,
};
const ids = (facts: AdviceFacts) => advise(facts).rules.map((rule) => rule.id);

describe("advise", () => {
  it("không có dấu hiệu rủi ro thì giữ OTP cho người duyệt", () => {
    const advice = advise(quiet);
    expect(advice.recommended).toEqual({ otp: "approvers", passkey: true });
    expect(ids(quiet)).toEqual(["no-risk-signal", "passkey-secure"]);
  });

  it("người duyệt, gói dữ liệu cần bảo vệ, đơn vị con đều khuyên OTP cho mọi người và cùng được liệt kê", () => {
    const facts = { ...quiet, approvers: 2, protectedApps: ["Cơ sở vật chất xã"], children: 3 };
    const advice = advise(facts);
    expect(advice.recommended.otp).toBe("all");
    expect(ids(facts)).toEqual(["approvers", "protected-data", "parent-unit", "passkey-secure"]);
    expect(advice.rules[0]?.reason).toContain("2 người duyệt");
    expect(advice.rules[1]?.reason).toContain("Cơ sở vật chất xã");
  });

  it("mọi luật có lý do và điều đổi lại", () => {
    const facts = { ...quiet, approvers: 1, children: 1, protectedApps: ["X"] };
    for (const rule of [...advise(facts).rules, ...advise({ ...quiet, secureContext: false }).rules]) {
      expect(rule.reason.length).toBeGreaterThan(20);
      expect(rule.tradeoff.length).toBeGreaterThan(20);
    }
  });

  it("chưa đọc được người duyệt thì không khuyên đổi OTP", () => {
    const facts = { ...quiet, approvers: null, current: { otp: "all" as const, passkey: false } };
    expect(advise(facts).recommended.otp).toBe("all");
    expect(ids(facts)[0]).toBe("approvers-unknown");
  });

  it("trang chạy HTTP thường thì không khuyên Passkey", () => {
    expect(advise({ ...quiet, secureContext: false }).recommended.passkey).toBe(false);
  });

  it("cùng dữ liệu luôn ra cùng lời khuyên", () => {
    const facts = { ...quiet, approvers: 1 };
    expect(advise(facts)).toEqual(advise(facts));
  });
});

const unit = (own: boolean): LoginUnit => ({
  tenant: own ? "tinh-mau" : "xa-b",
  name: "Đơn vị",
  parent: own ? null : "tinh-mau",
  own,
  policy: { otp: "approvers", passkey: true },
  approvers: 0,
  children: 0,
});
const safe: Me = { otp_configured: true, password_configured: true, via_passkey: false };

describe("changeWarnings", () => {
  it("bắt OTP cho chính đơn vị mình khi chưa cài OTP thì cần xác nhận", () => {
    const result = changeWarnings(unit(true), { ...safe, otp_configured: false }, unit(true).policy, {
      otp: "all",
      passkey: true,
    });
    expect(result.needsSelfConfirm).toBe(true);
    expect(result.blocked).toBeNull();
  });

  it("đổi đơn vị khác không có cảnh báo về chính mình", () => {
    const me: Me = { otp_configured: false, password_configured: false, via_passkey: true };
    const result = changeWarnings(unit(false), me, unit(false).policy, { otp: "all", passkey: false });
    expect(result.needsSelfConfirm).toBe(false);
    expect(result.blocked).toBeNull();
    expect(result.warnings.map((warning) => warning.id)).toEqual(["otp-up", "passkey-off"]);
  });

  it("tắt Passkey cho đơn vị mình khi không có mật khẩu thì bị chặn", () => {
    const result = changeWarnings(unit(true), { ...safe, password_configured: false }, unit(true).policy, {
      otp: "approvers",
      passkey: false,
    });
    expect(result.blocked).not.toBeNull();
  });

  it("hạ OTP nói rõ người duyệt vẫn nhập OTP", () => {
    const result = changeWarnings(
      unit(false),
      safe,
      { otp: "all", passkey: false },
      { otp: "approvers", passkey: false },
    );
    expect(result.warnings[0]?.text).toContain("Người duyệt và người được gán OTP riêng vẫn nhập OTP");
  });
});
