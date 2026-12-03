// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thành phần trợ lý hỏi dữ liệu (ADR 0027, ADR 0034): câu mẫu của gói hiện thành nút, bấm là chạy câu truy vấn viết
// sẵn qua /v1/assistant/data-queries; câu gõ vào ô hỏi đi qua /v1/assistant/data-questions, nơi mô hình viết câu truy
// vấn. Cả hai cho kết quả là bảng do giao diện vẽ, kèm đúng câu truy vấn đã chạy; mô hình không viết chữ nào trong
// bảng. Mỗi ô hiện như chữ
// thường: dữ liệu do người dùng nhập (tên một bản ghi, ghi chú) không bao giờ được hiểu là định dạng hay lệnh. Thành phần
// chỉ biết cấu hình của nó, gói và mục menu (ADR 0013); không có chữ của một lĩnh vực nào.

import { Alert, Box, Button, Code, Group, Loader, Stack, Table, Text, Textarea, Title } from "@mantine/core";
import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { ExplanationNote } from "./AssistantExplanation";
import {
  askData,
  type Cell,
  configProblems,
  type DataAnswer,
  type DataAssistantConfig,
  type DataExample,
  type DataTable,
  type ModelInfo,
  queryModelLine,
  runDataQuery,
} from "./assistant";
import { ExampleButton } from "./ChatThread";
import { PageHeader } from "./PageHeader";
import { ErrorNotice } from "./States";
import { useSession } from "./session";
import { TableScroll } from "./TableScroll";

type Props = { config: DataAssistantConfig; app: string; item: string };
// Câu mẫu chạy câu viết sẵn; câu gõ tự do để mô hình viết câu. Một kết quả trên màn hình cho cả hai.
type Asked = { example: DataExample } | { question: string };

export function AssistantData({ config, app, item }: Props) {
  const { getToken } = useSession();
  const [question, setQuestion] = useState("");
  const running = useMutation({
    mutationFn: (asked: Asked) =>
      "example" in asked
        ? runDataQuery(getToken(), app, item, asked.example)
        : askData(getToken(), app, item, asked.question),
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
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (question.trim() && !running.isPending) running.mutate({ question: question.trim() });
  };
  const writing = running.variables !== undefined && "question" in running.variables;
  return (
    <Stack>
      <PageHeader
        title="Hỏi dữ liệu"
        description={`${config.intro} Kết quả chỉ gồm dữ liệu mà tài khoản đang hỏi được quyền xem.`}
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
            <Button type="submit" disabled={!question.trim() || running.isPending}>
              Hỏi
            </Button>
            {config.data.examples.map((example) => (
              <ExampleButton
                key={example.id}
                question={example.question}
                disabled={running.isPending}
                onAsk={() => running.mutate({ example })}
              />
            ))}
          </Group>
        </Stack>
      </form>
      {running.isPending && (
        // Mô hình có thể mất hàng chục giây để viết câu; nói rõ để người hỏi không bấm lại.
        <Group gap="xs">
          <Loader size="sm" aria-hidden />
          <Text>{writing ? "Mô hình đang viết câu truy vấn; có thể mất một lúc." : "Đang chạy câu truy vấn."}</Text>
        </Group>
      )}
      {running.isError && <ErrorNotice title="Chưa chạy được" error={running.error} />}
      {running.data && <DataResult answer={running.data} />}
    </Stack>
  );
}

// Lời từ chối theo bước đã từ chối câu hỏi gõ tự do: chữ cố định của giao diện, không phải chữ của mô hình.
const REFUSED: Record<Exclude<NonNullable<DataAnswer["refused_by"]>, "rules">, string> = {
  model:
    "Mô hình không viết câu truy vấn cho câu hỏi này: câu hỏi nằm ngoài các bảng của mục, hỏi dữ liệu của đơn vị " +
    "khác hay đòi sửa dữ liệu. Không câu nào được chạy.",
  guard: "Câu truy vấn mô hình viết không qua bước kiểm an toàn nên không được chạy.",
  hasura: "Máy chủ dữ liệu từ chối câu truy vấn đã qua bước kiểm an toàn; không có dữ liệu nào được trả.",
};

/** Lời từ chối dạng chữ cho mục "Chi tiết" của màn hình hỏi chung: cùng lời cố định như hộp từ chối bên dưới. */
export function refusalText(answer: DataAnswer): string {
  if (answer.refused_by === null || answer.refused_by === "rules") return answer.reason ?? "";
  const fixed = REFUSED[answer.refused_by];
  return answer.refused_by === "guard" && answer.reason ? `${fixed} ${answer.reason}` : fixed;
}

/**
 * Bảng kết quả hay lời từ chối, kèm câu truy vấn; tách ra để AssistantData.test.tsx kiểm cách hiện. Màn hình hỏi chung
 * đặt dòng mô hình và câu truy vấn vào mục "Chi tiết" của nó (`withDetails={false}`), để không có hai chỗ ghi cùng
 * một câu.
 */
export function DataResult({ answer, withDetails = true }: { answer: DataAnswer; withDetails?: boolean }) {
  return (
    <Stack>
      {/* Câu theo mẫu của ADR 0084, dòng phạm vi đứng đầu; chữ của dịch vụ, không của mô hình. */}
      {answer.answer && <Text style={{ whiteSpace: "pre-line" }}>{answer.answer}</Text>}
      {answer.explanation && <ExplanationNote explanation={answer.explanation} />}
      {answer.outcome === "refused" ? (
        <Refusal answer={answer} />
      ) : (
        answer.tables.map((table, index) => (
          // Hai bảng có thể cùng tiêu đề (tổng hợp và danh sách của cùng một nguồn); thứ tự không đổi.
          // biome-ignore lint/suspicious/noArrayIndexKey: tiêu đề có thể trùng, xem chú thích trên
          <ResultTable key={`${index}/${table.title}`} table={table} />
        ))
      )}
      {/* Theo ý định (ADR 0084) mô hình chỉ dịch câu hỏi, mã dựng câu: không ghi "câu do mô hình viết". */}
      {withDetails && answer.model && !answer.decision && <WrittenBy model={answer.model} answer={answer} />}
      {withDetails && answer.query !== "" && <QueryDisclosure answer={answer} />}
    </Stack>
  );
}

/**
 * Câu truy vấn là mã kỹ thuật: thu sau nút "Xem câu truy vấn" để bảng kết quả là điểm nhìn chính, nhưng vẫn một lần bấm
 * là đọc được, vì người hỏi cần đối chiếu câu đã chạy với điều mình hỏi (ADR 0027). Câu bị từ chối thì mở sẵn: lý do
 * từ chối trỏ tới phần tử trong câu.
 */
function QueryDisclosure({ answer }: { answer: DataAnswer }) {
  const refused = answer.outcome === "refused";
  // details của trình duyệt như "Chi tiết kỹ thuật" của States.tsx: mở bằng bàn phím, không cần trạng thái riêng.
  return (
    <Box component="details" open={refused}>
      <Text component="summary" size="sm" c="blue" style={{ cursor: "pointer" }}>
        Xem câu truy vấn
      </Text>
      <Stack gap="xs" mt="xs">
        <Title order={2} size="h4">
          {refused ? "Câu truy vấn bị từ chối" : "Câu truy vấn đã chạy"}
        </Title>
        <Code block>{answer.query}</Code>
      </Stack>
    </Box>
  );
}

function Refusal({ answer }: { answer: DataAnswer }) {
  // Câu mẫu không có refused_by: lý do của guard hay của dịch vụ hiện nguyên như trước. Bộ luật của ADR 0084 (`rules`)
  // trả một trong ba lời cố định của dịch vụ, cũng hiện nguyên.
  if (answer.refused_by === null || answer.refused_by === "rules") {
    return (
      <Alert color="yellow" title="Trợ lý không chạy câu này">
        {answer.reason}
      </Alert>
    );
  }
  return (
    <Alert color="yellow" title="Trợ lý không chạy câu này">
      <Text size="sm">{REFUSED[answer.refused_by]}</Text>
      {/* Lý do của guard nêu phần tử vi phạm trong câu hiện bên dưới; chữ của dịch vụ, không của mô hình. */}
      {answer.refused_by === "guard" && answer.reason && (
        <Text size="sm" mt="xs">
          {answer.reason}
        </Text>
      )}
    </Alert>
  );
}

function WrittenBy({ model, answer }: { model: ModelInfo; answer: DataAnswer }) {
  return (
    <Stack gap={4}>
      <Text size="sm" c="dimmed">
        {queryModelLine(model)}
        {answer.attempts === 2 && "; bước kiểm an toàn từ chối câu đầu, mô hình đã viết lại một lần"}.
      </Text>
      {answer.outcome === "data" && (
        <Text size="sm" c="dimmed">
          Mở "Xem câu truy vấn" bên dưới để chắc nó hỏi đúng điều bạn hỏi: câu đã qua bước kiểm an toàn vẫn có thể hiểu
          sai câu hỏi.
        </Text>
      )}
    </Stack>
  );
}

function ResultTable({ table }: { table: DataTable }) {
  return (
    <Stack gap="xs">
      <Title order={2} size="h4">
        {table.title}
      </Title>
      {table.rows.length === 0 ? (
        <Text>Không có dòng nào trong phạm vi quyền của tài khoản này.</Text>
      ) : (
        <TableScroll label={table.title} minWidth={0}>
          <Table striped withTableBorder>
            <Table.Thead>
              <Table.Tr>
                {table.columns.map((column) => (
                  <Table.Th key={column.key}>{column.label}</Table.Th>
                ))}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {table.rows.map((row, index) => (
                // Dòng không có khóa riêng (cột do câu truy vấn chọn); danh sách vẽ một lần cho mỗi kết quả.
                // biome-ignore lint/suspicious/noArrayIndexKey: dòng không có khóa ổn định, xem chú thích trên
                <Table.Tr key={index}>
                  {table.columns.map((column) => (
                    <Table.Td key={column.key}>{text(row[column.key])}</Table.Td>
                  ))}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}
    </Stack>
  );
}

// React thoát chữ khi vẽ, nên ô chứa thẻ HTML hay lời "bỏ qua quy tắc" hiện đúng như chữ đã nhập.
const text = (value: Cell | undefined) => (value === null || value === undefined ? "" : String(value));
