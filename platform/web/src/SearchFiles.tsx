// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhóm "Văn bản" trên trang tìm chung (ADR 0093): tệp khớp theo tên hay chữ nhận dạng, mỗi dòng mở chi tiết của dòng
// danh mục gắn tệp, nơi có nút tải và nút "Xem chữ" (CatalogDocuments.tsx). Đoạn trích lấy từ chữ máy nhận dạng nên
// kèm câu nhắc có thể sai so với bản gốc. Truy vấn và luật chỉ hiện tệp có chỗ mở được ở searchFiles.ts.

import { Anchor, Paper, Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { useClient } from "urql";
import type { MenuItem } from "./menu";
import { ErrorNotice, Loading } from "./States";
import { SEARCH_LIMIT } from "./search";
import {
  type Fetch,
  FILE_FETCH,
  FILE_SEARCH_QUERY,
  type FileHit,
  filePlaces,
  placedFiles,
  type Row,
  withSnippets,
} from "./searchFiles";

export function SearchFiles({ items, query }: { items: MenuItem[]; query: string }) {
  const client = useClient();
  const places = filePlaces(items);
  const read: Fetch = async (text, variables) => {
    const result = await client.query<{ rows: Row[] }>(text, variables, { requestPolicy: "network-only" }).toPromise();
    if (result.error) throw result.error;
    return result.data?.rows ?? [];
  };
  const found = useQuery({
    queryKey: ["search-files", places.map((place) => `${place.entry.app}/${place.entry.item}`), query],
    queryFn: async () => {
      const hits = (await read(FILE_SEARCH_QUERY, { q: query, limit: FILE_FETCH })) as FileHit[];
      const placed = await placedFiles(hits, places, read, SEARCH_LIMIT);
      const snippets = await withSnippets(placed.files, query, read);
      return { ...placed, files: snippets.files, snippetsFailed: snippets.failed };
    },
    enabled: places.length > 0,
  });
  if (places.length === 0) return null;
  const files = found.data?.files ?? [];
  if (found.isSuccess && files.length === 0 && found.data.failed.length === 0) return null;
  return (
    <Paper withBorder p="md" component="section" aria-label="Văn bản">
      <Title order={2} size="h4" mb="xs">
        Văn bản
      </Title>
      {found.isPending && <Loading inline what="văn bản" />}
      {found.isError && <ErrorNotice title="Không tìm được trong văn bản" error={found.error} />}
      <Stack gap="sm" component="ul" style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {files.map((file) => (
          <li key={file.file_id}>
            <Anchor component={Link} to={file.path}>
              {file.name}
            </Anchor>
            <Text size="sm" c="dimmed">
              Trong {file.place}
            </Text>
            {file.snippet && (
              <>
                <Text size="sm">{file.snippet}</Text>
                <Text size="xs" c="dimmed">
                  Đoạn trích từ chữ máy nhận dạng (OCR), có thể sai so với bản gốc.
                </Text>
              </>
            )}
          </li>
        ))}
      </Stack>
      {files.length === SEARCH_LIMIT && (
        <Text size="xs" c="dimmed" mt="xs">
          Chỉ hiện {SEARCH_LIMIT} tệp đầu; gõ thêm chữ để thu hẹp.
        </Text>
      )}
      {found.data?.snippetsFailed && (
        <Text size="xs" c="dimmed" mt="xs">
          Không đọc được đoạn trích; mở tệp rồi bấm "Xem chữ" để xem chữ nhận dạng.
        </Text>
      )}
      {found.isSuccess && found.data.failed.length > 0 && (
        <Text size="xs" c="dimmed" mt="xs">
          Không kiểm được tệp trong: {found.data.failed.join(", ")}. Tải lại trang; nếu vẫn lỗi, báo người quản trị.
        </Text>
      )}
    </Paper>
  );
}
