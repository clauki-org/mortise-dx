// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Nhật ký thay đổi" của quản trị đơn vị (ADR 0089): các dòng nhật ký của đơn vị mình, lọc theo bảng, thời gian,
// người sửa; mỗi dòng mở ra các trường trước và sau. Nút "Kiểm chuỗi băm" hỏi workflow-api, nơi chạy cùng hàm với
// `make audit-verify`. Hasura chỉ trả dòng của đơn vị trong token; Shell.tsx chỉ đặt trang lên menu cho tenant_admin;
// nút kiểm và bảng dòng ở AuditParts.tsx.

import { Alert, Group, Pagination, Select, Stack, Text, TextInput } from "@mantine/core";
import { useState } from "react";
import { useQuery as useGraphql } from "urql";
import { Entries, VerifyChain } from "./AuditParts";
import {
  AUDIT_CHOICES_QUERY,
  AUDIT_CONTEXT,
  AUDIT_PAGE_SIZE,
  AUDIT_QUERY,
  type AuditChoicesData,
  type AuditData,
  type AuditFilter,
  auditWhere,
  canReadAudit,
} from "./audit";
import { formatNumber } from "./format";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

const NO_FILTER: AuditFilter = { table: null, actor: null, from: null, to: null };

function Filters({ value, onChange }: { value: AuditFilter; onChange: (next: AuditFilter) => void }) {
  const [choices] = useGraphql<AuditChoicesData>({ query: AUDIT_CHOICES_QUERY, context: AUDIT_CONTEXT });
  const { user } = useSession();
  const actors = (choices.data?.actors ?? []).map(({ actor }) => ({
    value: actor,
    label: actor === user.profile.sub ? `${actor} (bạn)` : actor,
  }));
  return (
    <Group align="flex-end" gap="sm">
      <Select
        label="Bảng"
        placeholder="Mọi bảng"
        data={(choices.data?.tables ?? []).map((row) => row.table_name)}
        value={value.table}
        onChange={(table) => onChange({ ...value, table })}
        clearable
        searchable
      />
      <Select
        label="Người sửa"
        placeholder="Mọi người"
        data={actors}
        value={value.actor}
        onChange={(actor) => onChange({ ...value, actor })}
        clearable
        searchable
      />
      <TextInput
        type="date"
        label="Từ ngày"
        value={value.from ?? ""}
        onChange={(event) => onChange({ ...value, from: event.currentTarget.value || null })}
      />
      <TextInput
        type="date"
        label="Đến ngày"
        value={value.to ?? ""}
        onChange={(event) => onChange({ ...value, to: event.currentTarget.value || null })}
      />
    </Group>
  );
}

function Log() {
  const [filter, setFilter] = useState(NO_FILTER);
  const [page, setPage] = useState(1);
  const [found] = useGraphql<AuditData>({
    query: AUDIT_QUERY,
    variables: { where: auditWhere(filter), limit: AUDIT_PAGE_SIZE, offset: (page - 1) * AUDIT_PAGE_SIZE },
    context: AUDIT_CONTEXT,
  });
  const total = found.data?.core_audit_entries_aggregate.aggregate.count ?? 0;
  const rows = found.data?.core_audit_entries ?? [];
  return (
    <Stack gap="md">
      <Filters
        value={filter}
        onChange={(next) => {
          setFilter(next);
          setPage(1);
        }}
      />
      {found.fetching && !found.data && <Loading what="nhật ký" />}
      {found.error && <ErrorNotice title="Không đọc được nhật ký" error={found.error} />}
      {found.data && rows.length === 0 && <Empty title="Không có dòng nào khớp bộ lọc" />}
      {rows.length > 0 && (
        <>
          <Text size="sm" c="gray.7">
            {formatNumber(total)} dòng, mới nhất trước
          </Text>
          <Entries rows={rows} />
          {total > AUDIT_PAGE_SIZE && (
            <Pagination
              total={Math.ceil(total / AUDIT_PAGE_SIZE)}
              value={page}
              onChange={setPage}
              aria-label="Trang của nhật ký"
            />
          )}
        </>
      )}
    </Stack>
  );
}

export function AuditPage() {
  const { getToken } = useSession();
  const header = (
    <PageHeader
      title="Nhật ký thay đổi"
      description="Ai sửa dòng nào của đơn vị, lúc nào, từ giá trị gì thành giá trị gì. Mỗi dòng nối băm với dòng trước, nên sửa lén một dòng thì lần kiểm sau chỉ ra."
    />
  );
  if (!canReadAudit(getToken())) {
    return (
      <>
        {header}
        <Alert color="yellow" title="Chỉ quản trị đơn vị mở được trang này">
          Trang này dành cho tài khoản có vai trò quản trị đơn vị.
        </Alert>
      </>
    );
  }
  return (
    <Stack gap="xl">
      {header}
      <VerifyChain />
      <Log />
    </Stack>
  );
}
