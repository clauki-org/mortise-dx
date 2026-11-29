// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần vẽ của trang "Đăng nhập" (LoginPolicyParts.tsx, ADR 0079): thẻ đơn vị ghi cách đăng nhập bằng chữ, phần tư
// vấn hiện từng luật với lý do và điều đổi lại, nhật ký ghi tên đơn vị. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AdvicePanel, ChangeLog, UnitCard } from "./LoginPolicyParts";
import { advise } from "./loginAdvice";
import type { LoginUnit } from "./loginPolicy";

const html = (node: ReactNode) =>
  renderToStaticMarkup(<MantineProvider>{node}</MantineProvider>).replace(/<style[^>]*>[^<]*<\/style>/g, "");
const noop = () => {};

const unit: LoginUnit = {
  tenant: "xa-b",
  name: "Xã Thanh Tây",
  parent: "tinh-mau",
  own: false,
  policy: { otp: "all", passkey: false },
  approvers: 1,
  children: 0,
};

describe("trang Đăng nhập", () => {
  it("thẻ đơn vị ghi cách đăng nhập bằng chữ và nút chọn có tên đơn vị", () => {
    const page = html(<UnitCard unit={unit} selected={false} onSelect={noop} />);
    expect(page).toContain("OTP: mọi người");
    expect(page).toContain("Passkey: không");
    expect(page).toContain("1 người duyệt");
    expect(page).toContain("Chọn Xã Thanh Tây");
  });

  it("tư vấn hiện mọi luật với lý do và điều đổi lại", () => {
    const advice = advise({
      approvers: 1,
      protectedApps: [],
      children: 0,
      current: unit.policy,
      secureContext: false,
    });
    const page = html(<AdvicePanel advice={advice} onUse={noop} disabled={false} />);
    expect(page).toContain("Nên chọn: OTP: mọi người; Passkey: không");
    expect(page.match(/Đổi lại:/g)?.length).toBe(advice.rules.length);
  });

  it("nhật ký ghi tên đơn vị, người đổi, trước và sau", () => {
    const page = html(
      <ChangeLog
        rows={[
          {
            tenant: "xa-b",
            actor: "admin.tinh",
            before: { otp: "approvers", passkey: false },
            after: unit.policy,
            at: "2026-11-29T08:00:00Z",
          },
        ]}
        names={new Map([["xa-b", "Xã Thanh Tây"]])}
      />,
    );
    expect(page).toContain("Xã Thanh Tây");
    expect(page).toContain("admin.tinh");
    expect(page).toContain("OTP: chỉ người duyệt; Passkey: không");
  });
});
