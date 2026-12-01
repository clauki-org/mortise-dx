// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần đẩy của service worker (ADR 0085): hiện thông báo khi dịch vụ đẩy chuyển tin của workflow-api tới, bấm vào thì
// mở trang /notices/<mã> của ứng dụng. Tệp chỉ gắn hai bộ nghe sự kiện, không chiếm install, activate hay fetch, nên
// một service worker khác của cùng trang (ví dụ worker của PWA) nạp được bằng importScripts("/push-sw.js") rồi đăng ký
// worker đó thay cho tệp này (src/pushClient.ts, WORKER_URL). Nội dung tin chỉ có câu và đường dẫn.

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    // Tin không đọc được vẫn báo có thông báo mới, để người dùng mở chuông xem.
  }
  const title = typeof data.title === "string" && data.title ? data.title : "Có thông báo mới";
  const url = typeof data.url === "string" && data.url.startsWith("/") ? data.url : "/";
  event.waitUntil(self.registration.showNotification(title, { data: { url }, tag: url, lang: "vi" }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(event.notification.data?.url ?? "/", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      // Đã mở ứng dụng thì chuyển cửa sổ đó tới việc, không mở thêm tab.
      const open = windows.find((client) => new URL(client.url).origin === self.location.origin);
      if (!open) return self.clients.openWindow(target);
      // navigate() từ chối với cửa sổ worker này chưa điều khiển (tab vừa bật đẩy); khi đó mở cửa sổ mới.
      return open
        .navigate(target)
        .then((client) => client?.focus())
        .catch(() => self.clients.openWindow(target));
    }),
  );
});
