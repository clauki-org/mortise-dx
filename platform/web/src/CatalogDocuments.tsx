// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần tài liệu đính kèm trên màn hình chi tiết của danh mục (detail.documents, ADR 0041). Dòng nối đọc qua GraphQL
// nên Hasura quyết định ai thấy tệp nào; tên, cỡ của tệp đọc từ /v1/files/{id}; tải xuống và tải lên qua api.ts. Chữ
// nhận dạng của ảnh và PDF scan (ADR 0092) đọc qua quan hệ file_text của cùng dòng nối, hiện bằng FileTextView.tsx.
// CatalogRecord.tsx vẽ phần này dưới bảng trường của dòng đang xem, chỉ đưa cấu hình và khóa của dòng.

import { Alert, Button, FileInput, Group, Paper, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQueries } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useClient, useQuery } from "urql";
import { ApiError, callApi, downloadFile, uploadFile } from "./api";
import { display, type Row } from "./catalog";
import { readContext } from "./catalogPresets";
import {
  type DocumentsConfig,
  type FileInfo,
  formatSize,
  insertMutation,
  limitOf,
  linkError,
  linkObject,
  listQuery,
  listVariables,
  uploadError,
  uploadRole,
} from "./documents";
import { errorText, ReadableError } from "./errorText";
import { FileTextView } from "./FileTextView";
import {
  type FileText,
  fileTextsQuery,
  fileTextsVariables,
  POLL_LIMIT,
  POLL_MS,
  shouldPoll,
  textIds,
  textsOf,
} from "./fileTexts";
import { rolesOf } from "./menu";
import { Empty, ErrorNotice } from "./States";
import { useSession } from "./session";
import { TableScroll } from "./TableScroll";

/** `role` là vai trò đọc của danh mục: ai thấy dòng bằng vai trò đó thì thấy giấy tờ của nó (ADR 0041). */
type Props = { config: DocumentsConfig; recordKey: unknown; role?: string };

/** Ô tải xuống của một dòng: tên tệp lấy từ /v1/files, tệp không đọc được (404) vẫn hiện thành một dòng báo. */
type CellProps = { info?: FileInfo; failed: boolean; id: string; text?: FileText; source: string };

function FileCell({ info, failed, id, text, source }: CellProps) {
  const { getToken } = useSession();
  const download = useMutation({
    mutationFn: (file: FileInfo) => downloadFile(getToken(), file.id, file.name),
  });
  if (failed) return <Text c="dimmed">Không đọc được tệp {id} (đã bị xóa hoặc thuộc đơn vị khác)</Text>;
  if (!info) return <Text c="dimmed">Đang tải thông tin tệp…</Text>;
  return (
    <Stack gap={4}>
      <Group gap="xs">
        <Button variant="subtle" size="compact-sm" onClick={() => download.mutate(info)} loading={download.isPending}>
          {info.name}
        </Button>
        <Text size="sm" c="dimmed">
          {formatSize(info.size)}, {info.contentType}
        </Text>
      </Group>
      <FileTextView text={text} name={info.name} source={source} />
      {download.error && <ErrorNotice title="Không tải được tệp" error={download.error} />}
    </Stack>
  );
}

/** Ô chọn tệp và nút đính kèm: tải tệp lên /v1/files rồi thêm dòng nối; xong thì gọi onDone để đọc lại danh sách. */
function Upload({ config, recordKey, onDone }: Props & { onDone: () => void }) {
  const { getToken } = useSession();
  const client = useClient();
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const attach = useMutation({
    mutationFn: async (chosen: File) => {
      let stored: FileInfo;
      try {
        stored = await uploadFile<FileInfo>(getToken(), chosen);
      } catch (error) {
        throw new ReadableError(
          error instanceof ApiError ? uploadError(error.status, error.message) : errorText(error).text,
        );
      }
      const context = { role: uploadRole(config), additionalTypenames: [config.source] };
      const object = linkObject(config, recordKey, stored.id, note);
      const result = await client.mutation(insertMutation(config), { object }, context).toPromise();
      if (result.error) throw new ReadableError(linkError(result.error));
      return stored.name;
    },
    onSuccess: (name) => {
      setDone(name);
      setFile(null);
      setNote("");
      onDone();
    },
  });
  if (!rolesOf(getToken()).includes(uploadRole(config))) return null;
  return (
    <Stack gap="xs">
      <Group align="flex-end">
        <FileInput
          label="Chọn tệp"
          placeholder="Chưa chọn tệp"
          value={file}
          onChange={(chosen) => {
            setFile(chosen);
            setDone(null);
            attach.reset();
          }}
          clearable
          // Nút xóa tệp chỉ là biểu tượng; thiếu tên thì trình đọc màn hình đọc "nút" trống và axe báo lỗi.
          clearButtonProps={{ "aria-label": "Bỏ tệp đã chọn" }}
          w={320}
        />
        {config.upload?.note && (
          <TextInput label="Ghi chú" value={note} onChange={(event) => setNote(event.currentTarget.value)} w={320} />
        )}
        <Button onClick={() => file && attach.mutate(file)} disabled={!file} loading={attach.isPending}>
          {config.upload?.label ?? "Đính kèm"}
        </Button>
      </Group>
      {attach.error && <ErrorNotice title="Chưa đính kèm được tệp" error={attach.error} />}
      {done && (
        <Alert
          color="green"
          title="Đã đính kèm"
          withCloseButton
          closeButtonLabel="Đóng thông báo"
          onClose={() => setDone(null)}
        >
          Tệp {done} đã được gắn vào dòng này.
        </Alert>
      )}
    </Stack>
  );
}

export function CatalogDocuments({ config, recordKey, role }: Props) {
  const { getToken } = useSession();
  const context = useMemo(() => readContext(role), [role]);
  const [{ data, fetching, error }, reload] = useQuery<{ rows: Row[] }>({
    query: listQuery(config),
    variables: listVariables(config, recordKey),
    context,
    requestPolicy: "cache-and-network",
  });
  const rows = data?.rows ?? [];
  // Một tệp gắn hai lần vào cùng dòng (bảng nối không có UNIQUE) vẫn là một tệp; hiện một lần để mã tệp làm khóa.
  const shown = rows
    .filter((row, index) => rows.findIndex((other) => other[config.file] === row[config.file]) === index)
    .slice(0, limitOf(config));
  const ids = shown.map((row) => String(row[config.file] ?? ""));
  const files = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["file", id],
      queryFn: () => callApi<FileInfo>(`/v1/files/${encodeURIComponent(id)}`, getToken()),
      // Tệp không đọc được (404) sẽ vẫn 404; thử lại chỉ tốn lượt gọi trong giới hạn tần suất của cổng.
      retry: false,
      staleTime: 5 * 60_000,
    })),
  });
  const texts = useFileTexts(
    config,
    ids,
    files.flatMap((file) => (file.data ? [file.data] : [])),
  );
  const fields = config.fields ?? [];

  return (
    <Stack gap="xs">
      <Title order={2} size="h4">
        {config.title}
      </Title>
      {error && (
        <ErrorNotice
          title="Không tải được danh sách tệp"
          error={error}
          onRetry={() => reload({ requestPolicy: "network-only" })}
        />
      )}
      {!error && !fetching && shown.length === 0 && (
        <Paper withBorder radius="md">
          <Empty title="Chưa có tệp nào." />
        </Paper>
      )}
      {shown.length > 0 && (
        <Paper withBorder radius="md">
          {/* Mỗi cột gói khai thêm một cột: trên điện thoại bảng rộng hơn màn hình, cuộn ngang trong khung thay vì
              đẩy cả trang tràn ngang. */}
          <TableScroll label={config.title} minWidth={200 + fields.length * 140}>
            <Table verticalSpacing="sm" horizontalSpacing="md">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Tệp</Table.Th>
                  {fields.map((field) => (
                    <Table.Th key={field.name}>{field.label}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {shown.map((row, index) => (
                  <Table.Tr key={ids[index]}>
                    <Table.Td>
                      <FileCell
                        info={files[index]?.data}
                        failed={files[index]?.isError ?? false}
                        id={ids[index] ?? ""}
                        text={texts.get(ids[index] ?? "")}
                        source={config.source}
                      />
                    </Table.Td>
                    {fields.map((field) => (
                      <Table.Td key={field.name}>{display(field, row[field.name])}</Table.Td>
                    ))}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </TableScroll>
        </Paper>
      )}
      {rows.length > shown.length && (
        <Text size="sm" c="dimmed">
          Chỉ hiện {shown.length} tệp đầu theo thứ tự đã khai.
        </Text>
      )}
      {/* Đọc lại từ máy chủ: urql không tự làm mới danh sách đang rỗng sau khi thêm dòng, vì kết quả rỗng không mang
          kiểu của bảng để đối chiếu với lệnh thêm. */}
      {config.upload && (
        <Upload config={config} recordKey={recordKey} onDone={() => reload({ requestPolicy: "network-only" })} />
      )}
    </Stack>
  );
}

/**
 * Chữ nhận dạng của các tệp đang hiện, theo mã tệp. Đọc lại trong lúc có tệp đang nhận dạng hay ảnh, PDF vừa tải lên
 * chưa có dòng (fileTexts.shouldPoll), tối đa
 * POLL_LIMIT lần cho mỗi danh sách tệp, để nhãn hiện ra khi dịch vụ ocr làm xong mà người dùng không phải tải lại trang.
 * Câu đọc lỗi (gói cài từ bản cũ chưa có quan hệ file_text) thì không có nhãn và không đọc lại; danh sách tệp vẫn hiện.
 */
function useFileTexts(config: DocumentsConfig, shownIds: string[], infos: FileInfo[]): Map<string, FileText> {
  const ids = textIds(shownIds);
  const key = ids.join(",");
  const [{ data, error }, reload] = useQuery<{ rows: { file_text: FileText | null }[] }>({
    query: fileTextsQuery(config),
    variables: fileTextsVariables(config, ids),
    pause: ids.length === 0,
    requestPolicy: "cache-and-network",
  });
  const rows = textsOf(data?.rows ?? []);
  const pending = ids.length > 0 && !error && shouldPoll(infos, rows);
  const [polls, setPolls] = useState({ key, count: 0 });
  const count = polls.key === key ? polls.count : 0;
  useEffect(() => {
    if (!pending || count >= POLL_LIMIT) return;
    const timer = setTimeout(() => {
      setPolls({ key, count: count + 1 });
      reload({ requestPolicy: "network-only" });
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [pending, count, key, reload]);
  return new Map(rows.map((row) => [row.file_id, row]));
}
