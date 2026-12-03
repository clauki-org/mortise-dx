// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung hội thoại của màn hình trợ lý (#409): các lượt hỏi, đáp nối tiếp (chatThread.ts), rồi ô hỏi ở dưới cùng.
// Câu hỏi nằm bên phải trong một ô màu nhạt, câu trả lời bên dưới giữ nguyên khối của từng màn hình (căn cứ, số liệu,
// câu truy vấn, lời từ chối). Danh sách là `role="log"`: trình đọc màn hình đọc lượt mới mà không đọc lại cả cuộc.

import { Button, Group, Loader, Paper, Stack, Text, Textarea } from "@mantine/core";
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
        <article key={turn.id} aria-label={`Lượt hỏi ${index + 1}`} ref={index === turns.length - 1 ? last : undefined}>
          <Stack gap="sm">
            <Group justify="flex-end">
              <Paper p="sm" radius="md" maw="80%" bg="var(--mantine-primary-color-light)">
                <Text style={{ whiteSpace: "pre-wrap" }}>{turn.question}</Text>
              </Paper>
            </Group>
            {waiting(turn) ? (
              <Group gap="xs">
                <Loader size="sm" aria-hidden />
                <Text>{pending}</Text>
              </Group>
            ) : "error" in turn ? (
              <ErrorNotice title={errorTitle} error={turn.error} />
            ) : (
              children(turn.answer as Answer, turn)
            )}
          </Stack>
        </article>
      ))}
    </Stack>
  );
}

type ComposerProps = {
  busy: boolean;
  onSend: (question: string) => void;
  /** Nút câu mẫu, đứng cạnh nút "Hỏi". */
  children?: ReactNode;
};

/** Ô hỏi dưới cùng: Enter gửi, Shift+Enter xuống dòng; gửi xong ô trống để gõ câu tiếp. */
export function ChatComposer({ busy, onSend, children }: ComposerProps) {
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
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        submit();
      }}
    >
      <Stack gap="xs">
        <Textarea
          label="Câu hỏi"
          description="Enter để gửi, Shift+Enter để xuống dòng."
          value={question}
          onChange={(event) => setQuestion(event.currentTarget.value)}
          onKeyDown={onKeyDown}
          autosize
          minRows={2}
        />
        <Group>
          <Button type="submit" disabled={!question.trim() || busy}>
            Hỏi
          </Button>
          {children}
        </Group>
      </Stack>
    </form>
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

/** Nút câu hỏi mẫu cạnh ô hỏi; bấm là hỏi ngay câu đó. */
export function ExampleButton({ question, disabled, onAsk }: ExampleProps) {
  return (
    <Button variant="default" size="compact-sm" disabled={disabled} onClick={onAsk} styles={EXAMPLE_STYLES}>
      {question}
    </Button>
  );
}
