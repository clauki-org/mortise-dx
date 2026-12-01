// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các bảng của trang "Kho dữ liệu" (ADR 0095): dòng của bảng tổng hợp, dòng gốc đã lưu trữ kèm kết quả tính lại băm,
// và danh sách tệp có nút "Kiểm tệp" đọc lại tệp trên máy chủ. LakePage.tsx ghép chúng với bộ chọn và phân trang.

import { Badge, Button, Code, Group, Stack, Table, Text } from "@mantine/core";
import { useMutation } from "@tanstack/react-query";
import type { Row } from "./dashboardConfig";
import { formatDate, formatDateTime, formatNumber, formatRounded } from "./format";
import { type AggregateInfo, type ArchiveFile, type ArchiveRow, checkFile, PERIOD_LABEL, shortHash } from "./lake";
import { ErrorNotice } from "./States";
import { useSession } from "./session";
import { Blank, TableScroll } from "./TableScroll";

function cell(value: unknown) {
  if (value === null || value === undefined || value === "") return <Blank />;
  if (typeof value === "number") return Number.isInteger(value) ? formatNumber(value) : formatRounded(value);
  return String(value);
}

export function AggregateTable({ info, rows, withUnit }: { info: AggregateInfo; rows: Row[]; withUnit: boolean }) {
  const period = info.period;
  return (
    <TableScroll label="Dòng của bảng tổng hợp" minWidth={640}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            {withUnit && <Table.Th>Đơn vị</Table.Th>}
            <Table.Th>{PERIOD_LABEL[period]}</Table.Th>
            {info.columns.map((column) => (
              <Table.Th key={column.name}>{column.label}</Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: dòng tổng hợp không có khóa riêng; thứ tự do máy chủ cố định
            <Table.Tr key={index}>
              {withUnit && <Table.Td>{String(row.tenant_id)}</Table.Td>}
              <Table.Td>
                {period === "month" ? String(row.month).slice(0, 7) : formatDate(String(row[period]))}
              </Table.Td>
              {info.columns.map((column) => (
                <Table.Td key={column.name} style={{ overflowWrap: "anywhere" }}>
                  {cell(row[column.name])}
                </Table.Td>
              ))}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

const verdict = (ok: boolean) => (
  <Badge color={ok ? "green" : "red"} variant="light">
    {ok ? "Khớp" : "Không khớp"}
  </Badge>
);

export function ArchiveTable({ rows }: { rows: ArchiveRow[] }) {
  return (
    <TableScroll label="Dòng gốc đã lưu trữ" minWidth={820}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Khóa</Table.Th>
            <Table.Th>Lúc</Table.Th>
            <Table.Th>Nội dung</Table.Th>
            <Table.Th>Băm dòng</Table.Th>
            <Table.Th>Tính lại băm</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={`${row.file} ${row.row_hash}`}>
              <Table.Td style={{ overflowWrap: "anywhere" }}>{row.key}</Table.Td>
              <Table.Td>{formatDateTime(row.at)}</Table.Td>
              <Table.Td style={{ overflowWrap: "anywhere" }}>
                {row.row === null ? (
                  <Text size="sm">Bảng có dòng riêng, không hiện nội dung</Text>
                ) : (
                  <Code>{row.row}</Code>
                )}
              </Table.Td>
              <Table.Td title={row.row_hash}>
                <Code>{shortHash(row.row_hash)}</Code>
              </Table.Td>
              <Table.Td>{verdict(row.row_ok)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

function FileCheckButton({ file }: { file: ArchiveFile }) {
  const { getToken } = useSession();
  const check = useMutation({ mutationFn: () => checkFile(getToken(), file.id) });
  return (
    <Stack gap={4}>
      <Group gap="xs">
        <Button size="xs" variant="light" onClick={() => check.mutate()} loading={check.isPending}>
          Kiểm tệp
        </Button>
        {check.data && <span role="status">{verdict(check.data.ok)}</span>}
      </Group>
      {check.data?.problem && <Text size="sm">{check.data.problem}</Text>}
      {check.error && <ErrorNotice title="Không kiểm được tệp" error={check.error} />}
    </Stack>
  );
}

export function FileList({ files }: { files: ArchiveFile[] }) {
  return (
    <TableScroll label="Tệp trong kho lạnh" minWidth={720}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Tệp</Table.Th>
            <Table.Th>Lưu trữ lúc</Table.Th>
            <Table.Th>SHA-256 của tệp</Table.Th>
            <Table.Th>Chống sửa xóa</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {files.map((file) => (
            <Table.Tr key={file.id}>
              <Table.Td style={{ overflowWrap: "anywhere" }}>{file.object_key}</Table.Td>
              <Table.Td>{formatDateTime(file.created_at)}</Table.Td>
              <Table.Td title={file.sha256}>
                <Code>{shortHash(file.sha256)}</Code>
              </Table.Td>
              <Table.Td>
                <FileCheckButton file={file} />
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}
