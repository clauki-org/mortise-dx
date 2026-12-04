// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung lịch sử bên phải của "Tạo ứng dụng bằng trợ lý" (ADR 0115): các cuộc trò chuyện soạn bản nháp của chính quản
// trị đơn vị còn trong hạn giữ, mỗi cuộc mở lại được với đủ tin và bản nháp. Danh sách chỉ tải khi khung mở, để không
// tốn lượt gọi trong giới hạn tần suất của trợ lý ở cổng. PackageDraftPage.tsx đặt khung vào ChatLayout.tsx và nhận
// cuộc đã đọc qua `onOpen`.

import { Badge, Button, Group, Stack, Text, UnstyledButton } from "@mantine/core";
import { useMutation, useQuery } from "@tanstack/react-query";
import { formatDayTime } from "./format";
import type { Turn } from "./PackageDraftChat";
import { type DraftConversation, listDraftConversations, readDraftConversation } from "./packageDraft";
import { ErrorNotice } from "./States";
import { useSession } from "./session";

export const DRAFT_HISTORY_KEY = ["package-draft-conversations"];

/** Lượt đã giữ ở dịch vụ thành lượt trên màn hình, mã theo thứ tự để lượt gửi tiếp có mã lớn hơn. */
export const restored = (conversation: DraftConversation): Turn[] =>
  conversation.turns.map((turn, id) => ({ id, text: turn.message, state: "done", draft: turn.draft }));

type Props = { open: boolean; current: string; onOpen: (conversation: DraftConversation) => void };

export function PackageDraftHistory({ open, current, onOpen }: Props) {
  const { getToken } = useSession();
  const list = useQuery({
    queryKey: DRAFT_HISTORY_KEY,
    queryFn: () => listDraftConversations(getToken()),
    enabled: open,
  });
  const reading = useMutation({
    mutationFn: (conversation: string) => readDraftConversation(getToken(), conversation),
    onSuccess: onOpen,
  });
  const conversations = list.data ?? [];
  return (
    <Stack gap="sm">
      <Text size="xs" c="dimmed">
        Cuộc trò chuyện soạn bản nháp được giữ trong một thời gian theo cấu hình của hệ thống, chỉ bạn xem được. Mở lại
        một cuộc để xem các tin, bản nháp và gửi tiếp.
      </Text>
      {list.isError && <ErrorNotice title="Chưa tải được lịch sử" error={list.error} />}
      {reading.isError && <ErrorNotice title="Chưa mở được cuộc trò chuyện" error={reading.error} />}
      {list.isSuccess && conversations.length === 0 && <Text size="sm">Chưa có cuộc trò chuyện nào.</Text>}
      {conversations.length > 0 && (
        <Stack component="ul" aria-label="Lịch sử trò chuyện" gap={6} p={0} m={0} style={{ listStyle: "none" }}>
          {conversations.map((entry) => {
            const opened = entry.conversation_id === current;
            return (
              <li key={entry.conversation_id}>
                <UnstyledButton
                  w="100%"
                  p="xs"
                  disabled={opened || reading.isPending}
                  aria-current={opened || undefined}
                  onClick={() => reading.mutate(entry.conversation_id)}
                  style={{
                    borderRadius: 8,
                    border: "1px solid var(--mantine-color-default-border)",
                    background: opened ? "var(--mantine-primary-color-light)" : undefined,
                  }}
                >
                  <Text size="sm" lineClamp={2}>
                    {entry.title}
                  </Text>
                  <Group gap={6} mt={4}>
                    <Text size="xs" c="dimmed">
                      {entry.turns} lần soạn, {formatDayTime(Date.parse(entry.last_at))}
                    </Text>
                    {entry.package && (
                      <Badge size="xs" variant="light" ff="monospace" tt="none">
                        {entry.package}
                      </Badge>
                    )}
                    {opened && (
                      <Badge size="xs" variant="outline">
                        Đang mở
                      </Badge>
                    )}
                  </Group>
                </UnstyledButton>
              </li>
            );
          })}
        </Stack>
      )}
      {list.isSuccess && (
        <Group>
          <Button variant="subtle" size="compact-sm" loading={list.isFetching} onClick={() => void list.refetch()}>
            Tải lại
          </Button>
        </Group>
      )}
    </Stack>
  );
}
