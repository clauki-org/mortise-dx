// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Phân cấp thẩm quyền" (ADR 0086): quản trị tenant cha chọn một đơn vị con, xem từng bước đọc bảng phân cấp với
// vai trò hiện tại và mặc định của gói, đổi vai trò trong danh sách gói cho chọn hay "Về mặc định", lưu qua hộp xác
// nhận (phần vẽ ở AuthoritiesParts.tsx). Ghi thẳng core.step_authorities qua Hasura (authorities.ts); CSDL kiểm vai trò và ghi nhật ký. Shell.tsx chỉ
// đặt trang lên menu cho người Hasura trả ít nhất một dòng (useAuthorityEditor).

import { Alert, Select, Stack } from "@mantine/core";
import { useMemo, useState } from "react";
import { useMutation, useQuery } from "urql";
import { ConfirmSave, StepCard } from "./AuthoritiesParts";
import {
  AUTHORITIES_QUERY,
  AUTHORITY_CONTEXT,
  AUTHORITY_PROBE,
  type AuthoritiesData,
  type AuthorityRow,
  appText,
  type Change,
  canEditAuthorities,
  type ProbeData,
  refusalOf,
  roleLabel,
  SET_AUTHORITY,
  stepsOf,
  unitsOf,
} from "./authorities";
import { appNames, MENU_QUERY, type MenuData, rolesOf } from "./menu";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

/** Người đăng nhập có sửa được bảng của tenant con nào không; undefined khi chưa đọc xong. */
export function useAuthorityEditor(): boolean | undefined {
  const { getToken } = useSession();
  const admin = rolesOf(getToken()).includes("tenant_admin");
  // Người không có vai trò tenant_admin gửi truy vấn với vai trò đó thì Hasura báo lỗi vai trò; không gửi là đủ.
  const [{ data, error }] = useQuery<ProbeData>({ query: AUTHORITY_PROBE, context: AUTHORITY_CONTEXT, pause: !admin });
  if (!admin || error) return false;
  if (!data) return undefined;
  return canEditAuthorities(rolesOf(getToken()), data);
}

function Board({ rows }: { rows: AuthorityRow[] }) {
  const units = unitsOf(rows);
  const [tenant, setTenant] = useState<string | null>(units[0]?.tenant ?? null);
  const [change, setChange] = useState<Change | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [{ fetching }, save] = useMutation(SET_AUTHORITY);
  const unit = units.find((candidate) => candidate.tenant === tenant);
  const steps = tenant ? stepsOf(rows, tenant) : [];
  const stepTitle = (row: AuthorityRow) => row.title ?? row.step;
  // Tên ứng dụng lấy từ menu; đọc lỗi thì khung bước hiện mã gói, bảng vẫn sửa được.
  const [menu] = useQuery<MenuData>({ query: MENU_QUERY });
  const names = useMemo(() => appNames(menu.data?.platform_menu_items ?? []), [menu.data]);

  const close = () => {
    setChange(null);
    setRefusal(null);
  };
  const submit = async () => {
    if (!change) return;
    const { row } = change;
    const result = await save(
      {
        tenant: row.tenant_id,
        process: row.process,
        step: row.step,
        rule: row.rule,
        role: change.role,
        above: change.above,
      },
      AUTHORITY_CONTEXT,
    );
    // Không lỗi mà không có dòng trả về: Hasura không thấy dòng, tức quyền đã đổi từ lúc đọc.
    if (result.error || !result.data?.update_core_step_authorities_by_pk) {
      setRefusal(refusalOf(result.error) ?? "Không còn quyền sửa dòng này; tải lại trang.");
      return;
    }
    setSaved(
      `Hồ sơ của ${unit?.name ?? row.tenant_id} lập từ bây giờ theo dòng mới: ${roleLabel(change.role, row.scope)}.`,
    );
    close();
  };

  return (
    <Stack gap="lg">
      <Select
        label="Đơn vị"
        data={units.map((candidate) => ({ value: candidate.tenant, label: candidate.name }))}
        value={tenant}
        onChange={(value) => {
          setTenant(value);
          setSaved(null);
        }}
        allowDeselect={false}
        maw={420}
      />
      {saved && (
        <Alert color="green" title="Đã lưu" role="status">
          {saved}
        </Alert>
      )}
      {steps.map((step) => (
        <StepCard key={step.key} step={step} app={appText(step.app, names)} busy={fetching} onChange={setChange} />
      ))}
      <ConfirmSave
        change={change}
        unit={unit?.name ?? ""}
        step={change ? stepTitle(change.row) : ""}
        pending={fetching}
        refusal={refusal}
        onClose={close}
        onSave={submit}
      />
    </Stack>
  );
}

export function AuthoritiesPage() {
  const editor = useAuthorityEditor();
  const [{ data, error }] = useQuery<AuthoritiesData>({
    query: AUTHORITIES_QUERY,
    context: AUTHORITY_CONTEXT,
    pause: editor !== true,
  });
  const header = (
    <PageHeader
      title="Phân cấp thẩm quyền"
      description="Chọn vai trò nhận từng bước của hồ sơ ở các đơn vị con, trong các vai trò ứng dụng cho chọn. Hồ sơ đã lập giữ vai trò cũ; hồ sơ lập sau khi lưu theo vai trò mới."
    />
  );
  if (editor === undefined) return <Loading what="bảng phân cấp" />;
  if (editor === false) {
    return (
      <>
        {header}
        <Alert color="yellow" title="Chỉ quản trị đơn vị cha mở được trang này">
          Trang này dành cho quản trị của đơn vị có đơn vị con, khi ứng dụng đã cài có bước đọc bảng phân cấp.
        </Alert>
      </>
    );
  }
  if (!data && !error) return <Loading what="bảng phân cấp" />;
  if (error) {
    return (
      <>
        {header}
        <ErrorNotice title="Không đọc được bảng phân cấp" error={error} />
      </>
    );
  }
  const rows = data?.core_step_authorities ?? [];
  return (
    <>
      {header}
      {rows.length === 0 ? <Empty title="Chưa có bước nào đọc bảng phân cấp" /> : <Board rows={rows} />}
    </>
  );
}
