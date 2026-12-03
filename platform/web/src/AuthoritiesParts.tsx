// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần vẽ của trang "Phân cấp thẩm quyền" (AuthoritiesPage.tsx, ADR 0086): khung của một bước với các dòng, ô chọn
// vai trò, nút lưu và về mặc định, và hộp xác nhận. Không gọi API; trang truyền dữ liệu và hàm xử lý vào.

import {
  Alert,
  Button,
  Group,
  Modal,
  NativeSelect,
  Paper,
  Stack,
  Table,
  Text,
  Title,
  VisuallyHidden,
} from "@mantine/core";
import { useId, useState } from "react";
import {
  type AuthorityRow,
  type Change,
  effectText,
  isDefault,
  optionsOf,
  roleLabel,
  ruleText,
  type Step,
} from "./authorities";
import { StatusBadge } from "./StatusBadge";
import { TableScroll } from "./TableScroll";

const defaultText = (row: AuthorityRow) =>
  row.default_role === null
    ? "Chưa ghi (báo bộ phận kỹ thuật cài lại ứng dụng)"
    : roleLabel(row.default_role, row.scope);

type RowProps = { row: AuthorityRow; busy: boolean; onChange: (change: Change) => void };

/** Một dòng của bước: áp cho hồ sơ nào, vai trò hiện tại (đổi được), mặc định của gói, nút lưu và về mặc định. */
function RuleRow({ row, busy, onChange }: RowProps) {
  const [role, setRole] = useState(row.role);
  const options = optionsOf(row);
  const fixed = row.choices === null;
  const matches = isDefault(row);
  return (
    <Table.Tr>
      <Table.Td>{ruleText(row)}</Table.Td>
      <Table.Td>
        <NativeSelect
          // Ô chọn trong bảng co theo cột tới mức cắt tên vai trò ("Người duyệt của đơn v"); ô rộng theo tên dài nhất.
          style={{ minWidth: "max-content" }}
          aria-label={`Vai trò cho: ${ruleText(row)}`}
          value={role}
          onChange={(event) => setRole(event.currentTarget.value)}
          data={options.map((value) => ({ value, label: roleLabel(value, row.scope) }))}
          disabled={busy || fixed}
          description={fixed ? "Ứng dụng chưa khai vai trò được chọn" : undefined}
        />
      </Table.Td>
      <Table.Td>
        <Stack gap={4}>
          <Text size="sm">{defaultText(row)}</Text>
          {matches === false && <StatusBadge tone="warn">Đã đổi</StatusBadge>}
        </Stack>
      </Table.Td>
      <Table.Td>
        <Group gap="xs" wrap="nowrap">
          <Button
            size="xs"
            disabled={busy || role === row.role}
            onClick={() => onChange({ row, role, above: row.above })}
          >
            Lưu
          </Button>
          <Button
            size="xs"
            variant="default"
            disabled={busy || matches !== false || row.default_role === null}
            onClick={() => onChange({ row, role: row.default_role ?? row.role, above: row.default_above })}
          >
            Về mặc định
          </Button>
        </Group>
      </Table.Td>
    </Table.Tr>
  );
}

type StepProps = { step: Step; app: string; busy: boolean; onChange: (change: Change) => void };

export function StepCard({ step, app, busy, onChange }: StepProps) {
  const headingId = useId();
  return (
    <Paper component="section" withBorder radius="md" p="md" aria-labelledby={headingId}>
      <Stack gap="xs">
        <Title order={3} size="h5" id={headingId}>
          {step.title}
        </Title>
        <Text size="sm" c="gray.7">
          {app}
        </Text>
        <TableScroll label={`Các dòng của bước ${step.title}`} minWidth={640}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Áp cho</Table.Th>
                <Table.Th>Vai trò hiện tại</Table.Th>
                <Table.Th>Mặc định của ứng dụng</Table.Th>
                <Table.Th>
                  <VisuallyHidden>Thao tác</VisuallyHidden>
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {step.rows.map((row) => (
                // key theo vai trò: lưu xong thì ô chọn đặt lại theo giá trị mới của CSDL.
                <RuleRow key={`${row.rule}-${row.role}`} row={row} busy={busy} onChange={onChange} />
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      </Stack>
    </Paper>
  );
}

type ConfirmProps = {
  change: Change | null;
  unit: string;
  step: string;
  pending: boolean;
  refusal: string | null;
  onClose: () => void;
  onSave: () => void;
};

export function ConfirmSave({ change, unit, step, pending, refusal, onClose, onSave }: ConfirmProps) {
  return (
    <Modal
      opened={change !== null}
      onClose={onClose}
      title="Đổi phân cấp thẩm quyền"
      closeOnClickOutside={!pending}
      closeButtonProps={{ "aria-label": "Đóng hộp xác nhận" }}
    >
      {change && (
        <Stack>
          {effectText(unit, step, change).map((line) => (
            <Text size="sm" key={line}>
              {line}
            </Text>
          ))}
          <Text size="sm">Lần đổi được ghi vào nhật ký: ai đổi, dòng nào, trước và sau.</Text>
          {refusal && (
            <Alert color="red" title="Không lưu được">
              {refusal}
            </Alert>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose} disabled={pending}>
              Hủy
            </Button>
            <Button onClick={onSave} loading={pending}>
              Lưu
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
