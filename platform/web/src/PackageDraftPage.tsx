// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình "Tạo ứng dụng bằng trợ lý" của quản trị đơn vị (ADR 0071), dạng khung chat: gõ nhu cầu, gửi tới
// /v1/assistant/package-drafts, đọc câu trả lời là bản nháp và tải từng tệp về. Màn hình không cài gì: quản trị viên tự
// đặt tệp vào apps/<gói>/ và tự cài. Không phải mục menu của gói nào, nên nằm ở nhóm "Chung" như trang "Ứng dụng";
// Shell.tsx chỉ hiện mục cho người có tenant_admin (isTenantAdmin), mở thẳng đường dẫn thì màn hình tự báo.

import { Stack, Text, VisuallyHidden } from "@mantine/core";
import { useMutation } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { isTenantAdmin } from "./menu";
import classes from "./PackageDraft.module.css";
import { Composer, type Turn, TurnView } from "./PackageDraftChat";
import { FileViewer } from "./PackageDraftViewer";
import { Welcome } from "./PackageDraftWelcome";
import { PageHeader } from "./PageHeader";
import { type DraftFile, draftPackage } from "./packageDraft";
import { useSession } from "./session";

const TITLE = "Tạo ứng dụng bằng trợ lý";

export function PackageDraftPage() {
  const { getToken } = useSession();
  const [message, setMessage] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const inputId = useId();
  const end = useRef<HTMLDivElement>(null);
  const controller = useRef<AbortController | null>(null);
  const drafting = useMutation({
    mutationFn: ({ need, earlier }: { need: string; earlier: string[] }) => {
      controller.current = new AbortController();
      return draftPackage(getToken(), need, earlier, controller.current.signal);
    },
  });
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
      setViewed(file);
      setOpened((count) => count + 1);
    },
  };
  const last = turns.at(-1);
  // Tin mới hay câu trả lời mới thì cuộn tới cuối luồng, như các khung chat.
  useEffect(() => {
    if (last) end.current?.scrollIntoView({ block: "end" });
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
    if (!said || drafting.isPending) return;
    // Dịch vụ chưa nhớ hội thoại (#288): tin sau bổ sung cho tin trước, nên gửi kèm các tin trước làm ngữ cảnh.
    const earlier = turns.map((turn) => turn.text);
    const id = turns.length;
    const settle = (next: Turn) => setTurns((all) => all.map((turn) => (turn.id === id ? next : turn)));
    setTurns((all) => [...all, { id, text: said, state: "pending" }]);
    setMessage("");
    drafting.mutate(
      { need: said, earlier },
      {
        onSuccess: (draft) => settle({ id, text: said, state: "done", draft }),
        // Dừng chỉ bỏ chờ ở trình duyệt; dịch vụ vẫn có thể soạn xong và ghi nhật ký lượt đó.
        onError: (error) =>
          settle(
            controller.current?.signal.aborted
              ? { id, text: said, state: "stopped" }
              : { id, text: said, state: "failed", error },
          ),
      },
    );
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

  return (
    <div className={classes.viewport}>
      <VisuallyHidden>
        <h1>{TITLE}</h1>
      </VisuallyHidden>
      <div className={classes.chat}>
        <section className={classes.thread} aria-label="Hội thoại">
          <div className={classes.threadInner}>
            {turns.length === 0 ? (
              <Welcome current={message} onPick={pick} />
            ) : (
              turns.map((turn, index) => (
                <TurnView
                  key={turn.id}
                  turn={turn}
                  onPick={index === turns.length - 1 ? pick : undefined}
                  viewing={viewing}
                />
              ))
            )}
            <div ref={end} />
          </div>
        </section>
        <footer className={classes.dock}>
          <div className={classes.dockInner}>
            <Composer
              value={message}
              onChange={setMessage}
              onSubmit={() => send(message)}
              onStop={() => controller.current?.abort()}
              busy={drafting.isPending}
              followUp={turns.length > 0}
              inputId={inputId}
            />
          </div>
        </footer>
      </div>
      {viewed && <FileViewer key={opened} file={viewed} onClose={closeViewer} />}
    </div>
  );
}
