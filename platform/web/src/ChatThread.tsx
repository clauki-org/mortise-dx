// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung hội thoại của màn hình trợ lý (#409): các lượt hỏi, đáp nối tiếp (chatThread.ts), rồi ô hỏi dính đáy vùng nội
// dung. Câu hỏi là bong bóng màu nhạt bên phải, câu trả lời là bong bóng trắng bên trái có nhãn "Trợ lý"; bảng số
// liệu, câu trích và mục "Chi tiết" của từng màn hình nằm trong bong bóng. Danh sách là `role="log"`: trình đọc màn
// hình đọc lượt mới mà không đọc lại cả cuộc.

import { Box, Button, Group, Loader, Paper, Stack, Text, Textarea } from "@mantine/core";
import { type FormEvent, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { type Turn, waiting } from "./chatThread";
import { ErrorNotice } from "./States";

type ThreadProps<Asked, Answer> = {
  turns: Turn<Asked, Answer>[];
  /** Câu hiện trong lúc chờ: mô hình có thể mất hàng chục giây, nói rõ để người hỏi không bấm lại. */
  pending: string;
  errorTitle: string;
  children: (answer: Answer, turn: Turn<Asked, Answer>) => ReactNode;
};

// Ô hỏi dính đáy che phần dưới của trang; lượt mới cuộn tới mà chừa khoảng này thì câu vừa hỏi không nằm dưới ô hỏi.
const COMPOSER_CLEARANCE = "9rem";

export function ChatThread<Asked, Answer>({ turns, pending, errorTitle, children }: ThreadProps<Asked, Answer>) {
  const last = useRef<HTMLElement>(null);
  // Lượt mới hiện ở cuối trang, có khi dưới mép màn hình; cuộn tới câu vừa hỏi, không cuộn theo câu trả lời dài.
  useEffect(() => {
    if (turns.length > 0) last.current?.scrollIntoView?.({ block: "nearest" });
  }, [turns.length]);
  if (turns.length === 0) return null;
  return (
    <Stack gap="xl" role="log" aria-label="Cuộc hội thoại">
      {turns.map((turn, index) => (
        <article
          key={turn.id}
          aria-label={`Lượt hỏi ${index + 1}`}
          ref={index === turns.length - 1 ? last : undefined}
          style={{ scrollMarginBottom: COMPOSER_CLEARANCE }}
        >
          <Stack gap="sm">
            <Group justify="flex-end">
              <Paper p="sm" radius="md" maw="80%" bg="var(--mantine-primary-color-light)">
                <Text style={{ whiteSpace: "pre-wrap" }}>{turn.question}</Text>
              </Paper>
            </Group>
            <ReplyBubble>
              {waiting(turn) ? (
                <Group gap="xs" wrap="nowrap">
                  <Loader size="sm" aria-hidden />
                  <Text>{pending}</Text>
                </Group>
              ) : "error" in turn ? (
                <ErrorNotice title={errorTitle} error={turn.error} />
              ) : (
                children(turn.answer as Answer, turn)
              )}
            </ReplyBubble>
          </Stack>
        </article>
      ))}
    </Stack>
  );
}

/**
 * Bong bóng trả lời bên trái, rộng theo nội dung tới khoảng 80% khung (gần hết bề ngang trên điện thoại, để bảng còn
 * chỗ). `minWidth: 0` để bảng rộng cuộn trong bong bóng thay vì đẩy bong bóng tràn ra ngoài.
 */
function ReplyBubble({ children }: { children: ReactNode }) {
  return (
    <Paper
      withBorder
      radius="md"
      p="sm"
      w="fit-content"
      maw={{ base: "94%", sm: "80%" }}
      miw={0}
      style={{ overflowWrap: "anywhere" }}
    >
      <Text size="xs" fw={700} c="dimmed" mb={6}>
        Trợ lý
      </Text>
      {children}
    </Paper>
  );
}

type ComposerProps = {
  busy: boolean;
  onSend: (question: string) => void;
  /** Hội thoại còn trống: chỉ lúc đó mới hiện câu mẫu, để câu mẫu không chiếm chỗ khi đang trò chuyện. */
  empty: boolean;
  /** Nút câu mẫu. */
  children?: ReactNode;
};

/**
 * Câu mẫu (khi hội thoại trống) rồi ô hỏi dính đáy: Enter gửi, Shift+Enter xuống dòng; gửi xong ô trống để gõ câu
 * tiếp. Câu mẫu nằm ngoài phần dính đáy: dính cả câu mẫu thì trên điện thoại khối dính cao gần nửa màn hình và che lời
 * giới thiệu khi trang còn ở đầu.
 */
export function ChatComposer({ busy, onSend, empty, children }: ComposerProps) {
  const [question, setQuestion] = useState("");
  const submit = () => {
    if (!question.trim() || busy) return;
    onSend(question);
    setQuestion("");
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Bộ gõ tiếng Việt (Telex, VNI) dùng Enter để chốt chữ đang gõ; lúc đó không gửi.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    submit();
  };
  return (
    <>
      {empty && children && (
        <Stack gap={6}>
          <Text size="sm" c="dimmed">
            Câu hỏi mẫu
          </Text>
          <Group gap="xs">{children}</Group>
        </Stack>
      )}
      <Box
        component="form"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          submit();
        }}
        pos="sticky"
        bottom={0}
        py="sm"
        bg="var(--mortise-page-background)"
        style={{ zIndex: 2, borderTop: "1px solid var(--mantine-color-default-border)" }}
      >
        {/* Lời gợi ý là description của ô (Mantine nối aria-describedby), đặt dưới ô; nút canh theo đầu ô. */}
        <Group gap="xs" align="flex-start" wrap="nowrap">
          <Textarea
            aria-label="Câu hỏi"
            description="Enter để gửi, Shift+Enter để xuống dòng."
            inputWrapperOrder={["label", "input", "description", "error"]}
            placeholder="Nhập câu hỏi"
            value={question}
            onChange={(event) => setQuestion(event.currentTarget.value)}
            onKeyDown={onKeyDown}
            autosize
            minRows={1}
            maxRows={6}
            style={{ flex: 1 }}
          />
          {/* Không khóa nút khi ô trống: nút xám trông như hỏng; ô trống thì bấm không gửi gì. */}
          <Button type="submit" disabled={busy}>
            Hỏi
          </Button>
        </Group>
      </Box>
    </>
  );
}

// Câu hỏi mẫu dài hơn bề ngang điện thoại; nút của Mantine giữ một dòng, cao cố định và cắt chữ thừa, nên câu mẫu
// xuống dòng trong nút và nút cao theo chữ.
const EXAMPLE_STYLES = {
  root: { height: "auto", minHeight: "var(--button-height)", maxWidth: "100%", paddingBlock: 4 },
  inner: { height: "auto" },
  label: { height: "auto", whiteSpace: "normal", textAlign: "start", lineHeight: 1.35 },
} as const;

type ExampleProps = { question: string; disabled: boolean; onAsk: () => void };

/** Nút câu hỏi mẫu trên ô hỏi; bấm là hỏi ngay câu đó. */
export function ExampleButton({ question, disabled, onAsk }: ExampleProps) {
  return (
    <Button variant="default" size="compact-sm" disabled={disabled} onClick={onAsk} styles={EXAMPLE_STYLES}>
      {question}
    </Button>
  );
}
