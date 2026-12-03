// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Nhật ký thay đổi" của quản trị đơn vị (ADR 0089): các dòng nhật ký của đơn vị mình, lọc theo bảng, thời gian,
// người sửa; mỗi dòng mở ra các trường trước và sau. Tên bảng, khóa dòng và người sửa hiện bằng chữ cho người đọc
// (auditNames.ts), tên gốc nằm ở chú thích khi rê chuột. Nút "Kiểm chuỗi băm" hỏi workflow-api, nơi chạy cùng hàm với
// `make audit-verify`. Hasura chỉ trả dòng của đơn vị trong token; Shell.tsx chỉ đặt trang lên menu cho tenant_admin;
// nút kiểm và bảng dòng ở AuditParts.tsx.

import { Alert, Group, Pagination, Select, Stack, Text, TextInput } from "@mantine/core";
import { useMemo, useState } from "react";
import { useQuery as useGraphql } from "urql";
import { EntryCards } from "./AuditCards";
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
import { actorLabel, type TableNames, tableLabel, tableNames } from "./auditNames";
import type { Directory } from "./directory";
import { formatNumber } from "./format";
import { MENU_QUERY, type MenuData } from "./menu";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";
import { useDirectory } from "./useDirectory";
import { useNarrow } from "./useNarrow";

const NO_FILTER: AuditFilter = { table: null, actor: null, from: null, to: null };

type Names = { names: TableNames; directory: Directory };

type FiltersProps = Names & { value: AuditFilter; onChange: (next: AuditFilter) => void };

function Filters({ value, onChange, names, directory }: FiltersProps) {
  const [choices] = useGraphql<AuditChoicesData>({ query: AUDIT_CHOICES_QUERY, context: AUDIT_CONTEXT });
  const { user } = useSession();
  const actors = (choices.data?.actors ?? []).map(({ actor }) => {
    const label = actorLabel(directory, actor, null);
    return { value: actor, label: actor === user.profile.sub ? `${label} (bạn)` : label };
  });
  // Hai bảng khác nhau có thể cùng nhãn (bảng gốc và view của cùng danh mục): giữ tên gốc để Select không trùng nhãn.
  const tables = (choices.data?.tables ?? []).map(({ table_name }) => ({
    value: table_name,
    label: tableLabel(names, table_name),
  }));
  const labels = tables.map((table) => table.label);
  return (
    <Group align="flex-end" gap="sm">
      <Select
        label="Mục"
        placeholder="Mọi mục"
        data={tables.map((table) =>
          labels.indexOf(table.label) === labels.lastIndexOf(table.label)
            ? table
            : { ...table, label: `${table.label}, ${table.value}` },
        )}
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

function Log({ names, directory }: Names) {
  const [filter, setFilter] = useState(NO_FILTER);
  const [page, setPage] = useState(1);
  const [found] = useGraphql<AuditData>({
    query: AUDIT_QUERY,
    variables: { where: auditWhere(filter), limit: AUDIT_PAGE_SIZE, offset: (page - 1) * AUDIT_PAGE_SIZE },
    context: AUDIT_CONTEXT,
  });
  const total = found.data?.core_audit_entries_aggregate.aggregate.count ?? 0;
  const rows = found.data?.core_audit_entries ?? [];
  const narrow = useNarrow();
  const pages = total > AUDIT_PAGE_SIZE && (
    <Pagination
      total={Math.ceil(total / AUDIT_PAGE_SIZE)}
      value={page}
      onChange={setPage}
      aria-label="Trang của nhật ký"
    />
  );
  return (
    <Stack gap="md">
      <Filters
        names={names}
        directory={directory}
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
          {/* Điện thoại: thẻ gọn, và phân trang cả ở trên để không phải cuộn qua mọi dòng mới tới trang sau. */}
          {narrow && pages}
          {narrow ? (
            <EntryCards rows={rows} names={names} directory={directory} />
          ) : (
            <Entries rows={rows} names={names} directory={directory} />
          )}
          {pages}
        </>
      )}
    </Stack>
  );
}

export function AuditPage() {
  const { getToken } = useSession();
  // Nhãn của bảng lấy từ danh mục trên menu; đọc lỗi thì nhật ký vẫn hiện, chỉ với tên bảng gốc.
  const [menu] = useGraphql<MenuData>({ query: MENU_QUERY });
  const names = useMemo(() => tableNames(menu.data?.platform_menu_items ?? []), [menu.data]);
  const directory = useDirectory();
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
      <Log names={names} directory={directory} />
    </Stack>
  );
}
