// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Mục "Chi tiết" đóng sẵn trong bong bóng trả lời của trợ lý: đã hỏi trong đâu và vì sao, mô hình nào chạy ở đâu, phần
// bị từ chối và lý do, mã luật đã quyết, câu truy vấn đã chạy. Đây là phần minh bạch của trợ lý (ADR 0027, ADR 0034,
// ADR 0099): luôn có, một lần bấm là đọc được, nhưng không chiếm chỗ của câu trả lời. Màn hình hỏi văn bản dùng
// AnswerDetails cho dòng mô hình của nó.

import { Box, Code, Stack, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { refusalText } from "./AssistantData";
import { DecisionFacts } from "./AssistantIntent";
import { type DataAnswer, modelLine, queryModelLine, type RoutedAnswer } from "./assistant";

/** details của trình duyệt như "Chi tiết kỹ thuật" của States.tsx: mở bằng bàn phím, không cần trạng thái riêng. */
export function AnswerDetails({ children, open = false }: { children: ReactNode; open?: boolean }) {
  return (
    <Box component="details" open={open}>
      <Text component="summary" size="sm" c="blue" style={{ cursor: "pointer" }}>
        Chi tiết
      </Text>
      <Stack gap="xs" mt="xs">
        {children}
      </Stack>
    </Box>
  );
}

export type Part = "data" | "documents";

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

const PART_NAME: Record<Part, string> = { data: "dữ liệu", documents: "văn bản" };

type Props = {
  answer: RoutedAnswer;
  /**
   * Phần bị từ chối không hiện trong bong bóng; lý do ghi ở đây. Không có nút hỏi lại riêng phần đó: nút đổi đường
   * của bong bóng đã hỏi lại đúng đường ấy.
   */
  folded: Part[];
};

export function RoutedDetails({ answer, folded }: Props) {
  const data = answer.data;
  // Câu bị guard hay Hasura từ chối thì mở sẵn, như màn hình hỏi dữ liệu: lý do từ chối trỏ tới phần tử trong câu.
  const rejectedQuery = data?.outcome === "refused" && data.query !== "";
  return (
    <AnswerDetails open={rejectedQuery}>
      <Text size="sm">
        Đã hỏi trong {WHERE[answer.route]}: {why(answer)}.
      </Text>
      {folded.map((part) => (
        <Text key={part} size="sm">
          Phần {PART_NAME[part]}: trợ lý không trả lời. {reasonOf(answer, part)}
        </Text>
      ))}
      {answer.documents?.model && <Text size="sm">{modelLine(answer.documents.model)}</Text>}
      {/* Theo ý định (ADR 0084) mô hình chỉ dịch câu hỏi, mã dựng câu: không ghi "câu do mô hình viết". */}
      {data?.model && !data.decision && (
        <Text size="sm">
          {queryModelLine(data.model)}
          {data.attempts === 2 && "; bước kiểm an toàn từ chối câu đầu, mô hình đã viết lại một lần"}.
        </Text>
      )}
      {data?.decision && <DecisionFacts answer={data} />}
      {data && data.query !== "" && <Query answer={data} />}
    </AnswerDetails>
  );
}

function why(answer: RoutedAnswer): string {
  const from = answer.fallback_from;
  if (!from || from === answer.route) return WHY[answer.routed_by];
  return `trợ lý hỏi trong ${from === "documents" ? "văn bản" : "dữ liệu"} trước nhưng không có căn cứ, nên hỏi thêm ở đây`;
}

function reasonOf(answer: RoutedAnswer, part: Part): string {
  if (part === "documents") return answer.documents?.reason ?? "";
  return answer.data ? refusalText(answer.data) : "";
}

function Query({ answer }: { answer: DataAnswer }) {
  return (
    <Stack gap={4}>
      <Title order={3} size="h5">
        {answer.outcome === "refused" ? "Câu truy vấn bị từ chối" : "Câu truy vấn đã chạy"}
      </Title>
      {answer.decision && <Text size="sm">Câu truy vấn do mã dựng, chạy bằng quyền của bạn.</Text>}
      {/* Câu truy vấn dài một dòng; xuống dòng để đọc hết trên điện thoại mà không phải cuộn ngang trong bong bóng. */}
      <Code block style={{ whiteSpace: "pre-wrap" }}>
        {answer.query}
      </Code>
    </Stack>
  );
}
