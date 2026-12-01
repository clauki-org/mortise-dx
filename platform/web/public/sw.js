// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Service worker của giao diện (ADR 0090): mất mạng khi mở một trang thì hiện offline.html thay vì lỗi của trình
// duyệt. Không lưu gì khác: API, dữ liệu nghiệp vụ và tệp tĩnh luôn đi thẳng ra mạng như khi không có service worker.
// main.tsx đăng ký tệp này ở /sw.js để phạm vi là cả trang.
//
// Mở rộng: một tính năng khác (ví dụ thông báo đẩy) thêm một dòng importScripts("/sw-<tên>.js") ngay dưới chú thích
// này. Tệp đó tự gắn listener của mình (push, notificationclick) ở cấp cao nhất; importScripts chỉ chạy được lúc nạp
// tệp, không gọi được trong listener.
importScripts("/push-sw.js");

// Đổi tên khi offline.html đổi để activate xóa bản cũ. Chỉ xóa cache của trang mất kết nối: mô-đun nạp thêm (thông
// báo đẩy) có thể giữ cache riêng.
const CACHE_PREFIX = "mortise-offline-";
const CACHE = `${CACHE_PREFIX}v1`;
const OFFLINE_PAGE = "/offline.html";

// Keycloak (/auth) và API (/v1) đứng cùng origin sau cổng. Không đụng tới chúng để chuyển hướng đăng nhập OIDC và
// lỗi thật của máy chủ đi nguyên vẹn tới trình duyệt.
const PASS_THROUGH = ["/auth", "/v1"];

function passesThrough(url) {
  return (
    url.origin !== self.location.origin ||
    PASS_THROUGH.some((p) => url.pathname === p || url.pathname.startsWith(`${p}/`))
  );
}

function isOldOfflineCache(key) {
  return key.startsWith(CACHE_PREFIX) && key !== CACHE;
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.add(new Request(OFFLINE_PAGE, { cache: "reload" })))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter(isOldOfflineCache).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

// Chỉ yêu cầu mở trang (navigate) mới qua đây, và vẫn đi mạng trước: có mạng thì trả đúng phản hồi của máy chủ, kể cả
// chuyển hướng. Mọi yêu cầu khác (fetch của API, ảnh, script) không gọi respondWith nên trình duyệt tự xử lý.
self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.mode !== "navigate" || request.method !== "GET" || passesThrough(new URL(request.url))) return;
  event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_PAGE).then((page) => page || Response.error())));
});
