// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Người dùng" của quản trị đơn vị (ADR 0097): danh sách tài khoản của đơn vị có tìm, lọc theo vai trò và trạng
// thái, phân trang; tạo tài khoản (mật khẩu tạm hiện một lần), đổi vai trò, khóa, mở khóa, đặt mật khẩu tạm; nhật ký
// các lần sửa. workflow-api giữ khóa quản trị Keycloak, kiểm quyền và ghi nhật ký; trang chỉ gửi lựa chọn. Shell.tsx chỉ
// đặt trang lên menu cho người có vai trò tenant_admin.

import { Alert, Button, Group, Pagination, Select, Stack, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useQuery as useGraphql } from "urql";
import { isTenantAdmin } from "./menu";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";
import {
  ChangeLog,
  ConfirmDialog,
  CreateDialog,
  PasswordDialog,
  RolesDialog,
  type RowAction,
  UserTable,
} from "./UsersParts";
import {
  createUser,
  fetchUsers,
  type NewUser,
  ROLE_LABELS,
  resetPassword,
  setEnabled,
  setRoles,
  type TemporaryPassword,
  USER_CHANGES_QUERY,
  USER_LOG_CONTEXT,
  USERS_PAGE_SIZE,
  type UserChangesData,
  type UserFilter,
  type UserRow,
} from "./users";

const KEY = ["users"];
const ROLE_OPTIONS = [
  { value: "", label: "Mọi vai trò" },
  ...Object.entries(ROLE_LABELS).map(([value, label]) => ({ value, label })),
];
const STATUS_OPTIONS = [
  { value: "", label: "Mọi trạng thái" },
  { value: "true", label: "Đang mở" },
  { value: "false", label: "Đã khóa" },
];

type Pending = { row: UserRow; action: Exclude<RowAction, "roles"> };

function Board() {
  const { getToken } = useSession();
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<UserFilter>({ q: "", role: "", enabled: "", page: 1 });
  // Gửi khi ngừng gõ 300 ms: useDeferredValue chỉ hoãn vẽ, vẫn gửi một yêu cầu cho mỗi phím.
  const [deferred] = useDebouncedValue(filter, 300);
  const list = useQuery({ queryKey: [...KEY, deferred], queryFn: () => fetchUsers(getToken(), deferred) });
  const [log, refetchLog] = useGraphql<UserChangesData>({ query: USER_CHANGES_QUERY, context: USER_LOG_CONTEXT });
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<UserRow | null>(null);
  const [confirming, setConfirming] = useState<Pending | null>(null);
  const [password, setPassword] = useState<TemporaryPassword | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const refresh = async (message: string) => {
    setDone(message);
    refetchLog({ requestPolicy: "network-only" });
    await queryClient.invalidateQueries({ queryKey: KEY });
  };
  const create = useMutation({
    mutationFn: (user: NewUser) => createUser(getToken(), user),
    onSuccess: async (result) => {
      setCreating(false);
      setPassword(result);
      await refresh(`Đã tạo tài khoản ${result.user.username}.`);
    },
  });
  const saveRoles = useMutation({
    mutationFn: ({ row, roles, otp }: { row: UserRow; roles: string[]; otp: boolean }) =>
      setRoles(getToken(), row.sub, roles, otp),
    onSuccess: async (row) => {
      setEditing(null);
      await refresh(`Đã lưu vai trò của ${row.username}.`);
    },
  });
  const act = useMutation({
    mutationFn: async ({ row, action }: Pending): Promise<TemporaryPassword | null> => {
      if (action === "reset") return resetPassword(getToken(), row.sub);
      await setEnabled(getToken(), row.sub, action === "unlock");
      return null;
    },
    onSuccess: async (result, { row, action }) => {
      setConfirming(null);
      if (result) setPassword(result);
      const verb = { lock: "Đã khóa", unlock: "Đã mở khóa", reset: "Đã đặt mật khẩu tạm cho" }[action];
      await refresh(`${verb} ${row.username}.`);
    },
  });

  const update = (next: Partial<UserFilter>) => setFilter((current) => ({ ...current, page: 1, ...next }));
  const data = list.data;
  return (
    <Stack gap="lg">
      {done && (
        <Alert color="green" title="Đã lưu" role="status" withCloseButton onClose={() => setDone(null)}>
          {done}
        </Alert>
      )}
      <Group align="flex-end" gap="sm">
        <TextInput
          label="Tìm"
          placeholder="Tên đăng nhập hay tên hiển thị"
          value={filter.q}
          onChange={(event) => update({ q: event.currentTarget.value })}
        />
        <Select
          label="Vai trò"
          data={ROLE_OPTIONS}
          value={filter.role}
          onChange={(v) => update({ role: v ?? "" })}
          allowDeselect={false}
        />
        <Select
          label="Trạng thái"
          data={STATUS_OPTIONS}
          value={filter.enabled}
          onChange={(v) => update({ enabled: (v ?? "") as UserFilter["enabled"] })}
          allowDeselect={false}
        />
        <Button onClick={() => setCreating(true)} disabled={!data}>
          Tạo tài khoản
        </Button>
      </Group>
      {list.isPending && <Loading what="danh sách tài khoản" />}
      {list.error && (
        <ErrorNotice title="Không đọc được danh sách tài khoản" error={list.error} onRetry={() => list.refetch()} />
      )}
      {data && data.users.length === 0 && (
        <Empty
          title="Không có tài khoản nào khớp"
          hint="Đổi bộ lọc. Danh sách trống hẳn thì báo bộ phận kỹ thuật đồng bộ lại tài khoản."
        />
      )}
      {data && data.users.length > 0 && (
        <Stack gap="sm">
          <Text size="sm">{data.total} tài khoản</Text>
          <UserTable
            rows={data.users}
            me={data.me}
            onAction={(row, action) => (action === "roles" ? setEditing(row) : setConfirming({ row, action }))}
          />
          {data.total > USERS_PAGE_SIZE && (
            <Pagination
              total={Math.ceil(data.total / USERS_PAGE_SIZE)}
              value={filter.page}
              onChange={(page) => setFilter((current) => ({ ...current, page }))}
              getControlProps={(control) => ({ "aria-label": control === "next" ? "Trang sau" : "Trang trước" })}
            />
          )}
        </Stack>
      )}
      <Stack gap="sm">
        <Title order={2} size="h4">
          Nhật ký
        </Title>
        {log.error ? (
          <ErrorNotice title="Không đọc được nhật ký" error={log.error} />
        ) : (
          <ChangeLog rows={log.data?.core_user_admin_changes ?? []} />
        )}
      </Stack>
      {/* key: mở lại hộp thì ô nhập bắt đầu trống, lỗi của lần trước không còn. */}
      {creating && (
        <CreateDialog
          key="create"
          opened
          assignable={data?.assignable ?? []}
          pending={create.isPending}
          error={create.error}
          onClose={() => {
            setCreating(false);
            create.reset();
          }}
          onCreate={(user) => create.mutate(user)}
        />
      )}
      {editing && (
        <RolesDialog
          key={editing.sub}
          row={editing}
          assignable={data?.assignable ?? []}
          pending={saveRoles.isPending}
          error={saveRoles.error}
          onClose={() => {
            setEditing(null);
            saveRoles.reset();
          }}
          onSave={(roles, otp) => saveRoles.mutate({ row: editing, roles, otp })}
        />
      )}
      <ConfirmDialog
        target={confirming}
        pending={act.isPending}
        error={act.error}
        onClose={() => {
          setConfirming(null);
          act.reset();
        }}
        onConfirm={() => confirming && act.mutate(confirming)}
      />
      <PasswordDialog result={password} onClose={() => setPassword(null)} />
    </Stack>
  );
}

export function UsersPage() {
  const { getToken } = useSession();
  const header = (
    <PageHeader
      title="Người dùng"
      description="Tài khoản của đơn vị bạn: tạo tài khoản, gán vai trò, khóa khi người dùng nghỉ, đặt mật khẩu tạm khi họ quên."
    />
  );
  if (!isTenantAdmin(getToken())) {
    return (
      <>
        {header}
        <Alert color="yellow" title="Chỉ quản trị đơn vị mở được trang này">
          Báo quản trị đơn vị của bạn để tạo hay sửa tài khoản.
        </Alert>
      </>
    );
  }
  return (
    <>
      {header}
      <Board />
    </>
  );
}
