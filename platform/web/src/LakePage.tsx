// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Kho dữ liệu" (ADR 0095): chọn bảng tổng hợp, phạm vi (đơn vị mình hay các đơn vị con khi có rollup_reader) và
// khoảng ngày, xem biểu đồ cột và bảng; quản trị đơn vị xem thêm dòng gốc đã lưu trữ của đơn vị mình, từng trang, với
// băm từng dòng và nút kiểm tệp. Mọi số đọc từ tệp Parquet qua lake-api, không đụng CSDL nóng; lake-api lọc theo tenant
// trong token. Bảng ở LakeParts.tsx, phần không có React ở lake.ts.

import { Alert, Button, Group, Select, Stack, Text, TextInput, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ChartView } from "./DashboardView";
import { formatDateTime } from "./format";
import { AggregateTable, ArchiveTable, FileList } from "./LakeParts";
import {
  ARCHIVE_PAGE_SIZE,
  type Catalog,
  chartOf,
  chartRows,
  defaultRange,
  fetchAggregate,
  fetchArchive,
  fetchCatalog,
  fetchSources,
  type Scope,
  sourceLabel,
} from "./lake";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

function Aggregates({ catalog }: { catalog: Catalog }) {
  const { getToken } = useSession();
  const [name, setName] = useState(catalog.aggregates[0]?.name ?? "");
  const [scope, setScope] = useState<Scope>("own");
  const [range, setRange] = useState(defaultRange);
  const info = catalog.aggregates.find((aggregate) => aggregate.name === name);
  const found = useQuery({
    queryKey: ["lake", name, scope, range.from, range.to],
    queryFn: () => fetchAggregate(getToken(), name, scope, range.from, range.to),
    enabled: info !== undefined && range.from <= range.to,
  });
  if (!info) return <Empty title="Chưa có bảng tổng hợp nào đọc được" />;
  const title = `${info.label}${scope === "children" ? " của các đơn vị con" : ""}`;
  return (
    <Stack gap="sm">
      <Group align="flex-end" gap="sm">
        <Select
          label="Bảng tổng hợp"
          data={catalog.aggregates.map((aggregate) => ({ value: aggregate.name, label: aggregate.label }))}
          value={name}
          onChange={(next) => next && setName(next)}
          allowDeselect={false}
        />
        {catalog.children.length > 0 && (
          <Select
            label="Phạm vi"
            data={[
              { value: "own", label: "Đơn vị mình" },
              { value: "children", label: "Các đơn vị con" },
            ]}
            value={scope}
            onChange={(next) => next && setScope(next as Scope)}
            allowDeselect={false}
          />
        )}
        <TextInput
          type="date"
          label="Từ ngày"
          value={range.from}
          onChange={(event) => event.currentTarget.value && setRange({ ...range, from: event.currentTarget.value })}
        />
        <TextInput
          type="date"
          label="Đến ngày"
          value={range.to}
          onChange={(event) => event.currentTarget.value && setRange({ ...range, to: event.currentTarget.value })}
        />
      </Group>
      {range.from > range.to && <Alert color="yellow">"Từ ngày" phải trước hay bằng "Đến ngày".</Alert>}
      {found.isLoading && <Loading what="bảng tổng hợp" />}
      {found.error && <ErrorNotice title="Không đọc được bảng tổng hợp" error={found.error} />}
      {found.data && found.data.rows.length === 0 && (
        <Empty
          title="Chưa có số trong khoảng này"
          hint="Bảng tổng hợp được dựng mỗi đêm sau lần chạy kho lạnh; số của hôm nay có sau lần dựng tới."
        />
      )}
      {found.data && found.data.rows.length > 0 && (
        <>
          {found.data.truncated && (
            <Alert color="yellow">Chỉ hiện 5.000 dòng đầu; thu hẹp khoảng ngày để xem đủ.</Alert>
          )}
          <Title order={3} size="h4">
            {title}
          </Title>
          <ChartView chart={chartOf(info, scope)} rows={chartRows(found.data.rows, info.period, scope)} title={title} />
          <AggregateTable info={info} rows={found.data.rows} withUnit={scope === "children"} />
          <Text size="sm" c="gray.7">
            Dựng lúc {found.data.files.map((file) => `${formatDateTime(file.built_at)} (${file.tenant})`).join(", ")},
            từ dữ liệu trong kho lạnh và cơ sở dữ liệu tới lần dựng đó.
          </Text>
        </>
      )}
    </Stack>
  );
}

function Archive() {
  const { getToken } = useSession();
  const [source, setSource] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const sources = useQuery({ queryKey: ["lake-sources"], queryFn: () => fetchSources(getToken()) });
  const chosen = source ?? sources.data?.[0]?.source ?? null;
  const rows = useQuery({
    queryKey: ["lake-archive", chosen, page],
    queryFn: () => fetchArchive(getToken(), chosen ?? "", page),
    enabled: chosen !== null,
  });
  if (sources.error) return <ErrorNotice title="Không đọc được danh sách nguồn" error={sources.error} />;
  if (!sources.data) return <Loading what="danh sách nguồn" />;
  return (
    <Stack gap="sm">
      <Select
        label="Nguồn"
        data={sources.data.map((item) => ({ value: item.source, label: sourceLabel(item.source) }))}
        value={chosen}
        onChange={(next) => {
          setSource(next);
          setPage(1);
        }}
        allowDeselect={false}
        maw={420}
      />
      {rows.isLoading && <Loading what="dòng đã lưu trữ" />}
      {rows.error && <ErrorNotice title="Không đọc được dòng đã lưu trữ" error={rows.error} />}
      {rows.data && rows.data.rows.length === 0 && (
        <Empty title="Nguồn này chưa có dòng nào của đơn vị trong kho lạnh" />
      )}
      {rows.data && rows.data.rows.length > 0 && (
        <>
          <Text size="sm" c="gray.7">
            Trang {page}, tối đa {ARCHIVE_PAGE_SIZE} dòng, mới nhất trước. Chỉ đọc: kho lạnh không có đường sửa hay xóa;
            "Tính lại băm" so băm của từng dòng với nội dung trong tệp.
          </Text>
          <ArchiveTable rows={rows.data.rows} />
          <Group>
            <Button variant="default" disabled={page === 1} onClick={() => setPage(page - 1)}>
              Trang trước
            </Button>
            <Button variant="default" disabled={!rows.data.more} onClick={() => setPage(page + 1)}>
              Trang sau
            </Button>
          </Group>
          <Title order={3} size="h4">
            Tệp của nguồn
          </Title>
          <FileList files={rows.data.files} />
        </>
      )}
    </Stack>
  );
}

export function LakePage() {
  const { getToken } = useSession();
  const catalog = useQuery({ queryKey: ["lake-catalog"], queryFn: () => fetchCatalog(getToken()) });
  return (
    <Stack gap="xl">
      <PageHeader
        title="Kho dữ liệu"
        description="Số tổng hợp theo ngày, theo tháng dựng từ kho lạnh và cơ sở dữ liệu, kể cả tháng đã chuyển sang kho lạnh. Đọc từ tệp đã lưu trữ, không đụng cơ sở dữ liệu đang chạy."
      />
      {catalog.error && <ErrorNotice title="Không đọc được kho dữ liệu" error={catalog.error} />}
      {!catalog.data && !catalog.error && <Loading what="kho dữ liệu" />}
      {catalog.data && (
        <>
          <Stack gap="sm">
            <Title order={2} size="h3">
              Bảng tổng hợp
            </Title>
            <Aggregates catalog={catalog.data} />
          </Stack>
          {catalog.data.archive && (
            <Stack gap="sm">
              <Title order={2} size="h3">
                Dữ liệu gốc đã lưu trữ
              </Title>
              <Archive />
            </Stack>
          )}
        </>
      )}
    </Stack>
  );
}
