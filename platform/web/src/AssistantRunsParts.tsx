// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần của trang "Giám sát trợ lý" (ADR 0091): ô số của cả khoảng, bảng số lượt theo ngày và theo kết quả, và bảng
// các lượt (lúc, loại, kết quả, lý do, mô hình, thời gian, người hỏi). Không có cột câu hỏi: bảng nguồn không lưu câu
// hỏi. AssistantRunsPage.tsx ghép chúng với bộ lọc và phân trang.

import { Paper, SimpleGrid, Table, Text } from "@mantine/core";
import {
  type DayCounts,
  KIND_LABEL,
  OUTCOME_LABEL,
  OUTCOMES,
  type Outcome,
  type Run,
  reasonText,
  totals,
} from "./assistantRuns";
import { formatDate, formatDateTime, formatNumber } from "./format";
import { useSession } from "./session";
import { Blank, TableScroll } from "./TableScroll";

export function Totals({ rows }: { rows: DayCounts[] }) {
  const sum = totals(rows);
  const tiles: { key: Outcome | "total"; label: string }[] = [
    { key: "total", label: "Tổng số lượt" },
    ...OUTCOMES.map((outcome) => ({ key: outcome, label: OUTCOME_LABEL[outcome] })),
  ];
  return (
    <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm">
      {tiles.map((tile) => (
        <Paper key={tile.key} withBorder radius="md" p="md">
          <Text size="sm" c="gray.7">
            {tile.label}
          </Text>
          <Text size="xl" fw={700}>
            {formatNumber(sum[tile.key])}
          </Text>
        </Paper>
      ))}
    </SimpleGrid>
  );
}

export function Days({ rows }: { rows: DayCounts[] }) {
  return (
    <TableScroll label="Số lượt theo ngày" minWidth={480}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Ngày</Table.Th>
            {OUTCOMES.map((outcome) => (
              <Table.Th key={outcome} ta="right">
                {OUTCOME_LABEL[outcome]}
              </Table.Th>
            ))}
            <Table.Th ta="right">Tổng</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={row.day}>
              <Table.Td>{formatDate(row.day)}</Table.Td>
              {OUTCOMES.map((outcome) => (
                <Table.Td key={outcome} ta="right">
                  {formatNumber(row[outcome])}
                </Table.Td>
              ))}
              <Table.Td ta="right">{formatNumber(row.total)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

function modelText(run: Run) {
  if (!run.model) return <Blank />;
  return run.model_provider ? `${run.model} (${run.model_provider})` : run.model;
}

export function Runs({ rows }: { rows: Run[] }) {
  const { user } = useSession();
  return (
    <TableScroll label="Các lượt hỏi" minWidth={820}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Lúc</Table.Th>
            <Table.Th>Loại</Table.Th>
            <Table.Th>Kết quả</Table.Th>
            <Table.Th>Lý do</Table.Th>
            <Table.Th>Mô hình</Table.Th>
            <Table.Th ta="right">Thời gian (ms)</Table.Th>
            <Table.Th>Người hỏi</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((run) => (
            <Table.Tr key={run.id}>
              <Table.Td>{formatDateTime(run.ran_at)}</Table.Td>
              <Table.Td>{KIND_LABEL[run.kind]}</Table.Td>
              <Table.Td>{OUTCOME_LABEL[run.outcome]}</Table.Td>
              <Table.Td>{reasonText(run.reason_code) ?? <Blank />}</Table.Td>
              <Table.Td style={{ overflowWrap: "anywhere" }}>{modelText(run)}</Table.Td>
              <Table.Td ta="right">{formatNumber(run.duration_ms)}</Table.Td>
              <Table.Td style={{ overflowWrap: "anywhere" }}>
                {run.asked_by}
                {run.asked_by === user.profile.sub && " (bạn)"}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}
