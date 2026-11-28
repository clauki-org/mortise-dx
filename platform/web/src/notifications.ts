// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thông báo trong ứng dụng (ADR 0073): câu GraphQL, đường dẫn khi bấm và kênh thời gian thực. workflow-api ghi dòng
// vào core.notifications; Hasura chỉ trả dòng của người đăng nhập trong tenant của họ, nên giao diện không tự lọc.
// Dòng mới tới qua GraphQL subscription (giao thức graphql-transport-ws) trên websocket qua cổng; trình duyệt không gửi
// được header khi mở websocket, nên token đi trong tin connection_init. NotificationBell.tsx dùng các hàm ở đây.

import { itemPath, type MenuItem, rowPath } from "./menu";

export type Notice = {
  id: string;
  kind: "task" | "due" | "step" | "ended";
  process: string;
  case_id: string;
  task_id: string | null;
  title: string;
  created_at: string;
  read_at: string | null;
};

// Số dòng gần nhất trên danh sách; số chưa đọc đếm riêng trên toàn bảng nên vẫn đúng khi nhiều hơn.
export const LIST_SIZE = 20;
export const LIST_SUBSCRIPTION = `subscription { core_notifications(order_by: [{ created_at: desc }, { id: desc }], limit: ${LIST_SIZE}) { id kind process case_id task_id title created_at read_at } }`;
export const UNREAD_SUBSCRIPTION =
  "subscription { core_notifications_aggregate(where: { read_at: { _is_null: true } }) { aggregate { count } } }";
// Giá trị gửi lên bị bỏ qua: trigger của bảng đặt read_at bằng giờ máy chủ, một lần (ADR 0073).
export const MARK_READ =
  "mutation ($id: uuid!, $at: timestamptz!) { update_core_notifications_by_pk(pk_columns: { id: $id }, _set: { read_at: $at }) { id } }";
export const MARK_ALL_READ =
  "mutation ($at: timestamptz!) { update_core_notifications(where: { read_at: { _is_null: true } }, _set: { read_at: $at }) { affected_rows } }";

/** Nơi mở khi bấm: việc trên bảng việc, hay hồ sơ trên mục theo dõi hồ sơ của gói có quy trình đó; null nếu không có. */
export function noticeLink(notice: Notice, items: MenuItem[]): string | null {
  if ((notice.kind === "task" || notice.kind === "due") && notice.task_id) {
    return `/tasks/${encodeURIComponent(notice.task_id)}`;
  }
  // Người lập theo dõi hồ sơ ở mục `cases` của gói (ADR 0032); bước mới của hồ sơ không phải việc của họ.
  const item = items.find((entry) => entry.component === "cases" && processesOf(entry.config).includes(notice.process));
  return item ? rowPath(itemPath(item), notice.case_id) : null;
}

function processesOf(config: unknown): string[] {
  const processes = (config as { processes?: unknown } | null)?.processes;
  return Array.isArray(processes) ? processes.filter((p): p is string => typeof p === "string") : [];
}

/** Nhãn của nút chuông cho trình đọc màn hình: nút chỉ có icon (AGENTS.md). */
export const bellLabel = (unread: number) =>
  unread > 0 ? `Thông báo, ${unread} chưa đọc` : "Thông báo, không có thông báo mới";

/** Số trên chuông; quá 99 thì rút gọn để không tràn nút. */
export const badgeText = (unread: number) => (unread > 99 ? "99+" : String(unread));

export type Feed = { close: () => void };
type Handlers = { onData: (id: string, data: unknown) => void; onStatus: (connected: boolean) => void };
type Socket = Pick<WebSocket, "send" | "close"> & {
  onopen: ((event: Event) => void) | null;
  onmessage: ((event: MessageEvent) => void) | null;
  onclose: ((event: CloseEvent) => void) | null;
};
export type SocketFactory = (url: string, protocol: string) => Socket;

const PROTOCOL = "graphql-transport-ws";
// Chờ trước khi nối lại, tăng dần tới trần: máy chủ đang dừng thì không bị gọi dồn dập.
const RETRY_MS = [1_000, 2_000, 5_000, 10_000, 30_000];

export const feedUrl = (location: Pick<Location, "protocol" | "host">) =>
  `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/v1/graphql`;

/**
 * Mở websocket tới Hasura và giữ các subscription `queries` (id -> câu) cho tới khi close(). Mất kết nối (mạng, token
 * hết hạn khiến Hasura đóng kết nối) thì nối lại với token mới nhất; dữ liệu đầy đủ tới lại ngay sau khi nối.
 */
export function openFeed(
  url: string,
  getToken: () => string | undefined,
  queries: Record<string, string>,
  handlers: Handlers,
  connect: SocketFactory = (u, p) => new WebSocket(u, p),
  schedule: (run: () => void, ms: number) => unknown = setTimeout,
): Feed {
  let closed = false;
  let failures = 0;
  let socket: Socket | null = null;
  const open = () => {
    if (closed) return;
    let current: Socket;
    try {
      current = connect(url, PROTOCOL);
    } catch (error) {
      // Trình duyệt từ chối mở (địa chỉ sai, CSP chặn): coi như mất kết nối và thử lại sau, không làm hỏng khung trang.
      console.warn("Không mở được kênh thông báo", error);
      handlers.onStatus(false);
      schedule(open, RETRY_MS[Math.min(failures, RETRY_MS.length - 1)] ?? 30_000);
      failures += 1;
      return;
    }
    socket = current;
    current.onopen = () => {
      const token = getToken();
      current.send(
        JSON.stringify({
          type: "connection_init",
          payload: token ? { headers: { Authorization: `Bearer ${token}` } } : {},
        }),
      );
    };
    current.onmessage = (event) => {
      const message = JSON.parse(String(event.data)) as { type: string; id?: string; payload?: { data?: unknown } };
      if (message.type === "connection_ack") {
        failures = 0;
        handlers.onStatus(true);
        for (const [id, query] of Object.entries(queries))
          current.send(JSON.stringify({ id, type: "subscribe", payload: { query } }));
      } else if (message.type === "ping") {
        current.send(JSON.stringify({ type: "pong" }));
      } else if (message.type === "next" && message.id) {
        handlers.onData(message.id, message.payload?.data);
      } else if (message.type === "error") {
        // Câu sai hay thiếu quyền: nối lại cũng không khỏi, nên chỉ ghi để người phát triển thấy.
        console.warn("Subscription thông báo bị từ chối", message.payload);
      }
    };
    current.onclose = () => {
      if (socket !== current) return;
      handlers.onStatus(false);
      if (closed) return;
      schedule(open, RETRY_MS[Math.min(failures, RETRY_MS.length - 1)] ?? 30_000);
      failures += 1;
    };
  };
  open();
  return {
    close: () => {
      closed = true;
      socket?.close(1000);
    },
  };
}
