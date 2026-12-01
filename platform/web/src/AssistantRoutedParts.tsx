// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kết quả của màn hình hỏi chung (ADR 0099): dòng "đã hỏi trong đâu, vì sao" kèm nút đổi đường, rồi phần dữ liệu
// (AssistantIntent.tsx) và phần văn bản (Result của Assistant.tsx, có câu trích và ghi chú chữ nhận dạng). Hỏi cả hai
// mà một phần bị từ chối thì phần đó thu thành một dòng có nút hỏi lại riêng đường đó, để phần đã trả lời đứng trước.
// Phần văn bản đứng cạnh số liệu thì ghi rõ đó là quy định chung, không phải số liệu của đơn vị người hỏi.

import { Button, Group, Paper, Stack, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { Result } from "./Assistant";
import { DataPart } from "./AssistantIntent";
import type { IntentPin, Route, RoutedAnswer, RoutedAsk } from "./assistant";

const WHERE: Record<RoutedAnswer["route"], string> = {
  documents: "văn bản",
  data: "dữ liệu",
  both: "văn bản và dữ liệu",
  unclear: "dữ liệu, nhưng chưa rõ bạn hỏi gì",
};

const WHY: Record<RoutedAnswer["routed_by"], string> = {
  intent: "trợ lý chọn theo ý câu hỏi",
  fallback: "trợ lý hỏi văn bản trước; câu hỏi về số liệu thì bấm hỏi trong dữ liệu",
  user: "theo lựa chọn của bạn",
  item: "mục này chỉ hỏi được đường này",
};

const SWITCH: Record<Route, string> = {
  documents: "Hỏi trong văn bản",
  data: "Hỏi trong dữ liệu",
  both: "Hỏi cả hai",
};

/**
 * Lượt hỏi lại của nút đổi đường hay nút K1. Hỏi bằng câu đầy đủ dịch vụ đã hiểu (ADR 0101), không bằng câu hỏi tiếp
 * đã gõ: câu kèm `pin` không được viết lại lần nữa, và đổi đường thì vẫn hỏi đúng câu đã hiểu.
 */
export function reask(answer: RoutedAnswer, question: string, choice: Pick<RoutedAsk, "route" | "pin">): RoutedAsk {
  return { question: answer.understood_as ?? question, ...choice };
}

export const GENERAL_RULE = "Đây là quy định chung, không phải số liệu của đơn vị bạn.";

type Props = {
  answer: RoutedAnswer;
  question: string;
  /** Đường mục menu có; nút đổi đường chỉ hiện đường mục có. */
  offered: Route[];
  onAsk: (asked: RoutedAsk) => void;
  busy: boolean;
};

export function RoutedResult({ answer, question, offered, onAsk, busy }: Props) {
  const resend = (route: Route) => onAsk(reask(answer, question, { route }));
  const pin = (chosen: IntentPin) => onAsk(reask(answer, question, { pin: chosen }));
  const both = answer.documents !== null && answer.data !== null;
  const dataRefused = answer.data?.outcome === "refused";
  const documentsRefused = answer.documents?.outcome === "refused";
  // Thu gọn chỉ khi phần kia có câu trả lời; cả hai cùng bị từ chối thì hiện đủ cả hai lý do.
  const foldData = both && dataRefused && !documentsRefused;
  const foldDocuments = both && documentsRefused && !dataRefused;
  return (
    <Stack>
      {answer.understood_as && (
        <Text size="sm" c="dimmed">
          Hiểu là: {answer.understood_as}
        </Text>
      )}
      <Group gap="xs">
        <Text size="sm" c="dimmed">
          Đã hỏi trong {WHERE[answer.route]}: {WHY[answer.routed_by]}.
        </Text>
        {offered
          .filter((route) => route !== answer.route)
          .map((route) => (
            <Button key={route} variant="subtle" size="compact-sm" disabled={busy} onClick={() => resend(route)}>
              {SWITCH[route]}
            </Button>
          ))}
      </Group>
      {answer.data &&
        (foldData ? (
          <Folded what="dữ liệu" onRetry={() => resend("data")} busy={busy} />
        ) : (
          <Part title="Số liệu">
            <DataPart answer={answer.data} onPin={pin} busy={busy} />
          </Part>
        ))}
      {answer.documents &&
        (foldDocuments ? (
          <Folded what="văn bản" onRetry={() => resend("documents")} busy={busy} />
        ) : (
          <Part title="Văn bản">
            {answer.data && answer.documents.outcome === "answered" && (
              <Text size="sm" fw={600}>
                {GENERAL_RULE}
              </Text>
            )}
            <Result answer={answer.documents} />
          </Part>
        ))}
    </Stack>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Paper withBorder p="md">
      <Stack gap="xs">
        <Title order={2} size="h4">
          {title}
        </Title>
        {children}
      </Stack>
    </Paper>
  );
}

function Folded({ what, onRetry, busy }: { what: string; onRetry: () => void; busy: boolean }) {
  return (
    <Group gap="xs">
      <Text size="sm">Trợ lý không trả lời phần {what} của câu hỏi.</Text>
      <Button variant="default" size="compact-sm" disabled={busy} onClick={onRetry}>
        Hỏi lại riêng trong {what}
      </Button>
    </Group>
  );
}
