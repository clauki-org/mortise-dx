// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử phần thuần của "Cài đặt thông báo" (ADR 0085): lời giải thích theo trạng thái kênh, khóa VAPID base64url
// thành byte, nhận ra trang không chạy trên HTTPS hay localhost.

import { describe, expect, it } from "vitest";
import { emailHint, pushBlocker } from "./notificationSettings";
import { keyBytes, pushSupport } from "./pushClient";

describe("emailHint", () => {
  it("nói rõ vì sao chưa bật được email", () => {
    expect(emailHint({ available: false, address: "a@b.vn", enabled: true })).toMatch(/chưa cấu hình máy chủ thư/);
    expect(emailHint({ available: false, address: null, enabled: false })).toMatch(/chưa có email/);
    expect(emailHint({ available: true, address: null, enabled: false })).toMatch(/chưa có email/);
    expect(emailHint({ available: true, address: "a@b.vn", enabled: true })).toMatch(/Gửi tới a@b.vn/);
  });
});

describe("pushBlocker", () => {
  it("chặn khi không phải HTTPS, trình duyệt không hỗ trợ hay bản cài chưa có khóa", () => {
    expect(pushBlocker("insecure", "k")).toMatch(/HTTPS hay localhost/);
    expect(pushBlocker("unsupported", "k")).toMatch(/không hỗ trợ/);
    expect(pushBlocker("ok", null)).toMatch(/chưa bật/);
    expect(pushBlocker("ok", "k")).toBeNull();
  });
});

describe("pushClient", () => {
  it("đổi khóa base64url thành byte", () => {
    expect(Array.from(keyBytes("AQID_-8"))).toEqual([1, 2, 3, 255, 239]);
  });

  it("trang không an toàn thì không dùng được đẩy", () => {
    expect(pushSupport({ isSecureContext: false } as typeof globalThis)).toBe("insecure");
    expect(pushSupport({ isSecureContext: true, navigator: {} } as unknown as typeof globalThis)).toBe("unsupported");
  });
});
