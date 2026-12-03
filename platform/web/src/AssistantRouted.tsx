// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình hỏi chung của thành phần trợ lý (ADR 0099): một ô hỏi cho cả văn bản và dữ liệu ở mục menu khai cả
// `documents` lẫn `data`. Câu gõ đi qua /v1/assistant/routed-questions, dịch vụ chọn đường và đọc văn bản, bảng được
// phép từ mục menu; câu mẫu văn bản hỏi thẳng đường văn bản, câu mẫu dữ liệu chạy câu truy vấn viết sẵn qua
// /v1/assistant/data-queries như màn hình hỏi dữ liệu, không cần mô hình. Mọi kết quả hiện qua RoutedResult
// (AssistantRoutedParts.tsx). Thành phần chỉ biết cấu hình của nó, gói và mục menu (ADR 0013).

import { Alert, Button, Group, Loader, Stack, Text, Textarea } from "@mantine/core";
import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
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
import { PageHeader } from "./PageHeader";
import { ErrorNotice } from "./States";
import { useSession } from "./session";

type Props = { config: RoutedConfig; app: string; item: string };
type Asked = RoutedAsk | { question: string; example: DataExample };

const OFFERED: Route[] = ["documents", "data", "both"];

export function AssistantRouted({ config, app, item }: Props) {
  const { getToken } = useSession();
  const [question, setQuestion] = useState("");
  // Câu hỏi tiếp được hiểu theo các câu trước trong cùng cuộc hội thoại (ADR 0101); mở lại trang là cuộc mới.
  const [conversation, setConversation] = useState(conversationId);
  const asking = useMutation({
    mutationFn: async (asked: Asked): Promise<RoutedAnswer> => {
      if (!("example" in asked)) return askRouted(getToken(), app, item, asked, conversation);
      // Câu mẫu dữ liệu là câu truy vấn viết sẵn: không qua bước chọn đường, hiện như một câu trả lời của đường dữ
      // liệu.
      const data = await runDataQuery(getToken(), app, item, asked.example);
      return { route: "data", routed_by: "user", documents: null, data, understood_as: null };
    },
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
  const send = (asked: Asked) => {
    if (asked.question.trim() && !asking.isPending) asking.mutate({ ...asked, question: asked.question.trim() });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    send({ question });
  };
  return (
    <Stack>
      <PageHeader
        title="Trợ lý"
        description={`${config.intro} Số liệu chỉ gồm dữ liệu mà tài khoản đang hỏi được quyền xem.`}
      />
      <form onSubmit={submit}>
        <Stack gap="xs">
          <Textarea
            label="Câu hỏi"
            value={question}
            onChange={(event) => setQuestion(event.currentTarget.value)}
            autosize
            minRows={2}
          />
          <Group>
            <Button type="submit" disabled={!question.trim() || asking.isPending}>
              Hỏi
            </Button>
            {config.examples?.map((example) => (
              <Button
                key={example}
                variant="default"
                size="compact-sm"
                disabled={asking.isPending}
                onClick={() => {
                  setQuestion(example);
                  send({ question: example, route: "documents" });
                }}
              >
                {example}
              </Button>
            ))}
            {config.data.examples.map((example) => (
              <Button
                key={example.id}
                variant="default"
                size="compact-sm"
                disabled={asking.isPending}
                onClick={() => {
                  setQuestion(example.question);
                  send({ question: example.question, example });
                }}
              >
                {example.question}
              </Button>
            ))}
          </Group>
        </Stack>
      </form>
      {asking.isPending && (
        // Chọn đường theo ý định và trả lời văn bản đều có thể gọi mô hình; nói rõ để người hỏi không bấm lại.
        <Group gap="xs">
          <Loader size="sm" aria-hidden />
          <Text>Đang chọn đường và trả lời; có thể mất một lúc.</Text>
        </Group>
      )}
      {asking.isError && <ErrorNotice title="Chưa hỏi được" error={asking.error} />}
      {asking.data && asking.variables && (
        <RoutedResult
          answer={asking.data}
          question={asking.variables.question}
          offered={OFFERED}
          onAsk={send}
          busy={asking.isPending}
        />
      )}
      <AssistantHistory app={app} kind="data" onNewConversation={() => setConversation(conversationId())} />
    </Stack>
  );
}
