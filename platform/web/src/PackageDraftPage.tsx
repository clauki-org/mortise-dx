// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình "Tạo ứng dụng bằng trợ lý" của quản trị đơn vị (ADR 0071, ADR 0115), trong khung chat dùng chung
// (ChatLayout.tsx): gõ nhu cầu, gửi tới /v1/assistant/package-drafts, đọc câu trả lời là bản nháp và tải từng tệp về.
// Mỗi cuộc trò chuyện có một mã; dịch vụ giữ các lần soạn theo mã đó để mở lại từ khung lịch sử bên phải
// (PackageDraftHistory.tsx). Màn hình không cài gì: quản trị viên tự đặt tệp vào apps/<gói>/ và tự cài. Không phải mục
// menu của gói nào, nên nằm ở nhóm "Chung" như trang "Ứng dụng"; Shell.tsx chỉ hiện mục cho người có tenant_admin
// (isTenantAdmin), mở thẳng đường dẫn thì màn hình tự báo.

import { Button, Group, Stack, Text } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { IconHistory, IconPlus } from "@tabler/icons-react";
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { conversationId } from "./assistantMemory";
import { ChatLayout } from "./ChatLayout";
import { isTenantAdmin } from "./menu";
import { Composer, type Turn, TurnView } from "./PackageDraftChat";
import { DRAFT_HISTORY_KEY, PackageDraftHistory, restored } from "./PackageDraftHistory";
import { FileViewer } from "./PackageDraftViewer";
import { Welcome } from "./PackageDraftWelcome";
import { PageHeader } from "./PageHeader";
import { type DraftFile, draftPackage } from "./packageDraft";
import { useSession } from "./session";

const TITLE = "Tạo ứng dụng bằng trợ lý";

export function PackageDraftPage() {
  const { getToken } = useSession();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversation, setConversation] = useState(conversationId);
  const [historyOpen, setHistoryOpen] = useState(false);
  const narrow = useMediaQuery("(max-width: 62em)");
  const inputId = useId();
  const controller = useRef<AbortController | null>(null);
  // Đổi cuộc (cuộc mới, mở lại cuộc cũ) thì câu trả lời về muộn của cuộc trước không được chen vào cuộc đang mở.
  const generation = useRef(0);
  const [busy, setBusy] = useState(false);
  // Hai lần Enter sát nhau xảy ra trước khi trang vẽ lại, nên cờ đang gửi giữ ở ref, không đọc từ `busy`.
  const sending = useRef(false);
  const [viewed, setViewed] = useState<DraftFile | null>(null);
  // Mỗi lần mở một khóa mới: tệp của hai lượt cùng đường dẫn model.yaml, khóa theo đường dẫn thì khung đọc không dựng
  // lại và con trỏ không về nút đóng.
  const [opened, setOpened] = useState(0);
  const opener = useRef<HTMLElement | null>(null);
  // Đóng khung đọc thì trả con trỏ về thẻ tệp đã mở nó, để người dùng bàn phím không phải tìm lại từ đầu trang.
  const closeViewer = useCallback(() => {
    setViewed(null);
    requestAnimationFrame(() => opener.current?.focus());
  }, []);
  const viewing = {
    open: viewed,
    onOpen: (file: DraftFile) => {
      opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      // Khung đọc tệp và khung lịch sử cùng ở bên phải; mở tệp thì đóng lịch sử để cột chat còn chỗ.
      setHistoryOpen(false);
      setViewed(file);
      setOpened((count) => count + 1);
    },
  };
  const end = useRef<HTMLDivElement>(null);
  const last = turns.at(-1);
  // Tin mới hay câu trả lời mới thì cuộn tới cuối luồng, như các khung chat.
  useEffect(() => {
    if (last) end.current?.scrollIntoView?.({ block: "end" });
  }, [last]);

  if (!isTenantAdmin(getToken())) {
    return (
      <Stack>
        <PageHeader title={TITLE} />
        <Text>Chỉ quản trị đơn vị dùng được trợ lý này, vì cấu hình ứng dụng cần quản trị đơn vị chấp nhận.</Text>
      </Stack>
    );
  }

  const send = (text: string) => {
    const said = text.trim();
    // Mỗi lần gửi tốn một lượt của mô hình và một dòng nhật ký: không gửi lại khi lượt trước chưa xong.
    if (!said || sending.current) return;
    // Dịch vụ không dùng lịch sử làm ngữ cảnh: tin sau bổ sung cho tin trước, nên gửi kèm các tin trước, kể cả của
    // cuộc vừa mở lại.
    const earlier = turns.map((turn) => turn.text);
    const id = (last?.id ?? -1) + 1;
    const current = generation.current;
    const settle = (next: Turn) => {
      if (current !== generation.current) return;
      sending.current = false;
      setBusy(false);
      setTurns((all) => all.map((turn) => (turn.id === id ? next : turn)));
    };
    controller.current = new AbortController();
    const signal = controller.current.signal;
    setTurns((all) => [...all, { id, text: said, state: "pending" }]);
    setMessage("");
    sending.current = true;
    setBusy(true);
    draftPackage(getToken(), said, earlier, conversation, signal).then(
      (draft) => {
        settle({ id, text: said, state: "done", draft });
        void queryClient.invalidateQueries({ queryKey: DRAFT_HISTORY_KEY });
      },
      // Dừng chỉ bỏ chờ ở trình duyệt; dịch vụ vẫn có thể soạn xong, ghi nhật ký và giữ lượt đó trong lịch sử.
      (error: unknown) =>
        settle(signal.aborted ? { id, text: said, state: "stopped" } : { id, text: said, state: "failed", error }),
    );
  };

  /** Bỏ lượt đang chờ và đổi sang cuộc khác: cuộc mới (không có lượt) hay cuộc mở lại từ lịch sử. */
  const switchTo = (id: string, next: Turn[]) => {
    generation.current++;
    controller.current?.abort();
    sending.current = false;
    setBusy(false);
    setConversation(id);
    setTurns(next);
    setMessage("");
    setViewed(null);
  };

  // Bấm gợi ý thì điền câu vào ô và đưa con trỏ về ô, để người dùng sửa rồi gửi ngay.
  const pick = (text: string) => {
    setMessage(text);
    // Chờ ô nhận câu mới rồi mới đặt con trỏ: bôi đen chỗ "..." đầu tiên để gõ là thay luôn, không có thì về cuối câu.
    requestAnimationFrame(() => {
      const input = document.getElementById(inputId);
      if (!(input instanceof HTMLTextAreaElement)) return;
      input.focus();
      const blank = text.indexOf("...");
      if (blank >= 0) input.setSelectionRange(blank, blank + 3);
      else input.setSelectionRange(text.length, text.length);
    });
  };

  const actions = (
    <Group gap="xs">
      <Button
        variant="default"
        size="compact-sm"
        leftSection={<IconPlus size={14} aria-hidden />}
        onClick={() => switchTo(conversationId(), [])}
      >
        Cuộc trò chuyện mới
      </Button>
      <Button
        variant={historyOpen ? "light" : "default"}
        size="compact-sm"
        leftSection={<IconHistory size={14} aria-hidden />}
        aria-expanded={historyOpen}
        onClick={() => {
          if (!historyOpen) setViewed(null);
          setHistoryOpen((value) => !value);
        }}
      >
        {historyOpen ? "Ẩn lịch sử" : "Xem lịch sử"}
      </Button>
    </Group>
  );

  return (
    <ChatLayout
      title={TITLE}
      actions={actions}
      label="Hội thoại"
      history={{
        label: "Lịch sử trò chuyện",
        open: historyOpen,
        onClose: () => setHistoryOpen(false),
        content: (
          <PackageDraftHistory
            open={historyOpen}
            current={conversation}
            onOpen={(found) => {
              switchTo(found.conversation_id, restored(found));
              // Màn hẹp: lịch sử là ngăn kéo che cột chat; đóng để thấy cuộc vừa mở.
              if (narrow) setHistoryOpen(false);
            }}
          />
        ),
      }}
      composer={
        <Composer
          value={message}
          onChange={setMessage}
          onSubmit={() => send(message)}
          onStop={() => controller.current?.abort()}
          busy={busy}
          followUp={turns.length > 0}
          inputId={inputId}
        />
      }
      aside={viewed && <FileViewer key={opened} file={viewed} onClose={closeViewer} />}
    >
      {turns.length === 0 ? (
        <Welcome current={message} onPick={pick} />
      ) : (
        <Stack gap={28}>
          {turns.map((turn, index) => (
            <TurnView
              key={turn.id}
              turn={turn}
              onPick={index === turns.length - 1 ? pick : undefined}
              viewing={viewing}
            />
          ))}
        </Stack>
      )}
      <div ref={end} />
    </ChatLayout>
  );
}
