// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần dữ liệu của màn hình hỏi chung khi dịch vụ trả lời theo ý định (ADR 0084, ADR 0099): dòng phạm vi đứng đầu, câu
// theo mẫu, bảng dòng nếu có; lời hỏi lại K1 kèm nút (bấm là hỏi lại với lựa chọn đã ghim), K2 và K3 là chữ cố định
// của dịch vụ, K3 kèm điều hỏi được. "Cách quyết" (mã luật, câu truy vấn đã dựng, thực thể và tập dòng) đóng sẵn: người
// hỏi đọc câu trả lời trước, ai cần kiểm thì một lần bấm. Mọi chữ ở đây là của dịch vụ hay của giao diện, không của mô
// hình; thành phần không có chữ của một lĩnh vực nào.

import { Alert, Box, Button, Code, Group, List, Stack, Text } from "@mantine/core";
import { DataResult } from "./AssistantData";
import type { DataAnswer, IntentPin, Rowset } from "./assistant";

// Nghĩa ngắn của từng mã luật, theo bảng luật của ADR 0084; mã lạ hiện nguyên mã.
export const RULES: Record<string, string> = {
  V1: "ý định sai dạng",
  V2: "số đo, chiều hay giá trị không thuộc nguồn đã chọn",
  V3: "chưa rõ câu hỏi hỏi nguồn nào",
  U1: "tên đơn vị ngoài phạm vi tài khoản",
  U2: "câu hỏi nêu đơn vị hay phạm vi mà ý định bỏ sót",
  R1: "không vai trò nào của bạn đọc được tập dòng được hỏi",
  R2: "chưa rõ hỏi tập dòng nào",
  W1: "câu hỏi nói cả đơn vị mà bạn chỉ có dòng giao cho mình",
  W2: "câu hỏi nói các đơn vị cấp dưới",
  T1: "hai bản dịch câu hỏi lệch nhau",
  A1: "vai trò của bạn đọc đúng tập dòng được hỏi",
  A2: "đổi sang nguồn khác có cùng số đo",
  A3: "theo lựa chọn bạn đã bấm",
  E1: "câu truy vấn không chạy được",
  E2: "dữ liệu lệch phạm vi tài khoản",
  E3: "danh sách chạm trần số dòng",
  E4: "nhóm quá nhỏ để nói số",
  E5: "không dòng nào có giá trị",
};

export const ROWSETS: Record<Rowset, string> = {
  assigned_to_me: "dòng giao cho bạn",
  whole_unit: "cả đơn vị",
  child_units: "các đơn vị cấp dưới",
  shared_with_unit: "dữ liệu đơn vị khác chia sẻ",
};

type Props = { answer: DataAnswer; onPin: (pin: IntentPin) => void; busy: boolean };

/** Phần dữ liệu; câu trả lời không theo ý định (câu mẫu, GraphQL do mô hình viết) hiện như màn hình hỏi dữ liệu. */
export function DataPart({ answer, onPin, busy }: Props) {
  const decision = answer.decision;
  if (!decision) return <DataResult answer={answer} />;
  if (answer.outcome === "refused") {
    return (
      <Stack gap="xs">
        <Alert color="yellow" title="Trợ lý không trả lời phần dữ liệu">
          {answer.reason}
        </Alert>
        {decision.choices.length > 0 && (
          <Group gap="xs">
            {decision.choices.map((choice) => (
              <Button
                key={choice.label}
                variant="default"
                size="compact-sm"
                disabled={busy}
                onClick={() => onPin(choice.pin)}
              >
                {choice.label}
              </Button>
            ))}
          </Group>
        )}
        {decision.askable.length > 0 && (
          <Box>
            <Text size="sm">Hỏi được về:</Text>
            <List size="sm">
              {decision.askable.map((label) => (
                <List.Item key={label}>{label}</List.Item>
              ))}
            </List>
          </Box>
        )}
        <HowDecided answer={answer} />
      </Stack>
    );
  }
  return (
    <Stack gap="xs">
      {answer.scope && <Text fw={600}>{answer.scope}</Text>}
      {/* DataResult hiện câu theo mẫu rồi lời giải thích đã kiểm của mô hình (ExplanationNote, ADR 0100). */}
      <DataResult answer={{ ...answer, answer: withoutScope(answer), query: "" }} />
      <HowDecided answer={answer} />
    </Stack>
  );
}

/** Câu theo mẫu bỏ dòng phạm vi ở đầu, vì dòng phạm vi đã hiện riêng bên trên. */
export function withoutScope(answer: DataAnswer): string | null {
  const text = answer.answer ?? null;
  if (!text || !answer.scope || !text.startsWith(answer.scope)) return text;
  return text.slice(answer.scope.length).trim() || null;
}

function HowDecided({ answer }: { answer: DataAnswer }) {
  const evidence = answer.evidence;
  return (
    <Box component="details">
      <Text component="summary" size="sm" c="blue" style={{ cursor: "pointer" }}>
        Cách quyết
      </Text>
      <Stack gap="xs" mt="xs">
        <List size="sm">
          {(answer.decision?.codes ?? []).map((code) => (
            <List.Item key={code}>
              {code}: {RULES[code] ?? "mã luật"}
            </List.Item>
          ))}
        </List>
        {evidence && (
          <Text size="sm">
            Nguồn: {evidence.entity}; tập dòng: {ROWSETS[evidence.rowset]}
            {evidence.measure && `; số đo: ${evidence.measure}`}
            {evidence.filters.length > 0 && `; lọc: ${evidence.filters.join(", ")}`}
          </Text>
        )}
        {answer.query !== "" && (
          <>
            <Text size="sm">Câu truy vấn do mã dựng, chạy bằng quyền của bạn:</Text>
            <Code block>{answer.query}</Code>
          </>
        )}
      </Stack>
    </Box>
  );
}
