// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Lịch sử hội thoại của trợ lý (ADR 0101): nút bắt đầu cuộc hội thoại mới, khung bên phải liệt kê các cuộc đã hỏi của
// chính người dùng (mỗi cuộc mở lại được) và nút xóa lịch sử. Danh sách chỉ tải khi mở, để không tốn lượt gọi trong giới hạn tần
// suất của trợ lý ở cổng. Câu trả lời của cuộc mở lại đọc từ chatStore.ts (bộ nhớ phiên của thẻ này); thẻ không còn
// giữ thì màn hình nói rõ và kể lại các câu đã hỏi. Xóa ở đây chỉ xóa trí nhớ hội thoại và câu trả lời đã giữ; nhật ký
// câu hỏi của trợ lý vẫn giữ câu hỏi, và màn hình nói rõ điều đó.

import { Badge, Button, Group, List, Stack, Text } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { IconHistory, IconPlus } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Conversation, forgetConversations, listConversations } from "./assistantMemory";
import { formatDayTime } from "./format";
import { ErrorNotice } from "./States";
import { useSession } from "./session";

/** Phần của useSavedThread mà lịch sử cần: cuộc đang mở và ba cách đổi cuộc. */
type Chat = {
  conversation: string;
  thread: { turns: unknown[] };
  restart: () => void;
  resume: (id: string) => void;
  forget: () => void;
  saved: () => { id: string; at: number; turns: { question: string }[] }[];
};

/** Một cuộc trên danh sách: câu đã hỏi theo thứ tự và giờ của câu cuối. */
export type Entry = { id: string; questions: { question: string; resolved?: string | null }[]; last: number };

/** Số cuộc hiện trên danh sách, mới nhất trước. */
const SHOWN = 10;

/**
 * Gộp cuộc dịch vụ nhớ (chỉ câu hỏi, mọi thẻ) với cuộc thẻ này giữ (có câu trả lời, gồm cả câu mẫu mà dịch vụ không
 * nhớ). Cùng một cuộc thì lấy bên có nhiều câu hơn; thiếu bên thẻ thì cuộc chỉ bấm câu mẫu không có trên lịch sử.
 */
export function entries(
  remembered: Conversation[],
  local: { id: string; at: number; turns: { question: string }[] }[],
): Entry[] {
  const byId = new Map<string, Entry>();
  for (const conversation of remembered) {
    const last = conversation.turns.at(-1);
    if (!last) continue;
    byId.set(conversation.conversation_id, {
      id: conversation.conversation_id,
      questions: conversation.turns,
      last: Date.parse(last.asked_at),
    });
  }
  for (const conversation of local) {
    const known = byId.get(conversation.id);
    if (known && known.questions.length >= conversation.turns.length) continue;
    byId.set(conversation.id, {
      id: conversation.id,
      questions: conversation.turns.map((turn) => ({ question: turn.question })),
      last: Math.max(known?.last ?? 0, conversation.at),
    });
  }
  return [...byId.values()].sort((a, b) => b.last - a.last).slice(0, SHOWN);
}

// `kind`: loại hội thoại của màn hình; màn hình hỏi chung (ADR 0099) nhớ ở loại `data` của gói.
type Props = { app: string; chat: Chat; kind?: Conversation["kind"] };

/**
 * Trạng thái lịch sử của một màn hình trợ lý và các phần ChatLayout.tsx đặt vào: nút trên thanh trên (cuộc mới, mở
 * lịch sử), lời báo trong cột khi cuộc mở lại không còn câu trả lời trên thẻ này, và nội dung khung lịch sử bên phải.
 * Khung đóng sẵn và danh sách chỉ tải khi mở.
 */
export function useAssistantHistory({ app, chat, kind = "documents" }: Props) {
  const { getToken } = useSession();
  const [open, setOpen] = useState(false);
  // Cuộc vừa mở lại từ danh sách, để nói rõ khi thẻ này không còn câu trả lời của nó.
  const [resumed, setResumed] = useState<Entry>();
  const history = useQuery({
    queryKey: ["assistant-conversations"],
    queryFn: () => listConversations(getToken()),
    enabled: open,
  });
  const forgetting = useMutation({
    mutationFn: () => forgetConversations(getToken()),
    onSuccess: () => {
      chat.forget();
      setResumed(undefined);
      void history.refetch();
    },
  });
  // Chỉ cuộc hội thoại cùng loại ở gói này: mục khác có lịch sử riêng.
  const conversations = entries(
    (history.data ?? []).filter((conversation) => conversation.kind === kind && conversation.app === app),
    open ? chat.saved() : [],
  );
  // Màn hẹp: lịch sử là ngăn kéo che cột hội thoại, mở lại một cuộc thì đóng ngăn kéo để thấy cuộc đó.
  const narrow = useMediaQuery("(max-width: 62em)");
  const resume = (entry: Entry) => {
    chat.resume(entry.id);
    setResumed(entry);
    if (narrow) setOpen(false);
  };
  const lost = resumed && resumed.id === chat.conversation && chat.thread.turns.length === 0 ? resumed : undefined;
  const actions = (
    <Group gap="xs">
      <Button
        variant="default"
        size="compact-sm"
        leftSection={<IconPlus size={14} aria-hidden />}
        onClick={() => {
          chat.restart();
          setResumed(undefined);
        }}
      >
        Cuộc hội thoại mới
      </Button>
      <Button
        variant={open ? "light" : "default"}
        size="compact-sm"
        leftSection={<IconHistory size={14} aria-hidden />}
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        {open ? "Ẩn lịch sử" : "Xem lịch sử"}
      </Button>
    </Group>
  );
  const panel = (
    <Stack gap="sm">
      <Text size="xs" c="dimmed">
        Trợ lý nhớ câu hỏi của bạn trong một thời gian ngắn để hiểu câu hỏi tiếp. Câu trả lời chỉ giữ trên thẻ trình
        duyệt này tới khi đóng thẻ hay đăng xuất. Xóa lịch sử không xóa nhật ký câu hỏi mà trợ lý giữ theo quy định của
        đơn vị.
      </Text>
      {history.isError && <ErrorNotice title="Chưa tải được lịch sử" error={history.error} />}
      {!history.isPending && conversations.length === 0 && <Text size="sm">Chưa có câu hỏi nào trong lịch sử.</Text>}
      {conversations.length > 0 && (
        <List size="sm" aria-label="Lịch sử hội thoại" listStyleType="none" spacing="xs">
          {conversations.map((entry) => (
            <ConversationItem
              key={entry.id}
              entry={entry}
              current={entry.id === chat.conversation}
              onResume={() => resume(entry)}
            />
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
  );
  return {
    actions,
    notice: lost && <LostNotice entry={lost} />,
    panel: { label: "Lịch sử hội thoại", open, onClose: () => setOpen(false), content: panel },
  };
}

/** Cuộc mở lại mà thẻ này không còn câu trả lời: nói rõ và kể lại các câu đã hỏi. */
function LostNotice({ entry }: { entry: Entry }) {
  return (
    <Stack gap={4}>
      <Text size="sm">
        Đã mở lại cuộc hội thoại cũ. Câu trả lời của nó không còn trên thẻ trình duyệt này; câu hỏi tiếp vẫn được hiểu
        theo các câu đã hỏi:
      </Text>
      <List size="sm">
        {entry.questions.map((turn, index) => (
          // Câu có thể lặp lại trong một cuộc, nên khóa kèm vị trí.
          // biome-ignore lint/suspicious/noArrayIndexKey: danh sách chỉ đọc, không đổi thứ tự
          <List.Item key={index}>{turn.question}</List.Item>
        ))}
      </List>
    </Stack>
  );
}

/** Một cuộc: các câu đã hỏi theo thứ tự, giờ hỏi câu cuối, và nút mở lại (cuộc đang mở thì chỉ có nhãn). */
function ConversationItem({ entry, current, onResume }: { entry: Entry; current: boolean; onResume: () => void }) {
  return (
    <List.Item
      p="xs"
      style={{ border: "1px solid var(--mantine-color-default-border)", borderRadius: 8 }}
      styles={{ itemWrapper: { width: "100%" }, itemLabel: { width: "100%" } }}
    >
      <Group justify="space-between" wrap="nowrap" align="flex-start">
        <Stack gap={2} style={{ minWidth: 0 }}>
          {entry.questions.map((turn, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: câu có thể lặp lại; danh sách chỉ đọc, không đổi thứ tự
            <Text key={index} size="sm">
              {turn.question}
              {turn.resolved && ` (hiểu là: ${turn.resolved})`}
            </Text>
          ))}
          <Text size="xs" c="dimmed">
            {entry.questions.length} câu, câu cuối lúc {formatDayTime(entry.last)}
          </Text>
        </Stack>
        {current ? (
          <Badge variant="light">Đang mở</Badge>
        ) : (
          <Button variant="light" size="compact-sm" onClick={onResume}>
            Mở lại
          </Button>
        )}
      </Group>
    </List.Item>
  );
}
