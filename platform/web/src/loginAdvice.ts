// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần tư vấn của trang "Đăng nhập" (ADR 0079): luật cố định, xét trên vài điều biết chắc về một đơn vị (có người duyệt
// không, org có bật gói giữ dữ liệu cần bảo vệ không, có đơn vị con không, trang có chạy trên HTTPS không), trả cách
// đăng nhập nên chọn cùng mọi luật đã khớp, mỗi luật một lý do và một điều phải đổi lại. Hàm thuần, không gọi mô hình
// ngôn ngữ, nên cùng dữ liệu luôn ra cùng lời khuyên và kiểm thử được (loginAdvice.test.ts). Lời khuyên chỉ để quản
// trị org đọc; máy chủ không dựa vào nó để cho hay chặn.

import type { LoginUnit, Me, Policy } from "./loginPolicy";
import { roleLabel, roleNoun } from "./roleLabels";

export type AdviceFacts = {
  approvers: number | null;
  /** Tên các gói đang bật của org khai giữ dữ liệu cần bảo vệ */
  protectedApps: string[];
  children: number;
  current: Policy;
  /** Trình duyệt coi trang là ngữ cảnh an toàn (HTTPS hay localhost): điều kiện để Passkey chạy */
  secureContext: boolean;
};

export type Rule = {
  id: string;
  reason: string;
  tradeoff: string;
  /** Phần cách đăng nhập mà luật này khuyên; rỗng với luật chỉ để báo */
  suggests: Partial<Policy>;
};

export type Advice = { recommended: Policy; rules: Rule[] };

const OTP_TRADEOFF =
  "Mỗi lần đăng nhập thêm một bước nhập mã; mọi người của đơn vị phải cài ứng dụng OTP trên điện thoại, ai chưa cài " +
  "thì lần đăng nhập sau gặp trang cài.";

function otpRules(facts: AdviceFacts): Rule[] {
  const rules: Rule[] = [];
  if (facts.approvers !== null && facts.approvers > 0) {
    rules.push({
      id: "approvers",
      reason:
        `Đơn vị có ${facts.approvers} người duyệt hồ sơ. Người duyệt luôn nhập OTP, nhưng ${roleNoun("user")} lập và ` +
        "xem cùng hồ sơ chỉ có mật khẩu: lộ mật khẩu của họ là lộ hồ sơ đang chờ duyệt.",
      tradeoff: OTP_TRADEOFF,
      suggests: { otp: "all" },
    });
  }
  if (facts.protectedApps.length > 0) {
    rules.push({
      id: "protected-data",
      reason: `Đang bật ứng dụng giữ dữ liệu cần bảo vệ (${facts.protectedApps.join(", ")}); tài khoản nào có vai trò của ứng dụng đó cũng đọc, sửa được dữ liệu đó.`,
      tradeoff: OTP_TRADEOFF,
      suggests: { otp: "all" },
    });
  }
  if (facts.children > 0) {
    rules.push({
      id: "parent-unit",
      reason:
        `Đơn vị có ${facts.children} đơn vị con. Tùy vai trò, người của đơn vị cấp trên đọc số tổng hợp, sửa bảng ` +
        "phân cấp thẩm quyền hay làm bước thuộc thẩm quyền cấp trên trong hồ sơ của đơn vị con: lộ một tài khoản là ảnh hưởng nhiều đơn vị.",
      tradeoff: OTP_TRADEOFF,
      suggests: { otp: "all" },
    });
  }
  if (rules.length > 0) return rules;
  if (facts.approvers === null) {
    return [
      {
        id: "approvers-unknown",
        reason:
          "Máy chủ chưa đọc được danh sách người duyệt của đơn vị, nên chưa đủ căn cứ để khuyên đổi OTP; giữ như hiện tại.",
        tradeoff: "Không đổi gì; mở lại trang sau ít phút, nếu vẫn vậy báo bộ phận kỹ thuật kiểm máy chủ đăng nhập.",
        suggests: {},
      },
    ];
  }
  return [
    {
      id: "no-risk-signal",
      reason:
        "Không thấy người duyệt, ứng dụng giữ dữ liệu cần bảo vệ hay đơn vị con: OTP cho người duyệt (và người được gán OTP " +
        "riêng) là đủ.",
      tradeoff: `${roleLabel("user")} chỉ cần mật khẩu; ai biết mật khẩu của một ${roleNoun("user")} thì vào được tài khoản đó.`,
      suggests: { otp: "approvers" },
    },
  ];
}

function passkeyRule(facts: AdviceFacts): Rule {
  if (!facts.secureContext) {
    return {
      id: "passkey-insecure",
      reason: "Trang đang mở qua địa chỉ HTTP thường; trình duyệt chỉ cho dùng Passkey trên HTTPS hay localhost.",
      tradeoff: "Chưa có cách đăng nhập chống được trang đăng nhập giả cho tới khi bản cài chạy HTTPS.",
      suggests: { passkey: false },
    };
  }
  return {
    id: "passkey-secure",
    reason:
      "Passkey (vân tay, khuôn mặt trên điện thoại) chống được trang đăng nhập giả, điều OTP không chống được. Mỗi người " +
      "tự chọn có thêm Passkey hay không; ai phải nhập OTP vẫn nhập OTP.",
    tradeoff:
      "Cần thiết bị hỗ trợ Passkey. Passkey gắn với tên miền của bản cài, đổi tên miền thì phải đăng ký lại; mất " +
      "thiết bị thì báo bộ phận kỹ thuật xóa Passkey cũ.",
    suggests: { passkey: true },
  };
}

/** Cách đăng nhập nên chọn cho một đơn vị và các luật đã khớp, theo thứ tự xét. */
export function advise(facts: AdviceFacts): Advice {
  const rules = [...otpRules(facts), passkeyRule(facts)];
  const recommended = { ...facts.current };
  for (const rule of rules) Object.assign(recommended, rule.suggests);
  return { recommended, rules };
}

export type Warning = { id: string; text: string; self: boolean };

/**
 * Điều sẽ xảy ra khi đổi từ `before` sang `after`, để hiện trong hộp xác nhận. Cảnh báo `self` dùng cùng điều kiện với
 * máy chủ (core/workflow-api/app/login_policy.py): có cảnh báo như vậy thì người đổi phải đánh dấu đã đọc, máy chủ mới
 * nhận; `blocked` là trường hợp máy chủ từ chối hẳn.
 */
export function changeWarnings(unit: LoginUnit, me: Me, before: Policy, after: Policy) {
  const warnings: Warning[] = [];
  let blocked: string | null = null;
  if (before.otp === "approvers" && after.otp === "all") {
    warnings.push({
      id: "otp-up",
      text: "Từ lần đăng nhập sau mọi người của đơn vị phải nhập OTP; ai chưa cài thì gặp trang cài (quét mã QR).",
      self: false,
    });
    if (unit.own && !me.otp_configured) {
      warnings.push({
        id: "self-otp",
        text: "Bạn chưa cài OTP: lần đăng nhập sau bạn phải quét mã QR bằng ứng dụng OTP trên điện thoại trước khi vào được.",
        self: true,
      });
    }
  }
  if (before.otp === "all" && after.otp === "approvers") {
    warnings.push({
      id: "otp-down",
      text:
        "Người chỉ nhập OTP vì chính sách của đơn vị sẽ đăng nhập bằng mật khẩu, và không hoàn thành được bước cần OTP " +
        "theo bảng phân cấp thẩm quyền. Người duyệt và người được gán OTP riêng vẫn nhập OTP.",
      self: false,
    });
  }
  if (before.passkey && !after.passkey) {
    warnings.push({
      id: "passkey-off",
      text: "Passkey đã đăng ký vẫn còn nhưng không dùng để đăng nhập được nữa; mọi người đăng nhập bằng mật khẩu.",
      self: false,
    });
    if (unit.own && !me.password_configured) {
      blocked =
        "Tài khoản của bạn không có mật khẩu; tắt Passkey cho đơn vị của mình thì bạn không đăng nhập lại được.";
    } else if (unit.own && me.via_passkey) {
      warnings.push({
        id: "self-passkey",
        text: "Bạn đang đăng nhập bằng Passkey: lần sau bạn phải dùng mật khẩu, hãy chắc bạn còn nhớ.",
        self: true,
      });
    }
  }
  return { warnings, blocked, needsSelfConfirm: warnings.some((warning) => warning.self) };
}
