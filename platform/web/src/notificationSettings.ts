// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// API "Cài đặt thông báo" của workflow-api (ADR 0085, contracts/workflow-api.openapi.json): lựa chọn email của người
// dùng, khóa VAPID và đăng ký đẩy của trình duyệt này. Địa chỉ email do máy chủ lấy từ token, trang chỉ gửi bật hay
// tắt.

import { callApi } from "./api";
import type { PushSupport } from "./pushClient";

export type ChannelSettings = {
  email: { available: boolean; address: string | null; enabled: boolean };
  push: { key: string | null; subscribed: boolean };
};

const SETTINGS = "/v1/workflow/notification-settings";
const PUSH = "/v1/workflow/push-subscriptions";

/** Đọc lựa chọn; gọi cả ngay sau khi đăng nhập để máy chủ ghi địa chỉ email trong token (email mặc định bật). */
export const fetchChannelSettings = (token: string | undefined, endpoint?: string | null) =>
  callApi<ChannelSettings>(endpoint ? `${SETTINGS}?endpoint=${encodeURIComponent(endpoint)}` : SETTINGS, token);

export const chooseEmail = (token: string | undefined, email: boolean) =>
  callApi<void>(SETTINGS, token, { method: "PUT", body: JSON.stringify({ email }) });

export const savePushSubscription = (token: string | undefined, subscription: PushSubscriptionJSON) =>
  callApi<void>(PUSH, token, {
    method: "PUT",
    body: JSON.stringify({ endpoint: subscription.endpoint, keys: subscription.keys }),
  });

export const removePushSubscription = (token: string | undefined, endpoint: string) =>
  callApi<void>(PUSH, token, { method: "DELETE", body: JSON.stringify({ endpoint }) });

/** Lời giải thích dưới công tắc email. */
export function emailHint(email: ChannelSettings["email"]): string {
  if (!email.address) return "Tài khoản chưa có email đã xác minh; nhờ quản trị đơn vị thêm email.";
  const target = `Gửi tới ${email.address}. Thư chỉ có tên việc và liên kết mở ứng dụng.`;
  // Lựa chọn vẫn lưu được: có hiệu lực ngay khi người vận hành cấu hình máy chủ thư.
  return email.available ? target : `${target} Bản cài chưa cấu hình máy chủ thư nên chưa gửi.`;
}

/** Lời giải thích dưới công tắc đẩy; null là bật được. */
export function pushBlocker(support: PushSupport, key: string | null): string | null {
  if (support === "insecure") return "Trình duyệt chỉ cho thông báo đẩy khi trang mở qua HTTPS hay localhost.";
  if (support === "unsupported") return "Trình duyệt này không hỗ trợ thông báo đẩy.";
  if (!key) return "Bản cài chưa bật thông báo đẩy.";
  return null;
}
