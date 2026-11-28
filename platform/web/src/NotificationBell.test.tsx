// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm chuông thông báo (ADR 0073): nhãn cho trình đọc màn hình theo số chưa đọc, số rút gọn, bấm mở đúng việc hay
// hồ sơ của mục theo dõi có quy trình đó, danh sách phân biệt dòng chưa đọc, và kênh websocket theo giao thức
// graphql-transport-ws (token trong connection_init, subscribe sau ack, trả lời ping, nối lại khi mất kết nối, không
// nối lại sau khi đóng). Websocket được thay bằng bản giả; danh sách dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { MenuItem } from "./menu";
import { NoticeList } from "./NotificationBell";
import { badgeText, bellLabel, feedUrl, type Notice, noticeLink, openFeed, type SocketFactory } from "./notifications";

const notice = (overrides: Partial<Notice> = {}): Notice => ({
  id: "n1",
  kind: "task",
  process: "supply-request",
  case_id: "c1",
  task_id: "t1",
  title: "Đề nghị cấp vật tư chờ duyệt",
  created_at: "2026-11-28T03:00:00Z",
  read_at: null,
  ...overrides,
});

const cases: MenuItem = {
  app: "supplies-commune",
  app_name: "Kho vật tư",
  item: "my-requests",
  label: "Đề nghị của tôi",
  component: "cases",
  config: { title: "Đề nghị của tôi", processes: ["supply-request"] },
  roles: null,
  icon: null,
  on_menu: true,
} as MenuItem;

describe("chuông thông báo", () => {
  it("nút chỉ có icon nên nhãn nói số chưa đọc", () => {
    expect(bellLabel(0)).toBe("Thông báo, không có thông báo mới");
    expect(bellLabel(3)).toBe("Thông báo, 3 chưa đọc");
    expect(badgeText(7)).toBe("7");
    expect(badgeText(120)).toBe("99+");
  });

  it("việc mở bảng việc, hồ sơ mở mục theo dõi hồ sơ của quy trình", () => {
    expect(noticeLink(notice(), [])).toBe("/tasks/t1");
    expect(noticeLink(notice({ kind: "due" }), [])).toBe("/tasks/t1");
    expect(noticeLink(notice({ kind: "ended", task_id: null }), [cases])).toBe("/apps/supplies-commune/my-requests/c1");
    expect(noticeLink(notice({ kind: "step" }), [cases])).toBe("/apps/supplies-commune/my-requests/c1");
    // Không gói nào theo dõi quy trình này: bấm chỉ đánh dấu đã đọc.
    expect(noticeLink(notice({ kind: "ended", process: "khac" }), [cases])).toBeNull();
  });

  it("danh sách in đậm dòng chưa đọc và ghi rõ chữ", () => {
    const html = renderToStaticMarkup(
      <MantineProvider>
        <NoticeList
          notices={[notice(), notice({ id: "n2", title: "Đã đọc rồi", read_at: "2026-11-28T04:00:00Z" })]}
          items={[]}
          connected
          onOpen={() => {}}
        />
      </MantineProvider>,
    );
    expect(html).toContain("Đề nghị cấp vật tư chờ duyệt");
    expect(html.match(/data-unread="true"/g)).toHaveLength(1);
    expect(html.match(/Chưa đọc/g)).toHaveLength(1);
  });

  it("chưa có dòng thì nói đang kết nối hay chưa có thông báo", () => {
    const render = (connected: boolean) =>
      renderToStaticMarkup(
        <MantineProvider>
          <NoticeList notices={[]} items={[]} connected={connected} onOpen={() => {}} />
        </MantineProvider>,
      );
    expect(render(true)).toContain("Chưa có thông báo nào.");
    expect(render(false)).toContain("Đang kết nối");
  });

  it("địa chỉ websocket theo giao thức của trang", () => {
    expect(feedUrl({ protocol: "https:", host: "tinh.example" })).toBe("wss://tinh.example/v1/graphql");
    expect(feedUrl({ protocol: "http:", host: "localhost:9080" })).toBe("ws://localhost:9080/v1/graphql");
  });
});

describe("kênh subscription", () => {
  type Fake = ReturnType<SocketFactory> & { sent: unknown[]; protocol: string };
  const setup = () => {
    const sockets: Fake[] = [];
    const connect: SocketFactory = (_url, protocol) => {
      const socket: Fake = {
        sent: [],
        protocol,
        send: (data: string) => socket.sent.push(JSON.parse(data)),
        close: vi.fn(),
        onopen: null,
        onmessage: null,
        onclose: null,
      };
      sockets.push(socket);
      return socket;
    };
    const timers: (() => void)[] = [];
    const data = vi.fn();
    const status = vi.fn();
    let token = "tok1";
    const feed = openFeed(
      "ws://x/v1/graphql",
      () => token,
      { list: "subscription { a }" },
      { onData: data, onStatus: status },
      connect,
      (run) => timers.push(run),
    );
    const message = (socket: Fake, body: object) => socket.onmessage?.({ data: JSON.stringify(body) } as MessageEvent);
    return { sockets, timers, data, status, feed, message, setToken: (next: string) => (token = next) };
  };

  it("gửi token trong connection_init, subscribe sau ack, trả lời ping, chuyển dữ liệu", () => {
    const { sockets, data, status, message } = setup();
    const [socket] = sockets;
    if (!socket) throw new Error("chưa mở websocket");
    expect(socket.protocol).toBe("graphql-transport-ws");
    socket.onopen?.(new Event("open"));
    expect(socket.sent).toEqual([{ type: "connection_init", payload: { headers: { Authorization: "Bearer tok1" } } }]);
    message(socket, { type: "connection_ack" });
    expect(status).toHaveBeenCalledWith(true);
    expect(socket.sent[1]).toEqual({ id: "list", type: "subscribe", payload: { query: "subscription { a }" } });
    message(socket, { type: "ping" });
    expect(socket.sent[2]).toEqual({ type: "pong" });
    message(socket, { type: "next", id: "list", payload: { data: { a: 1 } } });
    expect(data).toHaveBeenCalledWith("list", { a: 1 });
  });

  it("mất kết nối thì nối lại bằng token mới; đã đóng thì thôi", () => {
    const { sockets, timers, status, feed, setToken } = setup();
    sockets[0]?.onclose?.({} as CloseEvent);
    expect(status).toHaveBeenCalledWith(false);
    setToken("tok2");
    timers.shift()?.();
    sockets[1]?.onopen?.(new Event("open"));
    expect(sockets[1]?.sent[0]).toEqual({
      type: "connection_init",
      payload: { headers: { Authorization: "Bearer tok2" } },
    });
    feed.close();
    expect(sockets[1]?.close).toHaveBeenCalledWith(1000);
    sockets[1]?.onclose?.({} as CloseEvent);
    expect(timers).toHaveLength(0);
  });
});
