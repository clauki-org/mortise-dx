// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần vẽ của trang "Đăng nhập" (LoginPolicyPage.tsx, ADR 0079): thẻ của một đơn vị, ô chọn cách đăng nhập, phần
// tư vấn (luật đã khớp, lý do, điều đổi lại), hộp xác nhận và nhật ký đổi. Không gọi API; trang truyền dữ liệu vào.
// Trạng thái luôn ghi bằng chữ, không chỉ bằng màu.

import { Alert, Button, Checkbox, Group, List, Modal, Paper, Radio, Stack, Table, Text, Title } from "@mantine/core";
import { useId, useState } from "react";
import { formatDateTime } from "./format";
import type { Advice, Warning } from "./loginAdvice";
import { type LoginUnit, OTP_LABEL, PASSKEY_LABEL, type Policy, type PolicyChangeRow } from "./loginPolicy";
import { ErrorNotice } from "./States";
import { StatusBadge } from "./StatusBadge";
import { TableScroll } from "./TableScroll";

const policyText = (policy: Policy) => `${OTP_LABEL[policy.otp]}; ${PASSKEY_LABEL(policy.passkey)}`;

function unitFacts(unit: LoginUnit): string {
  const approvers = unit.approvers === null ? "chưa biết số người duyệt" : `${unit.approvers} người duyệt`;
  const children = unit.children > 0 ? `, ${unit.children} đơn vị con` : "";
  return `${approvers}${children}`;
}

type CardProps = { unit: LoginUnit; selected: boolean; onSelect: () => void };

/** Thẻ của một đơn vị: tên, cách đăng nhập hiện tại, nút chọn để đổi. */
export function UnitCard({ unit, selected, onSelect }: CardProps) {
  const headingId = useId();
  return (
    <Paper component="section" withBorder radius="md" p="md" aria-labelledby={headingId}>
      <Stack gap={6}>
        <Group gap="xs">
          <Title order={2} size="h5" id={headingId}>
            {unit.name}
          </Title>
          {unit.own && <StatusBadge tone="info">Đơn vị của bạn</StatusBadge>}
        </Group>
        <Group gap="xs">
          <StatusBadge tone={unit.policy.otp === "all" ? "ok" : "neutral"}>{OTP_LABEL[unit.policy.otp]}</StatusBadge>
          <StatusBadge tone={unit.policy.passkey ? "ok" : "neutral"}>{PASSKEY_LABEL(unit.policy.passkey)}</StatusBadge>
        </Group>
        <Text size="sm" c="gray.7">
          {unitFacts(unit)}
        </Text>
        <Group>
          <Button size="xs" variant={selected ? "filled" : "light"} onClick={onSelect} aria-pressed={selected}>
            {selected ? "Đang chọn" : `Chọn ${unit.name}`}
          </Button>
        </Group>
      </Stack>
    </Paper>
  );
}

type ChoiceProps = { value: Policy; onChange: (policy: Policy) => void; disabled: boolean };

/** Hai lựa chọn độc lập: OTP (mọi người hay chỉ người duyệt), Passkey (cho phép hay không). */
export function PolicyChoice({ value, onChange, disabled }: ChoiceProps) {
  return (
    <Stack gap="md">
      <Radio.Group
        label="Mã OTP khi đăng nhập"
        value={value.otp}
        onChange={(otp) => onChange({ ...value, otp: otp === "all" ? "all" : "approvers" })}
      >
        <Stack gap={6} mt={6}>
          <Radio value="all" label="OTP cho mọi người của đơn vị" disabled={disabled} />
          <Radio value="approvers" label="OTP chỉ cho người duyệt (mặc định)" disabled={disabled} />
        </Stack>
      </Radio.Group>
      <Radio.Group
        label="Đăng nhập bằng Passkey"
        value={value.passkey ? "yes" : "no"}
        onChange={(passkey) => onChange({ ...value, passkey: passkey === "yes" })}
      >
        <Stack gap={6} mt={6}>
          <Radio value="yes" label="Cho phép Passkey" disabled={disabled} />
          <Radio value="no" label="Không cho Passkey" disabled={disabled} />
        </Stack>
      </Radio.Group>
      <Text size="sm" c="gray.7">
        Người duyệt luôn phải nhập OTP, dù chọn gì.
      </Text>
    </Stack>
  );
}

type AdviceProps = { advice: Advice; onUse: () => void; disabled: boolean };

/** Lời khuyên và mọi luật đã khớp: mỗi luật một lý do và một điều đổi lại. */
export function AdvicePanel({ advice, onUse, disabled }: AdviceProps) {
  const headingId = useId();
  return (
    <Paper component="section" withBorder radius="md" p="md" aria-labelledby={headingId}>
      <Stack gap="sm">
        <Title order={3} size="h5" id={headingId}>
          Tư vấn
        </Title>
        <Text size="sm" fw={600}>
          Nên chọn: {policyText(advice.recommended)}
        </Text>
        <List spacing="sm" size="sm">
          {advice.rules.map((rule) => (
            <List.Item key={rule.id}>
              <Text size="sm">{rule.reason}</Text>
              <Text size="sm" c="gray.7">
                Đổi lại: {rule.tradeoff}
              </Text>
            </List.Item>
          ))}
        </List>
        <Group>
          <Button size="xs" variant="light" onClick={onUse} disabled={disabled}>
            Chọn theo tư vấn
          </Button>
        </Group>
        <Text size="xs" c="gray.7">
          Tư vấn tính theo luật cố định từ dữ liệu của đơn vị, không dùng mô hình ngôn ngữ.
        </Text>
      </Stack>
    </Paper>
  );
}

type ConfirmProps = {
  unit: LoginUnit | null;
  after: Policy;
  warnings: Warning[];
  blocked: string | null;
  needsSelfConfirm: boolean;
  pending: boolean;
  /** Lỗi của lần áp dụng vừa rồi; hiện trong hộp để người đổi đọc được lý do của máy chủ (403, 409, 502, 503) */
  error: unknown;
  onClose: () => void;
  onApply: (confirmSelf: boolean) => void;
};

/** Hộp xác nhận trước khi áp dụng: điều sẽ đổi, điều sẽ xảy ra, và ô đánh dấu khi đổi ảnh hưởng chính người đổi. */
export function ConfirmDialog(props: ConfirmProps) {
  const { unit, after, warnings, blocked, needsSelfConfirm, pending, error, onClose, onApply } = props;
  const [read, setRead] = useState(false);
  const close = () => {
    setRead(false);
    onClose();
  };
  return (
    <Modal
      opened={unit !== null}
      onClose={close}
      title="Đổi cách đăng nhập"
      closeOnClickOutside={!pending}
      closeButtonProps={{ "aria-label": "Đóng hộp xác nhận" }}
    >
      {unit && (
        <Stack>
          <Text size="sm">
            {unit.name}: từ "{policyText(unit.policy)}" sang "{policyText(after)}". Áp dụng từ lần đăng nhập sau; phiên
            đang mở không bị cắt.
          </Text>
          {warnings.length > 0 && (
            <List spacing="xs" size="sm">
              {warnings.map((warning) => (
                <List.Item key={warning.id}>{warning.text}</List.Item>
              ))}
            </List>
          )}
          {blocked && (
            <Alert color="red" title="Không đổi được">
              {blocked}
            </Alert>
          )}
          {needsSelfConfirm && !blocked && (
            <Checkbox
              checked={read}
              onChange={(event) => setRead(event.currentTarget.checked)}
              label="Tôi đã đọc và hiểu cách đăng nhập của chính tôi sẽ đổi"
            />
          )}
          {error !== null && error !== undefined && <ErrorNotice title="Không đổi được cách đăng nhập" error={error} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={close} disabled={pending}>
              Hủy
            </Button>
            <Button
              onClick={() => onApply(needsSelfConfirm)}
              loading={pending}
              disabled={blocked !== null || (needsSelfConfirm && !read)}
            >
              Áp dụng
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

/** Các lần đổi gần nhất trong org: ai, đơn vị nào, trước và sau, lúc nào. */
export function ChangeLog({ rows, names }: { rows: PolicyChangeRow[]; names: Map<string, string> }) {
  if (rows.length === 0) {
    return (
      <Text size="sm" c="gray.7">
        Chưa có lần đổi nào trên trang này.
      </Text>
    );
  }
  return (
    <TableScroll label="Nhật ký đổi cách đăng nhập" minWidth={640}>
      <Table striped>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Lúc</Table.Th>
            <Table.Th>Đơn vị</Table.Th>
            <Table.Th>Người đổi</Table.Th>
            <Table.Th>Trước</Table.Th>
            <Table.Th>Sau</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={`${row.at}-${row.tenant}`}>
              <Table.Td>{formatDateTime(row.at)}</Table.Td>
              <Table.Td>{names.get(row.tenant) ?? row.tenant}</Table.Td>
              <Table.Td>{row.actor}</Table.Td>
              <Table.Td>{policyText(row.before)}</Table.Td>
              <Table.Td>{policyText(row.after)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}
