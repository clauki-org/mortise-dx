// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Giám sát trợ lý" của quản trị đơn vị (ADR 0091): số lượt hỏi văn bản, hỏi dữ liệu và soạn bản nháp của đơn vị
// mình theo ngày và theo kết quả, rồi danh sách các lượt lọc theo loại, kết quả, khoảng ngày. Không có câu hỏi hay câu
// trả lời. Hasura chỉ trả dòng của đơn vị trong token; Shell.tsx chỉ đặt trang lên menu cho tenant_admin; ô số và bảng
// ở AssistantRunsParts.tsx.

import { Alert, Group, Pagination, Select, Stack, Text, TextInput, Title } from "@mantine/core";
import { useMemo, useState } from "react";
import { useQuery as useGraphql } from "urql";
import { Days, Runs, Totals } from "./AssistantRunsParts";
import {
  dailyCounts,
  dailyQuery,
  dailyVariables,
  daysOf,
  defaultFilter,
  isTruncated,
  KIND_LABEL,
  KINDS,
  type Kind,
  MAX_DAYS,
  OUTCOME_LABEL,
  OUTCOMES,
  type Outcome,
  RUNS_CONTEXT,
  RUNS_PAGE_SIZE,
  RUNS_QUERY,
  type RunFilter,
  type RunsData,
  runsWhere,
} from "./assistantRuns";
import { formatNumber } from "./format";
import { isTenantAdmin } from "./menu";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

function Filters({ value, onChange }: { value: RunFilter; onChange: (next: RunFilter) => void }) {
  return (
    <Group align="flex-end" gap="sm">
      <Select
        label="Loại trợ lý"
        placeholder="Mọi loại"
        data={KINDS.map((kind) => ({ value: kind, label: KIND_LABEL[kind] }))}
        value={value.kind}
        onChange={(kind) => onChange({ ...value, kind: kind as Kind | null })}
        clearable
      />
      <Select
        label="Kết quả"
        placeholder="Mọi kết quả"
        data={OUTCOMES.map((outcome) => ({ value: outcome, label: OUTCOME_LABEL[outcome] }))}
        value={value.outcome}
        onChange={(outcome) => onChange({ ...value, outcome: outcome as Outcome | null })}
        clearable
      />
      <TextInput
        type="date"
        label="Từ ngày"
        value={value.from}
        onChange={(event) => event.currentTarget.value && onChange({ ...value, from: event.currentTarget.value })}
      />
      <TextInput
        type="date"
        label="Đến ngày"
        value={value.to}
        onChange={(event) => event.currentTarget.value && onChange({ ...value, to: event.currentTarget.value })}
      />
    </Group>
  );
}

function Daily({ filter }: { filter: RunFilter }) {
  const days = useMemo(() => daysOf(filter), [filter]);
  const [counted] = useGraphql<Record<string, { aggregate: { count: number } }>>({
    query: dailyQuery(days),
    variables: dailyVariables(filter, days),
    context: RUNS_CONTEXT,
    pause: days.length === 0,
  });
  if (days.length === 0) return <Alert color="yellow">"Từ ngày" phải trước hay bằng "Đến ngày".</Alert>;
  if (counted.error) return <ErrorNotice title="Không đếm được lượt hỏi" error={counted.error} />;
  if (!counted.data) return <Loading what="số lượt" />;
  const rows = dailyCounts(days, counted.data);
  return (
    <Stack gap="sm">
      {isTruncated(filter, days) && (
        <Text size="sm" c="gray.7">
          Ô số và bảng theo ngày chỉ tính {MAX_DAYS} ngày cuối của khoảng lọc; danh sách bên dưới tính cả khoảng.
        </Text>
      )}
      <Totals rows={rows} />
      <Days rows={rows} />
    </Stack>
  );
}

function List({ filter }: { filter: RunFilter }) {
  const [page, setPage] = useState(1);
  const [found] = useGraphql<RunsData>({
    query: RUNS_QUERY,
    variables: { where: runsWhere(filter), limit: RUNS_PAGE_SIZE, offset: (page - 1) * RUNS_PAGE_SIZE },
    context: RUNS_CONTEXT,
  });
  const total = found.data?.platform_assistant_runs_aggregate.aggregate.count ?? 0;
  const rows = found.data?.platform_assistant_runs ?? [];
  return (
    <Stack gap="sm">
      {found.fetching && !found.data && <Loading what="các lượt hỏi" />}
      {found.error && <ErrorNotice title="Không đọc được các lượt hỏi" error={found.error} />}
      {found.data && rows.length === 0 && <Empty title="Không có lượt nào khớp bộ lọc" />}
      {rows.length > 0 && (
        <>
          <Text size="sm" c="gray.7">
            {formatNumber(total)} lượt, mới nhất trước
          </Text>
          <Runs rows={rows} />
          {total > RUNS_PAGE_SIZE && (
            <Pagination
              total={Math.ceil(total / RUNS_PAGE_SIZE)}
              value={page}
              onChange={setPage}
              aria-label="Trang của các lượt hỏi"
            />
          )}
        </>
      )}
    </Stack>
  );
}

export function AssistantRunsPage() {
  const { getToken } = useSession();
  const [filter, setFilter] = useState(() => defaultFilter());
  const header = (
    <PageHeader
      title="Giám sát trợ lý"
      description="Số lượt hỏi văn bản, hỏi dữ liệu và soạn ứng dụng của đơn vị: trả lời, từ chối hay lỗi, vì lý do gì, mô hình nào, mất bao lâu. Trang không lưu và không hiện câu hỏi hay câu trả lời."
    />
  );
  if (!isTenantAdmin(getToken())) {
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
      <Filters value={filter} onChange={setFilter} />
      <Stack gap="sm">
        <Title order={2} size="h3">
          Theo ngày
        </Title>
        <Daily filter={filter} />
      </Stack>
      <Stack gap="sm">
        <Title order={2} size="h3">
          Các lượt
        </Title>
        {/* Đổi bộ lọc thì về trang đầu của danh sách. */}
        <List key={JSON.stringify(filter)} filter={filter} />
      </Stack>
    </Stack>
  );
}
