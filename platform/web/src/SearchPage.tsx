// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang kết quả tìm chung (ADR 0093), địa chỉ /search?q=<chữ>: một nhóm cho mỗi danh mục có `global_search` mà người
// xem thấy trên menu, mỗi dòng là liên kết tới màn hình chi tiết. Mỗi nhóm gửi một truy vấn riêng: một gói lỗi (ví dụ
// cài từ bản cũ, chưa đăng ký hàm tìm) chỉ làm nhóm đó báo lỗi, các nhóm khác vẫn hiện. Sau các danh mục là nhóm
// "Hồ sơ" (SearchCases.tsx, qua workflow-api) và nhóm "Văn bản" (SearchFiles.tsx, tên tệp và chữ nhận dạng).

import { Anchor, Paper, Stack, Text, Title } from "@mantine/core";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "urql";
import { fieldValue, type Row } from "./catalog";
import { recordPath } from "./menu";
import { usePackageMenu } from "./PackagePage";
import { PageHeader } from "./PageHeader";
import { SearchBox } from "./SearchBox";
import { SearchCases } from "./SearchCases";
import { SearchFiles } from "./SearchFiles";
import { ErrorNotice, Loading } from "./States";
import { MIN_QUERY_LENGTH, SEARCH_LIMIT, type SearchSource, searchable, searchQuery, searchSources } from "./search";
import { caseEntries } from "./searchCases";
import { filePlaces } from "./searchFiles";

const text = (value: unknown) => (value === null || value === undefined ? "" : String(value));

function SearchGroup({ source, query }: { source: SearchSource; query: string }) {
  const [{ data, fetching, error }] = useQuery<{ rows: Row[] }>({
    query: searchQuery(source),
    variables: { q: query, limit: SEARCH_LIMIT },
    // Bộ đệm của urql không tự làm mới kết quả rỗng khi bảng có dòng mới, nên tìm lại cùng chữ sẽ vẫn rỗng tới khi tải
    // lại trang. Hiện bản đệm ngay rồi hỏi lại Hasura.
    requestPolicy: "cache-and-network",
  });
  const rows = data?.rows ?? [];
  // Nhóm không có dòng nào thì không hiện, để trang chỉ còn chỗ có kết quả.
  if (!fetching && !error && rows.length === 0) return null;
  const heading = `${source.label} (${source.appName})`;
  return (
    <Paper withBorder p="md" component="section" aria-label={heading}>
      <Title order={2} size="h4" mb="xs">
        {heading}
      </Title>
      {fetching && <Loading inline what="kết quả" />}
      {error && <ErrorNotice title={`Không tìm được trong ${source.label}`} error={error} />}
      <Stack gap={6} component="ul" style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {rows.map((row) => (
          <li key={text(row[source.key])}>
            <Anchor component={Link} to={recordPath(source.app, source.item, row[source.key])}>
              {text(fieldValue(row, source.title)) || text(row[source.key])}
            </Anchor>
            {source.subtitle && text(row[source.subtitle]) && (
              <Text size="sm" c="dimmed" lineClamp={1}>
                {text(row[source.subtitle])}
              </Text>
            )}
          </li>
        ))}
      </Stack>
      {rows.length === SEARCH_LIMIT && (
        <Text size="xs" c="dimmed" mt="xs">
          Chỉ hiện {SEARCH_LIMIT} dòng đầu; gõ thêm chữ để thu hẹp.
        </Text>
      )}
    </Paper>
  );
}

export function SearchPage() {
  const [params] = useSearchParams();
  const query = (params.get("q") ?? "").trim();
  const packages = usePackageMenu();
  const sources = searchSources(packages.items);
  const cases = caseEntries(packages.items);
  // Không có nguồn nào thì trang nói rõ thay vì để trống: danh mục có global_search, mục theo dõi hồ sơ, hay danh mục
  // có tài liệu đính kèm.
  const anything = sources.length > 0 || cases.length > 0 || filePlaces(packages.items).length > 0;
  return (
    <Stack>
      <PageHeader
        title="Tìm kiếm"
        description="Tìm không cần gõ dấu trong danh mục, hồ sơ bạn đã lập và văn bản bạn được xem; mỗi từ khớp phần đầu một từ."
      />
      <SearchBox
        key={query}
        initial={query}
        autoFocus={query === ""}
        width="100%"
        labels={{ region: "Tìm lại", input: "Từ cần tìm" }}
      />
      {!packages.loaded && !packages.error && <Loading what="danh sách ứng dụng" />}
      {packages.error && <ErrorNotice title="Không đọc được menu của các ứng dụng" error={packages.error} />}
      {packages.loaded && !anything && <Text c="dimmed">Chưa có ứng dụng nào mở tìm kiếm chung cho bạn.</Text>}
      {query !== "" && !searchable(query) && <Text c="dimmed">Gõ ít nhất {MIN_QUERY_LENGTH} ký tự.</Text>}
      {searchable(query) && anything && (
        <Stack aria-live="polite">
          <Text size="sm" c="dimmed">
            Kết quả cho "{query}". Không thấy dòng cần tìm thì nhóm đó không có dòng khớp mà bạn được xem.
          </Text>
          {sources.map((source) => (
            <SearchGroup key={`${source.app}/${source.item}`} source={source} query={query} />
          ))}
          {cases.length > 0 && <SearchCases entries={cases} query={query} />}
          <SearchFiles items={packages.items} query={query} />
        </Stack>
      )}
    </Stack>
  );
}
