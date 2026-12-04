// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Chuông thông báo trên thanh trên (Shell.tsx, ADR 0073): số chưa đọc, danh sách dòng gần nhất, bấm một dòng thì mở
// việc hay hồ sơ và đánh dấu đã đọc. Dữ liệu tới qua subscription (notifications.ts), nên số đổi ngay khi workflow-api
// ghi dòng mới mà không tải lại trang. NoticeList chỉ vẽ, để kiểm thử dựng ra HTML không cần websocket.

import { ActionIcon, Button, Group, Indicator, Popover, ScrollArea, Stack, Text, UnstyledButton } from "@mantine/core";
import { IconBell } from "@tabler/icons-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useMutation } from "urql";
import { formatDateTime } from "./format";
import type { MenuItem } from "./menu";
import {
  badgeText,
  bellLabel,
  feedUrl,
  LIST_SUBSCRIPTION,
  MARK_ALL_READ,
  MARK_READ,
  type Notice,
  noticeLink,
  openFeed,
  UNREAD_SUBSCRIPTION,
} from "./notifications";
import { useSession } from "./session";
import { PENDING_SUBSCRIPTION, type PendingNotice, useSettleNotices } from "./settleNotices";

// loaded: đã nhận số chưa đọc lần đầu; trước đó chuông báo đang tải (aria-busy) thay vì báo không có gì. pending:
// thông báo việc chưa đọc, để đánh dấu đã đọc khi việc không còn chờ người xem (settleNotices.ts).
type Live = { notices: Notice[]; pending: PendingNotice[]; unread: number; connected: boolean; loaded: boolean };

function useNotices(): Live {
  const { getToken } = useSession();
  // Hàm lấy token đổi mỗi lần làm mới token; đọc qua ref để không đóng rồi mở lại websocket mỗi lần như vậy. Kết nối
  // dùng token lúc mở; Hasura đóng kết nối khi token đó hết hạn, và lần nối lại lấy token mới.
  const token = useRef(getToken);
  token.current = getToken;
  const [live, setLive] = useState<Live>({ notices: [], pending: [], unread: 0, connected: false, loaded: false });
  useEffect(() => {
    const feed = openFeed(
      feedUrl(window.location),
      () => token.current(),
      { list: LIST_SUBSCRIPTION, unread: UNREAD_SUBSCRIPTION, pending: PENDING_SUBSCRIPTION },
      {
        onData: (id, data) =>
          setLive((current) => {
            const body = data as {
              core_notifications?: Notice[];
              core_notifications_aggregate?: { aggregate: { count: number } };
            };
            if (id === "list") return { ...current, notices: body.core_notifications ?? [] };
            if (id === "pending") return { ...current, pending: body.core_notifications ?? [] };
            return { ...current, loaded: true, unread: body.core_notifications_aggregate?.aggregate.count ?? 0 };
          }),
        onStatus: (connected) => setLive((current) => ({ ...current, connected })),
      },
    );
    return () => feed.close();
  }, []);
  return live;
}

export function NoticeList({
  notices,
  items,
  connected,
  onOpen,
}: {
  notices: Notice[];
  items: MenuItem[];
  connected: boolean;
  onOpen: (notice: Notice, link: string | null) => void;
}) {
  if (notices.length === 0) {
    return (
      <Text size="sm" c="dimmed" p="sm">
        {connected ? "Chưa có thông báo nào." : "Đang kết nối để nhận thông báo..."}
      </Text>
    );
  }
  return (
    <Stack gap={0} component="ul" aria-label="Danh sách thông báo" style={{ listStyle: "none", margin: 0, padding: 0 }}>
      {notices.map((notice) => (
        <li key={notice.id}>
          <UnstyledButton
            w="100%"
            p="sm"
            onClick={() => onOpen(notice, noticeLink(notice, items))}
            data-unread={notice.read_at === null || undefined}
            style={{ borderBottom: "1px solid var(--mantine-color-gray-2)" }}
          >
            <Text size="sm" fw={notice.read_at === null ? 700 : 400}>
              {notice.title}
            </Text>
            <Text size="xs" c="dimmed">
              {notice.read_at === null ? "Chưa đọc, " : ""}
              {formatDateTime(notice.created_at)}
            </Text>
          </UnstyledButton>
        </li>
      ))}
    </Stack>
  );
}

export function NotificationBell({ items }: { items: MenuItem[] }) {
  const { notices, pending, unread, connected, loaded } = useNotices();
  useSettleNotices(pending);
  const [opened, setOpened] = useState(false);
  const navigate = useNavigate();
  const [, markRead] = useMutation(MARK_READ);
  const [, markAllRead] = useMutation(MARK_ALL_READ);
  const [markFailed, setMarkFailed] = useState(false);
  const readAll = async () => {
    const result = await markAllRead({ at: new Date().toISOString() });
    setMarkFailed(result.error !== undefined);
  };
  const open = (notice: Notice, link: string | null) => {
    if (notice.read_at === null) void markRead({ id: notice.id, at: new Date().toISOString() });
    setOpened(false);
    if (link) navigate(link);
  };
  return (
    // trapFocus: danh sách nằm trong portal, ngoài thứ tự Tab của thanh trên; mở ra thì tiêu điểm vào danh sách, Esc
    // đóng và trả tiêu điểm về chuông.
    <Popover
      opened={opened}
      onChange={setOpened}
      position="bottom-end"
      width={340}
      shadow="md"
      withinPortal
      trapFocus
      returnFocus
    >
      {/* Target bọc thẳng nút để aria-expanded, aria-controls rơi vào nút, không vào khung của số đếm. */}
      <Indicator label={badgeText(unread)} size={18} disabled={unread === 0} color="red" offset={4}>
        <Popover.Target>
          <ActionIcon
            variant="subtle"
            size="lg"
            aria-label={bellLabel(unread)}
            aria-busy={!loaded}
            onClick={() => setOpened((current) => !current)}
          >
            <IconBell size={20} aria-hidden />
          </ActionIcon>
        </Popover.Target>
      </Indicator>
      <Popover.Dropdown p={0}>
        <Group justify="space-between" p="sm" style={{ borderBottom: "1px solid var(--mantine-color-gray-3)" }}>
          <Text fw={700} size="sm">
            Thông báo
          </Text>
          <Button variant="subtle" size="compact-xs" disabled={unread === 0} onClick={() => void readAll()}>
            Đánh dấu đã đọc hết
          </Button>
        </Group>
        {markFailed && (
          <Text role="alert" size="sm" c="red.8" px="sm" pt="xs">
            Chưa đánh dấu được. Kiểm tra kết nối mạng rồi bấm lại.
          </Text>
        )}
        <ScrollArea.Autosize mah={420}>
          <NoticeList notices={notices} items={items} connected={connected} onOpen={open} />
        </ScrollArea.Autosize>
        {/* Email và thông báo đẩy (ADR 0085) chọn ở trang riêng; chuông luôn bật. */}
        <Group p="xs" style={{ borderTop: "1px solid var(--mantine-color-gray-3)" }}>
          <Button
            variant="subtle"
            size="compact-sm"
            onClick={() => {
              setOpened(false);
              navigate("/notification-settings");
            }}
          >
            Cài đặt thông báo
          </Button>
        </Group>
      </Popover.Dropdown>
    </Popover>
  );
}
