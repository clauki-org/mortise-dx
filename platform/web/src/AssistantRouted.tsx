// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình hỏi chung của thành phần trợ lý (ADR 0099): một ô hỏi cho cả văn bản và dữ liệu ở mục menu khai cả
// `documents` lẫn `data`. Câu gõ đi qua /v1/assistant/routed-questions, dịch vụ chọn đường và đọc văn bản, bảng được
// phép từ mục menu; câu mẫu văn bản hỏi thẳng đường văn bản, câu mẫu dữ liệu chạy câu truy vấn viết sẵn qua
// /v1/assistant/data-queries như màn hình hỏi dữ liệu, không cần mô hình. Mọi kết quả hiện qua RoutedResult
// (AssistantRoutedParts.tsx), mỗi câu một lượt trong khung hội thoại (ChatThread.tsx, #409). Thành phần chỉ biết cấu hình của nó, gói và mục menu (ADR 0013).

import { Alert, Stack } from "@mantine/core";
import { useState } from "react";
import { AssistantHistory } from "./AssistantHistory";
import { RoutedResult } from "./AssistantRoutedParts";
import {
  askRouted,
  configProblems,
  type DataExample,
  type Route,
  type RoutedAnswer,
  type RoutedAsk,
  type RoutedConfig,
  runDataQuery,
} from "./assistant";
import { conversationId } from "./assistantMemory";
import { ChatComposer, ChatThread, ExampleButton } from "./ChatThread";
import { useThread } from "./chatThread";
import { PageHeader } from "./PageHeader";
import { useSession } from "./session";

type Props = { config: RoutedConfig; app: string; item: string };
type Asked = RoutedAsk | { question: string; example: DataExample };

const OFFERED: Route[] = ["documents", "data", "both"];

export function AssistantRouted({ config, app, item }: Props) {
  const { getToken } = useSession();
  // Câu hỏi tiếp được hiểu theo các câu trước trong cùng cuộc hội thoại (ADR 0101); mở lại trang là cuộc mới.
  const [conversation, setConversation] = useState(conversationId);
  const thread = useThread(async (asked: Asked): Promise<RoutedAnswer> => {
    if (!("example" in asked)) return askRouted(getToken(), app, item, asked, conversation);
    // Câu mẫu dữ liệu là câu truy vấn viết sẵn: không qua bước chọn đường, hiện như một câu trả lời của đường dữ
    // liệu.
    const data = await runDataQuery(getToken(), app, item, asked.example);
    return { route: "data", routed_by: "user", documents: null, data, understood_as: null };
  });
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
      <PageHeader
        title="Trợ lý"
        description={`${config.intro} Số liệu chỉ gồm dữ liệu mà tài khoản đang hỏi được quyền xem.`}
      />
      {/* Ô hỏi dính đáy trang là phần cuối; nút lịch sử ở trên để không nằm dưới ô hỏi. */}
      <AssistantHistory app={app} kind="data" onNewConversation={restart} />
      {/* Chọn đường theo ý định và trả lời văn bản đều có thể gọi mô hình. */}
      <ChatThread
        turns={thread.turns}
        pending="Đang chọn đường và trả lời; có thể mất một lúc."
        errorTitle="Chưa hỏi được"
      >
        {(answer, turn) => (
          <RoutedResult
            answer={answer}
            question={turn.question}
            offered={OFFERED}
            onAsk={thread.send}
            busy={thread.busy}
          />
        )}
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
            onAsk={() => thread.send({ question: example, route: "documents" })}
          />
        ))}
        {config.data.examples.map((example) => (
          <ExampleButton
            key={example.id}
            question={example.question}
            disabled={thread.busy}
            onAsk={() => thread.send({ question: example.question, example })}
          />
        ))}
      </ChatComposer>
    </Stack>
  );
}
