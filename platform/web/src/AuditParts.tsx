// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần của trang "Nhật ký thay đổi" (ADR 0089): nút kiểm chuỗi băm với kết quả, và bảng các dòng nhật ký, mỗi dòng
// mở ra các trường trước và sau. AuditPage.tsx ghép chúng với bộ lọc và phân trang.

import { Alert, Button, Group, Stack, Table, Text } from "@mantine/core";
import { useMutation } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { type AuditEntry, changedFields, OP_LABEL, rowKeyText, verifyAudit } from "./audit";
import { formatDateTime, formatNumber } from "./format";
import { ErrorNotice } from "./States";
import { useSession } from "./session";
import { Blank, TableScroll } from "./TableScroll";

export function VerifyChain() {
  const { getToken } = useSession();
  const check = useMutation({ mutationFn: () => verifyAudit(getToken()) });
  const result = check.data;
  return (
    <Stack gap="sm">
      <Group>
        <Button onClick={() => check.mutate()} loading={check.isPending}>
          Kiểm chuỗi băm
        </Button>
        <Text size="sm" c="gray.7">
          Tính lại băm của mọi dòng còn trong CSDL, như lệnh make audit-verify trên máy chủ.
        </Text>
      </Group>
      {check.error && <ErrorNotice title="Không kiểm được chuỗi băm" error={check.error} />}
      {result?.intact && (
        <Alert color="green" title={`Nguyên vẹn, ${formatNumber(result.rows)} dòng`} role="status">
          Chuỗi băm khớp lúc {formatDateTime(result.checked_at)}. Số dòng là các dòng của đơn vị còn trong cơ sở dữ
          liệu; dòng đã chuyển sang kho lạnh do bộ phận kỹ thuật kiểm.
        </Alert>
      )}
      {result && !result.intact && result.first && (
        <Alert color="red" title="Chuỗi băm không còn nguyên vẹn" role="alert">
          {result.first.id !== null ? `Dòng ${result.first.id}: ${result.first.problem}.` : result.first.problem} Báo bộ
          phận kỹ thuật để đối chiếu với bản sao lưu.
        </Alert>
      )}
    </Stack>
  );
}

/** Trường trước và sau của một dòng; bảng có dòng riêng thì chỉ có một câu giải thích. */
function Diff({ entry }: { entry: AuditEntry }) {
  if (entry.values_hidden) {
    return (
      <Text size="sm" c="gray.7">
        Bảng này có dòng mà quản trị đơn vị không được đọc, nên nhật ký chỉ cho biết ai sửa và lúc nào.
      </Text>
    );
  }
  const changes = changedFields(entry);
  if (changes.length === 0) return <Text size="sm">Không trường nào đổi giá trị.</Text>;
  return (
    <Table withRowBorders={false} layout="fixed">
      <Table.Thead>
        <Table.Tr>
          <Table.Th w={180}>Trường</Table.Th>
          <Table.Th>Trước</Table.Th>
          <Table.Th>Sau</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {changes.map((change) => (
          <Table.Tr key={change.field}>
            <Table.Td style={{ overflowWrap: "anywhere" }}>{change.field}</Table.Td>
            <Table.Td style={{ overflowWrap: "anywhere" }} c="red.9">
              {change.before ?? <Blank />}
            </Table.Td>
            <Table.Td style={{ overflowWrap: "anywhere" }} c="green.9">
              {change.after ?? <Blank />}
            </Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

export function Entries({ rows }: { rows: AuditEntry[] }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <TableScroll label="Các dòng nhật ký" minWidth={720}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Lúc</Table.Th>
            <Table.Th>Bảng</Table.Th>
            <Table.Th>Thao tác</Table.Th>
            <Table.Th>Dòng</Table.Th>
            <Table.Th>Người sửa</Table.Th>
            <Table.Th>Chi tiết</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Fragment key={row.id}>
              <Table.Tr>
                <Table.Td>{formatDateTime(row.at)}</Table.Td>
                <Table.Td>{row.table_name}</Table.Td>
                <Table.Td>{OP_LABEL[row.op]}</Table.Td>
                <Table.Td style={{ overflowWrap: "anywhere" }}>{rowKeyText(row.row_key)}</Table.Td>
                <Table.Td style={{ overflowWrap: "anywhere" }}>
                  {row.actor}
                  {row.actor_role && ` (${row.actor_role})`}
                </Table.Td>
                <Table.Td>
                  <Button
                    variant="subtle"
                    size="compact-sm"
                    aria-expanded={open === row.id}
                    onClick={() => setOpen(open === row.id ? null : row.id)}
                  >
                    {open === row.id ? "Ẩn" : "Xem trước, sau"}
                  </Button>
                </Table.Td>
              </Table.Tr>
              {open === row.id && (
                <Table.Tr>
                  <Table.Td colSpan={6}>
                    <Diff entry={row} />
                  </Table.Td>
                </Table.Tr>
              )}
            </Fragment>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}
