// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần vẽ của trang "Người dùng" (UsersPage.tsx, ADR 0097): bảng tài khoản, hộp tạo tài khoản, hộp đổi vai trò, hộp
// hiện mật khẩu tạm một lần kèm nút chép, nhật ký. Không gọi API; trang truyền dữ liệu và hàm gửi vào. Trạng thái luôn
// ghi bằng chữ, không chỉ bằng màu.

import { Alert, Button, Checkbox, CopyButton, Group, Modal, Stack, Table, Text, TextInput } from "@mantine/core";
import { type FormEvent, useState } from "react";
import { formatDateTime } from "./format";
import { roleLabel, roleNoun, shownRoles } from "./roleLabels";
import { ErrorNotice } from "./States";
import { StatusBadge } from "./StatusBadge";
import { TableScroll } from "./TableScroll";
import { ACTION_LABELS, type NewUser, type TemporaryPassword, type UserChange, type UserRow } from "./users";

type Busy = { pending: boolean; error: unknown };

export type RowAction = "roles" | "lock" | "unlock" | "reset";

type TableProps = { rows: UserRow[]; me: string; onAction: (row: UserRow, action: RowAction) => void };

/** Bảng tài khoản; dòng của chính người xem không có nút, vì máy chủ không cho tự sửa mình. */
export function UserTable({ rows, me, onAction }: TableProps) {
  return (
    <TableScroll label="Danh sách tài khoản" minWidth={760}>
      <Table striped>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Tên đăng nhập</Table.Th>
            <Table.Th>Tên hiển thị</Table.Th>
            <Table.Th>Vai trò</Table.Th>
            <Table.Th>Trạng thái</Table.Th>
            <Table.Th>Thao tác</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={row.sub}>
              <Table.Td>{row.username}</Table.Td>
              <Table.Td>{row.display_name}</Table.Td>
              <Table.Td>
                <Group gap={4}>
                  {shownRoles(row.roles).map((role) => (
                    <StatusBadge key={role} tone={role === "user" ? "neutral" : "info"}>
                      {roleLabel(role)}
                    </StatusBadge>
                  ))}
                  {row.otp_required && <StatusBadge tone="warn">Bắt OTP riêng</StatusBadge>}
                </Group>
              </Table.Td>
              <Table.Td>
                <StatusBadge tone={row.enabled ? "ok" : "neutral"}>{row.enabled ? "Đang mở" : "Đã khóa"}</StatusBadge>
              </Table.Td>
              <Table.Td>
                {row.sub === me ? (
                  <Text size="sm" c="dimmed">
                    Tài khoản của bạn
                  </Text>
                ) : (
                  <Group gap={4} wrap="nowrap">
                    <Button
                      size="xs"
                      variant="light"
                      aria-label={`Vai trò của ${row.username}`}
                      onClick={() => onAction(row, "roles")}
                    >
                      Vai trò
                    </Button>
                    <Button
                      size="xs"
                      variant="light"
                      aria-label={`${row.enabled ? "Khóa" : "Mở khóa"} ${row.username}`}
                      onClick={() => onAction(row, row.enabled ? "lock" : "unlock")}
                    >
                      {row.enabled ? "Khóa" : "Mở khóa"}
                    </Button>
                    <Button
                      size="xs"
                      variant="subtle"
                      aria-label={`Đặt mật khẩu tạm cho ${row.username}`}
                      onClick={() => onAction(row, "reset")}
                    >
                      Đặt mật khẩu tạm
                    </Button>
                  </Group>
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

type RoleBoxesProps = {
  assignable: string[];
  roles: string[];
  otp: boolean;
  onChange: (roles: string[], otp: boolean) => void;
  disabled: boolean;
};

/** Ô chọn vai trò trong danh sách máy chủ cho gán; vai trò user luôn có nên không có ô. */
function RoleBoxes({ assignable, roles, otp, onChange, disabled }: RoleBoxesProps) {
  return (
    <Stack gap="xs">
      <Checkbox.Group
        label="Vai trò"
        description={`Mọi tài khoản đều là ${roleNoun("user")}. ${roleLabel("manager")} luôn phải nhập OTP.`}
        value={roles}
        onChange={(value) => onChange(value, otp)}
      >
        <Stack gap={6} mt={6}>
          {assignable.map((role) => (
            <Checkbox key={role} value={role} label={roleLabel(role)} disabled={disabled} />
          ))}
        </Stack>
      </Checkbox.Group>
      <Checkbox
        label="Bắt tài khoản này nhập OTP khi đăng nhập"
        checked={otp}
        onChange={(event) => onChange(roles, event.currentTarget.checked)}
        disabled={disabled}
      />
    </Stack>
  );
}

type CreateProps = Busy & {
  opened: boolean;
  assignable: string[];
  onClose: () => void;
  onCreate: (u: NewUser) => void;
};

export function CreateDialog({ opened, assignable, pending, error, onClose, onCreate }: CreateProps) {
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [roles, setRoles] = useState<string[]>([]);
  const [otp, setOtp] = useState(false);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onCreate({ username, display_name: name, email: email.trim() || null, roles, otp_required: otp });
  };
  return (
    <Modal opened={opened} onClose={onClose} title="Tạo tài khoản" closeButtonProps={{ "aria-label": "Đóng" }}>
      <form onSubmit={submit}>
        <Stack>
          <TextInput
            label="Tên đăng nhập"
            description="Chữ thường không dấu, số, dấu chấm; ví dụ nguyen.an"
            value={username}
            onChange={(event) => setUsername(event.currentTarget.value)}
            required
            autoComplete="off"
          />
          <TextInput
            label="Tên hiển thị"
            value={name}
            onChange={(event) => setName(event.currentTarget.value)}
            required
          />
          <TextInput
            label="Email"
            description="Không bắt buộc"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.currentTarget.value)}
          />
          <RoleBoxes
            assignable={assignable}
            roles={roles}
            otp={otp}
            disabled={pending}
            onChange={(next, nextOtp) => {
              setRoles(next);
              setOtp(nextOtp);
            }}
          />
          {Boolean(error) && <ErrorNotice title="Không tạo được tài khoản" error={error} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose} disabled={pending}>
              Hủy
            </Button>
            <Button type="submit" loading={pending}>
              Tạo
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

type RolesProps = Busy & {
  row: UserRow | null;
  assignable: string[];
  onClose: () => void;
  onSave: (roles: string[], otp: boolean) => void;
};

export function RolesDialog({ row, assignable, pending, error, onClose, onSave }: RolesProps) {
  const [roles, setRoles] = useState(() => (row ? row.roles.filter((r) => assignable.includes(r)) : []));
  const [otp, setOtp] = useState(row?.otp_required ?? false);
  return (
    <Modal
      opened={row !== null}
      onClose={onClose}
      title={row ? `Vai trò của ${row.username}` : ""}
      closeButtonProps={{ "aria-label": "Đóng" }}
    >
      <Stack>
        <RoleBoxes
          assignable={assignable}
          roles={roles}
          otp={otp}
          disabled={pending}
          onChange={(next, nextOtp) => {
            setRoles(next);
            setOtp(nextOtp);
          }}
        />
        <Text size="sm" c="dimmed">
          Vai trò mới có trong token từ lần đăng nhập sau của người này.
        </Text>
        {Boolean(error) && <ErrorNotice title="Không đổi được vai trò" error={error} />}
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose} disabled={pending}>
            Hủy
          </Button>
          <Button onClick={() => onSave(["user", ...roles], otp)} loading={pending}>
            Lưu vai trò
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

const CONFIRM_TEXT: Record<Exclude<RowAction, "roles">, { title: string; body: string; button: string }> = {
  lock: {
    title: "Khóa tài khoản",
    body: "Người này không đăng nhập được nữa và mọi phiên đang mở bị đóng. Dữ liệu và lịch sử của họ giữ nguyên.",
    button: "Khóa",
  },
  unlock: { title: "Mở khóa tài khoản", body: "Người này đăng nhập lại được như trước.", button: "Mở khóa" },
  reset: {
    title: "Đặt mật khẩu tạm",
    body: "Mật khẩu hiện tại hết dùng được, mọi phiên đang mở bị đóng. Mật khẩu tạm mới hiện một lần; người này phải đổi ở lần đăng nhập sau.",
    button: "Đặt mật khẩu tạm",
  },
};

type ConfirmProps = Busy & {
  target: { row: UserRow; action: Exclude<RowAction, "roles"> } | null;
  onClose: () => void;
  onConfirm: () => void;
};

export function ConfirmDialog({ target, pending, error, onClose, onConfirm }: ConfirmProps) {
  const text = target ? CONFIRM_TEXT[target.action] : null;
  return (
    <Modal
      opened={target !== null}
      onClose={onClose}
      title={text ? `${text.title} ${target?.row.username}` : ""}
      closeButtonProps={{ "aria-label": "Đóng" }}
    >
      {text && (
        <Stack>
          <Text size="sm">{text.body}</Text>
          {Boolean(error) && <ErrorNotice title="Không làm được" error={error} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose} disabled={pending}>
              Hủy
            </Button>
            <Button color={target?.action === "unlock" ? undefined : "red"} onClick={onConfirm} loading={pending}>
              {text.button}
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

/** Mật khẩu tạm hiện một lần: đóng hộp là mất, máy chủ không lưu và không trả lại. */
export function PasswordDialog({ result, onClose }: { result: TemporaryPassword | null; onClose: () => void }) {
  return (
    <Modal
      opened={result !== null}
      onClose={onClose}
      title="Mật khẩu tạm"
      closeOnClickOutside={false}
      closeButtonProps={{ "aria-label": "Đóng" }}
    >
      {result && (
        <Stack>
          <Text size="sm">
            Mật khẩu tạm của <b>{result.user.username}</b>. Chỉ hiện một lần: chép và đưa cho người dùng bằng kênh an
            toàn. Lần đăng nhập đầu họ phải đặt mật khẩu mới.
          </Text>
          <Group gap="sm" wrap="nowrap">
            <TextInput
              aria-label="Mật khẩu tạm"
              value={result.password}
              readOnly
              styles={{ input: { fontFamily: "monospace" } }}
              style={{ flex: 1 }}
            />
            <CopyButton value={result.password}>
              {({ copied, copy }) => (
                <Button onClick={copy} variant={copied ? "filled" : "light"}>
                  {copied ? "Đã chép" : "Chép"}
                </Button>
              )}
            </CopyButton>
          </Group>
          <Alert color="yellow" title="Đóng hộp này là không xem lại được">
            Quên chép thì đặt mật khẩu tạm mới cho tài khoản này.
          </Alert>
          <Group justify="flex-end">
            <Button onClick={onClose}>Đã chép, đóng</Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

export function ChangeLog({ rows }: { rows: UserChange[] }) {
  if (rows.length === 0) return <Text size="sm">Chưa có lần sửa tài khoản nào trên trang này.</Text>;
  return (
    <TableScroll label="Nhật ký quản lý tài khoản" minWidth={520}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Lúc</Table.Th>
            <Table.Th>Người sửa</Table.Th>
            <Table.Th>Việc</Table.Th>
            <Table.Th>Tài khoản</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={row.id}>
              <Table.Td>{formatDateTime(row.changed_at)}</Table.Td>
              <Table.Td>{row.actor_name}</Table.Td>
              <Table.Td>{ACTION_LABELS[row.action]}</Table.Td>
              <Table.Td>{row.target_name}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}
