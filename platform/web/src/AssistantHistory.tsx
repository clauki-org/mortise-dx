// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Lịch sử hội thoại của trợ lý (ADR 0101): nút mở danh sách câu đã hỏi của chính người dùng, nút bắt đầu cuộc hội thoại
// mới và nút xóa lịch sử. Danh sách chỉ tải khi mở, để không tốn lượt gọi trong giới hạn tần suất của trợ lý ở cổng.
// Xóa ở đây chỉ xóa trí nhớ hội thoại; nhật ký câu hỏi của trợ lý vẫn giữ câu hỏi, và màn hình nói rõ điều đó.

import { Button, Group, List, Stack, Text } from "@mantine/core";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Conversation, forgetConversations, listConversations } from "./assistantMemory";
import { ErrorNotice } from "./States";
import { useSession } from "./session";

// `kind`: loại hội thoại của màn hình; màn hình hỏi chung (ADR 0099) nhớ ở loại `data` của gói.
type Props = { app: string; onNewConversation: () => void; kind?: Conversation["kind"] };

export function AssistantHistory({ app, onNewConversation, kind = "documents" }: Props) {
  const { getToken } = useSession();
  const [open, setOpen] = useState(false);
  const history = useQuery({
    queryKey: ["assistant-conversations"],
    queryFn: () => listConversations(getToken()),
    enabled: open,
  });
  const forgetting = useMutation({
    mutationFn: () => forgetConversations(getToken()),
    onSuccess: () => {
      onNewConversation();
      void history.refetch();
    },
  });
  // Chỉ cuộc hội thoại cùng loại ở gói này: mục khác có lịch sử riêng.
  const turns = (history.data ?? [])
    .filter((conversation) => conversation.kind === kind && conversation.app === app)
    .flatMap((conversation) => conversation.turns);
  return (
    <Stack gap="xs">
      <Group>
        <Button variant="default" size="compact-sm" onClick={onNewConversation}>
          Cuộc hội thoại mới
        </Button>
        <Button variant="default" size="compact-sm" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
          {open ? "Ẩn lịch sử" : "Xem lịch sử"}
        </Button>
      </Group>
      {open && (
        <Stack gap="xs">
          <Text size="sm" c="dimmed">
            Trợ lý nhớ câu hỏi của bạn trong một thời gian ngắn để hiểu câu hỏi tiếp; không nhớ câu trả lời. Xóa lịch sử
            không xóa nhật ký câu hỏi mà trợ lý giữ theo quy định của đơn vị.
          </Text>
          {history.isError && <ErrorNotice title="Chưa tải được lịch sử" error={history.error} />}
          {history.isSuccess && turns.length === 0 && <Text size="sm">Chưa có câu hỏi nào trong lịch sử.</Text>}
          {turns.length > 0 && (
            <List size="sm" aria-label="Lịch sử hội thoại">
              {turns.map((turn) => (
                <List.Item key={`${turn.asked_at}/${turn.question}`}>
                  {turn.question}
                  {turn.resolved && ` (hiểu là: ${turn.resolved})`}
                </List.Item>
              ))}
            </List>
          )}
          <Group>
            <Button
              color="red"
              variant="light"
              size="compact-sm"
              loading={forgetting.isPending}
              onClick={() => forgetting.mutate()}
            >
              Xóa lịch sử
            </Button>
          </Group>
          {forgetting.isError && <ErrorNotice title="Chưa xóa được lịch sử" error={forgetting.error} />}
        </Stack>
      )}
    </Stack>
  );
}
