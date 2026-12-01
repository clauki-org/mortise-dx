// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Bật, tắt thông báo đẩy cho trình duyệt đang dùng (ADR 0085): xin quyền hiện thông báo, đăng ký service worker, đăng
// ký với dịch vụ đẩy của trình duyệt bằng khóa công khai VAPID của bản cài. Mọi lần đăng ký service worker của giao
// diện đi qua registerWorker() và dùng chung worker của PWA (public/sw.js, ADR 0090), worker đó nạp phần đẩy bằng
// importScripts("/push-sw.js"): mỗi phạm vi chỉ có một worker, đăng ký tệp khác ở "/" sẽ thay mất trang mất kết nối.
// Trình duyệt chỉ cho dùng Web Push trên HTTPS hay localhost.

export const WORKER_URL = "/sw.js";

export type PushSupport = "ok" | "insecure" | "unsupported";

export function pushSupport(scope: typeof globalThis = globalThis): PushSupport {
  if (!scope.isSecureContext) return "insecure";
  const nav = scope.navigator as Navigator | undefined;
  if (!nav?.serviceWorker || !("PushManager" in scope) || !("Notification" in scope)) return "unsupported";
  return "ok";
}

/** Khóa VAPID dạng base64url thành byte cho applicationServerKey. */
export function keyBytes(key: string): Uint8Array<ArrayBuffer> {
  const base64 = key
    .replace(/-/g, "+")
    .replace(/_/g, "/")
    .padEnd(Math.ceil(key.length / 4) * 4, "=");
  const raw = atob(base64);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

export const registerWorker = () => navigator.serviceWorker.register(WORKER_URL, { scope: "/" });

/** Đăng ký đẩy hiện có của trình duyệt này, nếu có. */
export async function currentSubscription(): Promise<PushSubscription | null> {
  if (pushSupport() !== "ok") return null;
  const registration = await navigator.serviceWorker.getRegistration("/");
  return (await registration?.pushManager.getSubscription()) ?? null;
}

export class PushRefused extends Error {}

/** Xin quyền và đăng ký; trả đăng ký để gửi lên workflow-api. */
export async function subscribePush(key: string): Promise<PushSubscriptionJSON> {
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    throw new PushRefused(
      "Trình duyệt chưa cho trang hiện thông báo; cho phép trong cài đặt trang của trình duyệt rồi bật lại.",
    );
  }
  await registerWorker();
  const registration = await navigator.serviceWorker.ready;
  const existing = await registration.pushManager.getSubscription();
  const subscription =
    existing ??
    (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) }));
  return subscription.toJSON();
}

/** Hủy đăng ký của trình duyệt này; trả endpoint đã hủy để báo workflow-api, null nếu không có. */
export async function unsubscribePush(): Promise<string | null> {
  const subscription = await currentSubscription();
  if (!subscription) return null;
  await subscription.unsubscribe();
  return subscription.endpoint;
}
