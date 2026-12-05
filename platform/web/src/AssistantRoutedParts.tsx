// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nội dung bong bóng trả lời của màn hình hỏi chung (ADR 0099): phần dữ liệu (AssistantIntent.tsx) và phần văn bản
// (Result của Assistant.tsx, có câu trích và ghi chú chữ nhận dạng), nút đổi đường, rồi mục "Chi tiết" đóng sẵn
// (AssistantRoutedDetails.tsx). `arrange` quyết phần nào hiện: phần đã trả lời đứng trong bong bóng, phần bị từ chối
// chỉ ghi lý do trong "Chi tiết"; mọi phần đều bị từ chối vì không có căn cứ thì thay bằng một câu.
// Phần văn bản đứng cạnh số liệu thì ghi rõ đó là quy định chung, không phải số liệu của đơn vị người hỏi.

import { Button, Group, Stack, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { Result } from "./Assistant";
import { DataPart } from "./AssistantIntent";
import { type Part, RoutedDetails } from "./AssistantRoutedDetails";
import type { IntentPin, Route, RoutedAnswer, RoutedAsk } from "./assistant";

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

export const NO_BASIS = "Trợ lý không tìm thấy căn cứ để trả lời câu này.";

/**
 * Dòng nói đường nào đã trả lời khi dịch vụ hỏi thêm đường kia vì đường mô hình chọn không có căn cứ (ADR 0099, bổ sung
 * 2026-12-05). Phần hỏi thêm có thể là lời hỏi lại hay lời từ chối theo quyền, không phải câu trả lời.
 */
export function fallbackLine(answer: RoutedAnswer): string | null {
  const from = answer.fallback_from;
  if (!from || answer.route === from) return null;
  const [missing, asked] = from === "documents" ? ["văn bản", "số liệu"] : ["số liệu", "văn bản"];
  const part = from === "documents" ? answer.data : answer.documents;
  const answered = part !== null && part.outcome !== "refused";
  return answered
    ? `Không có trong ${missing}; trả lời từ ${asked}.`
    : `Không có trong ${missing}; đã hỏi trong ${asked}.`;
}

export type Arrangement = {
  /** Phần hiện trong bong bóng, theo thứ tự dữ liệu rồi văn bản. */
  shown: Part[];
  /** Phần bị từ chối, chỉ ghi lý do trong "Chi tiết". */
  folded: Part[];
  /** Không phần nào hiện: bong bóng nói một câu NO_BASIS thay cho từng hộp từ chối. */
  noBasis: boolean;
};

export function arrange(answer: RoutedAnswer): Arrangement {
  const parts = (["data", "documents"] as const).filter((part) => answer[part] !== null);
  const refused = (part: Part) => answer[part]?.outcome === "refused";
  const answered = parts.filter((part) => !refused(part));
  if (answered.length > 0) return { shown: answered, folded: parts.filter(refused), noBasis: false };
  // Chỉ lời từ chối "mô hình không viết câu" mới là thiếu căn cứ. Từ chối theo bộ luật (K1, K2, K3) mang nút lựa
  // chọn, điều hỏi được hay lý do về quyền xem; guard, Hasura hay câu mẫu bị từ chối nói về một câu đã viết. Gộp
  // chúng thành "không tìm thấy căn cứ" là nói sai và mất nút, nên phần dữ liệu đó vẫn hiện.
  const data = answer.data;
  const ruled: Part[] = data && (data.decision || data.refused_by !== "model") ? ["data"] : [];
  return { shown: ruled, folded: parts.filter((part) => !ruled.includes(part)), noBasis: ruled.length === 0 };
}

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
  const { shown, folded, noBasis } = arrange(answer);
  const switches = offered.filter((route) => route !== answer.route);
  const fellBack = fallbackLine(answer);
  return (
    <Stack gap="sm">
      {answer.understood_as && (
        <Text size="sm" c="dimmed">
          Hiểu là: {answer.understood_as}
        </Text>
      )}
      {fellBack && (
        <Text size="sm" c="dimmed">
          {fellBack}
        </Text>
      )}
      {noBasis && <Text>{NO_BASIS}</Text>}
      {answer.data && shown.includes("data") && (
        <Section title="Số liệu">
          <DataPart answer={answer.data} onPin={pin} busy={busy} />
        </Section>
      )}
      {answer.documents && shown.includes("documents") && (
        <Section title="Văn bản">
          {shown.includes("data") && (
            <Text size="sm" fw={600}>
              {GENERAL_RULE}
            </Text>
          )}
          <Result answer={answer.documents} />
        </Section>
      )}
      {switches.length > 0 && (
        <Group gap="xs">
          {switches.map((route) => (
            <Button key={route} variant="light" size="compact-sm" disabled={busy} onClick={() => resend(route)}>
              {SWITCH[route]}
            </Button>
          ))}
        </Group>
      )}
      <RoutedDetails answer={answer} folded={folded} />
    </Stack>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Stack gap="xs">
      <Title order={2} size="h5">
        {title}
      </Title>
      {children}
    </Stack>
  );
}
