// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Đăng nhập" của quản trị org (ADR 0079): các đơn vị của org với cách đăng nhập hiện tại; chọn một đơn vị thì
// đổi được OTP (mọi người hay chỉ người duyệt) và Passkey (cho phép hay không), xem phần tư vấn theo luật
// (loginAdvice.ts) rồi áp dụng qua hộp xác nhận. workflow-api giữ khóa quản trị Keycloak, kiểm quyền và ghi nhật ký;
// trang chỉ gửi lựa chọn. Shell.tsx chỉ đặt trang lên menu cho quản trị org (useOrgAdmin).

import { Alert, Button, Grid, Group, Stack, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useQuery as useGraphql } from "urql";
import { useOrgAdmin } from "./AppsPage";
import { PACKAGES_CONTEXT } from "./apps";
import { AdvicePanel, ChangeLog, ConfirmDialog, PolicyChoice, UnitCard } from "./LoginPolicyParts";
import { advise, changeWarnings } from "./loginAdvice";
import {
  applyLoginPolicy,
  fetchLoginPolicies,
  type LoginPolicies,
  type LoginUnit,
  type Policy,
  PROTECTED_APPS_QUERY,
  type ProtectedAppsData,
} from "./loginPolicy";
import { PageHeader } from "./PageHeader";
import { ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

const QUERY_KEY = ["login-policies"];
const EDITOR_HEADING = "login-policy-editor";

// Trên điện thoại phần đổi nằm dưới mọi thẻ đơn vị; chuyển tiêu điểm tới tiêu đề của nó để người dùng thấy ngay phần vừa
// mở và trình đọc màn hình đọc tên đơn vị. Chờ một nhịp vì phần đổi chỉ được vẽ sau khi chọn.
const focusEditor = () => setTimeout(() => document.getElementById(EDITOR_HEADING)?.focus(), 0);
const same = (a: Policy, b: Policy) => a.otp === b.otp && a.passkey === b.passkey;

type EditorProps = { unit: LoginUnit; data: LoginPolicies; protectedApps: string[]; onApplied: () => void };

/** Phần đổi của đơn vị đang chọn: lựa chọn, tư vấn, nút áp dụng và hộp xác nhận. */
function UnitEditor({ unit, data, protectedApps, onApplied }: EditorProps) {
  const { getToken } = useSession();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Policy>(unit.policy);
  const [confirming, setConfirming] = useState(false);
  const apply = useMutation({
    mutationFn: (confirmSelf: boolean) => applyLoginPolicy(getToken(), unit.tenant, draft, confirmSelf),
    onSuccess: async () => {
      setConfirming(false);
      onApplied();
      await queryClient.invalidateQueries({ queryKey: QUERY_KEY });
    },
  });
  const advice = advise({
    approvers: unit.approvers,
    protectedApps,
    children: unit.children,
    current: unit.policy,
    secureContext: window.isSecureContext,
  });
  const check = changeWarnings(unit, data.me, unit.policy, draft);
  const unchanged = same(draft, unit.policy);
  return (
    <Stack gap="md">
      <Title order={2} size="h4" id={EDITOR_HEADING} tabIndex={-1}>
        {unit.name}
      </Title>
      <PolicyChoice value={draft} onChange={setDraft} disabled={apply.isPending} />
      <AdvicePanel advice={advice} onUse={() => setDraft(advice.recommended)} disabled={apply.isPending} />
      <Group>
        <Button onClick={() => setConfirming(true)} disabled={unchanged || apply.isPending}>
          Áp dụng
        </Button>
        {!unchanged && (
          <Button variant="default" onClick={() => setDraft(unit.policy)} disabled={apply.isPending}>
            Bỏ thay đổi
          </Button>
        )}
      </Group>
      <ConfirmDialog
        unit={confirming ? unit : null}
        after={draft}
        warnings={check.warnings}
        blocked={check.blocked}
        needsSelfConfirm={check.needsSelfConfirm}
        pending={apply.isPending}
        error={apply.error}
        onClose={() => {
          setConfirming(false);
          apply.reset();
        }}
        onApply={(confirmSelf) => apply.mutate(confirmSelf)}
      />
    </Stack>
  );
}

function PolicyBoard({ data, protectedApps }: { data: LoginPolicies; protectedApps: string[] }) {
  const [selected, setSelected] = useState<string | null>(null);
  const [applied, setApplied] = useState<string | null>(null);
  const unit = data.units.find((row) => row.tenant === selected) ?? null;
  const names = new Map(data.units.map((row) => [row.tenant, row.name]));
  return (
    <Stack gap="xl">
      {applied && (
        <Alert color="green" title="Đã áp dụng" role="status">
          Cách đăng nhập mới của {names.get(applied) ?? applied} có hiệu lực từ lần đăng nhập sau của người trong đơn
          vị.
        </Alert>
      )}
      <Grid gap="lg">
        <Grid.Col span={{ base: 12, md: 5 }}>
          <Stack gap="sm">
            {data.units.map((row) => (
              <UnitCard
                key={row.tenant}
                unit={row}
                selected={row.tenant === selected}
                onSelect={() => {
                  setSelected(row.tenant);
                  setApplied(null);
                  focusEditor();
                }}
              />
            ))}
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 7 }}>
          {/* key theo đơn vị và chính sách: đổi đơn vị hay vừa áp dụng xong thì lựa chọn đặt lại theo chính sách mới. */}
          {unit && (
            <UnitEditor
              key={`${unit.tenant}-${unit.policy.otp}-${unit.policy.passkey}`}
              unit={unit}
              data={data}
              protectedApps={protectedApps}
              onApplied={() => setApplied(unit.tenant)}
            />
          )}
        </Grid.Col>
      </Grid>
      <Stack gap="sm">
        <Title order={2} size="h4">
          Nhật ký đổi
        </Title>
        <ChangeLog rows={data.changes} names={names} />
      </Stack>
    </Stack>
  );
}

export function LoginPolicyPage() {
  const orgAdmin = useOrgAdmin();
  const { getToken } = useSession();
  const policies = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => fetchLoginPolicies(getToken()),
    enabled: orgAdmin === true,
  });
  // Người không có vai trò tenant_admin gửi truy vấn với vai trò đó thì Hasura báo lỗi vai trò; không gửi là đủ.
  const [protectedApps] = useGraphql<ProtectedAppsData>({
    query: PROTECTED_APPS_QUERY,
    context: PACKAGES_CONTEXT,
    pause: orgAdmin !== true,
  });
  const header = (
    <PageHeader
      title="Đăng nhập"
      description="Chọn cách đăng nhập cho từng đơn vị: mã OTP cho mọi người hay chỉ người duyệt, có cho đăng nhập bằng Passkey không. Người duyệt luôn nhập OTP."
    />
  );
  if (orgAdmin === undefined) return <Loading what="cách đăng nhập của các đơn vị" />;
  if (orgAdmin === false) {
    return (
      <>
        {header}
        <Alert color="yellow" title="Chỉ quản trị đơn vị gốc mở được trang này">
          Trang này dành cho quản trị của đơn vị gốc (đơn vị trên cùng), vì thay đổi ở đây áp cho đơn vị gốc và mọi đơn
          vị trực thuộc.
        </Alert>
      </>
    );
  }
  if (policies.isPending) return <Loading what="cách đăng nhập của các đơn vị" />;
  if (policies.error) {
    return (
      <>
        {header}
        <ErrorNotice title="Không đọc được cách đăng nhập" error={policies.error} onRetry={() => policies.refetch()} />
      </>
    );
  }
  // Không đọc được gói thì tư vấn bỏ luật về gói và trang báo điều đó; phần còn lại vẫn đúng.
  const names = (protectedApps.data?.platform_apps_by_tenant ?? []).map((row) => row.name);
  return (
    <>
      {header}
      {protectedApps.error && (
        <Alert color="yellow" title="Chưa đọc được danh sách ứng dụng" mb="md">
          Phần tư vấn đang bỏ qua luật về ứng dụng giữ dữ liệu cần bảo vệ; mở lại trang sau ít phút.
        </Alert>
      )}
      <PolicyBoard data={policies.data} protectedApps={names} />
    </>
  );
}
