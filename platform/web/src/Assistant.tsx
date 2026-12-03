// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thành phần trợ lý hỏi văn bản (ADR 0021): ô hỏi, câu hỏi mẫu, các lượt hỏi, đáp nối tiếp (ChatThread.tsx, #409);
// mỗi câu trả lời kèm câu trích nguyên văn, hay lời từ chối có lý do. Câu trích hiện đúng chữ lưu trong dữ liệu mà
// dịch vụ trả về, không phải chữ của mô hình; mô hình đã trả lời và nơi nó chạy ghi trong mục "Chi tiết" đóng sẵn của
// bong bóng trả lời. Thành phần chỉ biết cấu hình của nó và gói của mục menu (ADR 0013); không có chữ của một lĩnh vực
// nào.

import { Alert, Blockquote, Stack, Text, Title } from "@mantine/core";
import { useState } from "react";
import { AssistantHistory } from "./AssistantHistory";
import { AnswerDetails } from "./AssistantRoutedDetails";
import { type Answer, type AssistantConfig, ask, configProblems, modelLine } from "./assistant";
import { conversationId } from "./assistantMemory";
import { ChatComposer, ChatThread, ExampleButton } from "./ChatThread";
import { useThread } from "./chatThread";
import { PageHeader } from "./PageHeader";
import { useSession } from "./session";

type Props = { config: AssistantConfig; app: string };

export function Assistant({ config, app }: Props) {
  const { getToken } = useSession();
  // Câu hỏi tiếp được hiểu theo các câu trước trong cùng cuộc hội thoại (ADR 0101); mở lại trang là cuộc mới.
  const [conversation, setConversation] = useState(conversationId);
  const thread = useThread(({ question }: { question: string }) =>
    ask(getToken(), app, config, question, conversation),
  );
  const problems = configProblems(config);
  if (problems.length > 0) {
    return (
      <Alert color="red" title="Cấu hình trợ lý sai">
        Màn hình này chưa dùng được vì cấu hình của ứng dụng có lỗi. Báo bộ phận kỹ thuật sửa. Chi tiết:{" "}
        {problems.join("; ")}.
      </Alert>
    );
  }
  const restart = () => {
    setConversation(conversationId());
    thread.reset();
  };
  return (
    <Stack>
      <PageHeader title="Hỏi văn bản" description={config.intro} />
      {/* Ô hỏi dính đáy trang là phần cuối; nút lịch sử ở trên để không nằm dưới ô hỏi. */}
      <AssistantHistory app={app} onNewConversation={restart} />
      {/* Mô hình chạy trên CPU có thể mất hàng chục giây. */}
      <ChatThread
        turns={thread.turns}
        pending="Đang tìm trong văn bản và trả lời; có thể mất một lúc."
        errorTitle="Chưa hỏi được"
      >
        {(answer) => <DocumentsAnswer answer={answer} />}
      </ChatThread>
      <ChatComposer
        busy={thread.busy}
        empty={thread.turns.length === 0}
        onSend={(question) => thread.send({ question })}
      >
        {config.examples?.map((example) => (
          <ExampleButton
            key={example}
            question={example}
            disabled={thread.busy}
            onAsk={() => thread.send({ question: example })}
          />
        ))}
      </ChatComposer>
    </Stack>
  );
}

/** Câu trả lời kèm mục "Chi tiết" đóng sẵn ghi mô hình đã trả lời và nơi nó chạy. */
export function DocumentsAnswer({ answer }: { answer: Answer }) {
  return (
    <Stack gap="sm">
      <Result answer={answer} />
      {answer.model && (
        <AnswerDetails>
          <Text size="sm">{modelLine(answer.model)}</Text>
        </AnswerDetails>
      )}
    </Stack>
  );
}

/**
 * Câu trả lời hay lời từ chối, không có dòng mô hình: màn hình hỏi chung ghi mô hình trong mục "Chi tiết" của nó.
 * Tách ra để Assistant.test.tsx kiểm cách hiện câu trích.
 */
export function Result({ answer }: { answer: Answer }) {
  // Câu hỏi tiếp được hỏi bằng câu đầy đủ; hiện câu đó để người hỏi thấy trợ lý đã hiểu thế nào.
  const understood = answer.understood_as && (
    <Text size="sm" c="dimmed">
      Hiểu là: {answer.understood_as}
    </Text>
  );
  if (answer.outcome === "refused") {
    return (
      <Stack>
        {understood}
        <Alert color="yellow" title="Trợ lý không trả lời">
          {answer.reason}
        </Alert>
      </Stack>
    );
  }
  return (
    <Stack>
      {understood}
      <Text>{answer.answer}</Text>
      <Title order={2} size="h4">
        Căn cứ
      </Title>
      {answer.citations.map((citation, index) => (
        // Hai câu trích có thể trùng mọi trường (một câu được dẫn hai lần), nên thứ tự là một phần của khóa; danh
        // sách hiện một lần cho mỗi câu trả lời, không đổi thứ tự.
        // biome-ignore lint/suspicious/noArrayIndexKey: các trường khác có thể trùng nhau, xem chú thích trên
        <Blockquote key={`${index}/${citation.document_id}/${citation.passage_id}/${citation.sentence}`} p="sm">
          <Text>{citation.sentence}</Text>
          <Text size="sm" c="dimmed" mt="xs">
            {citation.title}, {citation.label}
            {citation.ocr && ", chữ nhận dạng từ ảnh, có thể sai so với bản gốc"}
          </Text>
        </Blockquote>
      ))}
    </Stack>
  );
}
