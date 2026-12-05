// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần của trang "Văn bản của trợ lý" (ADR 0118): lời nhắc khi bản cài trả lời bằng mô hình qua API ngoài, ô tải
// tệp Word lên, dòng trạng thái chỉ mục tìm kiếm, bảng văn bản và hộp xác nhận xóa. Trang ghép ở UnitDocumentsPage.tsx.

import {
  Alert,
  Anchor,
  Button,
  FileInput,
  Group,
  Modal,
  Paper,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
  VisuallyHidden,
} from "@mantine/core";
import { useState } from "react";
import { formatDate, formatNumber } from "./format";
import { ErrorNotice } from "./States";
import { StatusBadge } from "./StatusBadge";
import { TableScroll } from "./TableScroll";
import {
  DOCX_TYPE,
  fileProblem,
  MAX_TITLE,
  megabytes,
  SOURCE_LABEL,
  STATUS_LABEL,
  titleFromFile,
  titleProblem,
  type UnitDocument,
  type UnitDocuments,
} from "./unitDocuments";

/** Câu trích từ văn bản được gửi tới nhà cung cấp mô hình khi trả lời (ADR 0021), nên nhắc trước khi tải lên. */
export function ExternalModelNote({ model }: { model: UnitDocuments["external_model"] }) {
  if (!model) return null;
  return (
    <Alert color="yellow" title="Bản cài trả lời bằng mô hình qua API bên ngoài">
      Khi trả lời, các đoạn trích từ văn bản được gửi tới nhà cung cấp mô hình
      {model.host ? ` (${model.host})` : ""}. Không tải lên văn bản mật hay có thông tin cá nhân cần bảo vệ.
    </Alert>
  );
}

type UploadProps = {
  maxBytes: number;
  pending: boolean;
  error: unknown;
  onUpload: (file: File, title: string) => void;
};

export function UploadForm({ maxBytes, pending, error, onUpload }: UploadProps) {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [tried, setTried] = useState(false);
  const fileError = file || tried ? fileProblem(file, maxBytes) : null;
  const titleError = tried ? titleProblem(title) : null;
  const choose = (next: File | null) => {
    setFile(next);
    // Gợi ý tên từ tên tệp khi chưa gõ tên, để tải nhanh; người dùng sửa lại được.
    if (next && !title.trim()) setTitle(titleFromFile(next.name).slice(0, MAX_TITLE));
  };
  const submit = () => {
    setTried(true);
    if (!file || fileProblem(file, maxBytes) || titleProblem(title)) return;
    onUpload(file, title);
  };
  return (
    <Paper withBorder p="md" radius="md">
      <Stack gap="sm">
        <Title order={2} size="h4">
          Tải văn bản lên
        </Title>
        <Text size="sm" c="gray.7">
          Chỉ nhận tệp Word .docx, tối đa {megabytes(maxBytes)}. Tệp có macro hay đối tượng nhúng bị từ chối.
        </Text>
        <Group align="flex-start" grow>
          <FileInput
            label="Tệp Word"
            placeholder="Chọn tệp .docx"
            accept={`.docx,${DOCX_TYPE}`}
            value={file}
            onChange={choose}
            error={fileError}
            clearable
          />
          <TextInput
            label="Tên văn bản"
            description="Hiện trong danh sách và trong câu trích của trợ lý"
            value={title}
            onChange={(event) => setTitle(event.currentTarget.value)}
            error={titleError}
            maxLength={MAX_TITLE}
          />
        </Group>
        {Boolean(error) && <ErrorNotice title="Không tải lên được" error={error} />}
        <Group>
          <Button onClick={submit} loading={pending}>
            Tải lên
          </Button>
        </Group>
      </Stack>
    </Paper>
  );
}

type IndexProps = { data: UnitDocuments; pending: boolean; error: unknown; onReindex: () => void };

/** Dòng trạng thái tìm theo nghĩa; nút tính lại chỉ hiện khi còn đoạn thiếu véc-tơ. */
export function IndexStatus({ data, pending, error, onReindex }: IndexProps) {
  if (data.missing_vectors === 0 && !data.indexing) return null;
  return (
    <Alert color={data.index_error ? "orange" : "blue"} title="Chỉ mục tìm kiếm">
      <Stack gap="xs" align="flex-start">
        <Text size="sm">
          {data.indexing
            ? "Đang tính véc-tơ cho các đoạn mới. Trợ lý đã tìm được các đoạn này theo từ khóa."
            : `${formatNumber(data.missing_vectors)} đoạn chưa tính véc-tơ. Trợ lý vẫn tìm các đoạn này theo từ khóa, chưa tìm được theo nghĩa.`}
        </Text>
        {data.index_error && !data.indexing && <Text size="sm">{data.index_error}</Text>}
        {Boolean(error) && <ErrorNotice title="Không bắt đầu tính được" error={error} />}
        {!data.indexing && data.missing_vectors > 0 && (
          <Button size="xs" variant="light" onClick={onReindex} loading={pending}>
            Tính lại chỉ mục tìm kiếm
          </Button>
        )}
      </Stack>
    </Alert>
  );
}

type TableProps = { rows: UnitDocument[]; onOpen: (row: UnitDocument) => void; onDelete: (row: UnitDocument) => void };

export function DocumentTable({ rows, onOpen, onDelete }: TableProps) {
  return (
    <TableScroll label="Văn bản của trợ lý" minWidth={720}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Tên văn bản</Table.Th>
            <Table.Th>Nguồn</Table.Th>
            <Table.Th>Ngày nạp</Table.Th>
            <Table.Th>Trạng thái</Table.Th>
            <Table.Th>
              <VisuallyHidden>Thao tác</VisuallyHidden>
            </Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={`${row.app}/${row.document_id}`}>
              <Table.Td>
                <Anchor
                  component="button"
                  type="button"
                  ta="left"
                  fw={600}
                  underline="hover"
                  onClick={() => onOpen(row)}
                >
                  {row.title}
                </Anchor>
              </Table.Td>
              <Table.Td>{SOURCE_LABEL[row.source]}</Table.Td>
              <Table.Td>{formatDate(row.created_at)}</Table.Td>
              <Table.Td>
                <StatusBadge tone={row.status === "ready" ? "ok" : "warn"}>{STATUS_LABEL[row.status]}</StatusBadge>
              </Table.Td>
              <Table.Td>
                {row.source === "unit" && (
                  <Button variant="subtle" color="red" size="compact-sm" onClick={() => onDelete(row)}>
                    Xóa
                  </Button>
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

type ConfirmProps = {
  target: UnitDocument | null;
  pending: boolean;
  error: unknown;
  onClose: () => void;
  onConfirm: () => void;
};

export function ConfirmDelete({ target, pending, error, onClose, onConfirm }: ConfirmProps) {
  return (
    <Modal opened={target !== null} onClose={onClose} title="Xóa văn bản" closeButtonProps={{ "aria-label": "Đóng" }}>
      {target && (
        <Stack>
          <Text size="sm">
            Xóa "{target.title}" khỏi văn bản của trợ lý? Trợ lý sẽ không trích văn bản này nữa. Việc xóa được ghi vào
            nhật ký thay đổi.
          </Text>
          {Boolean(error) && <ErrorNotice title="Không xóa được" error={error} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose} disabled={pending}>
              Hủy
            </Button>
            <Button color="red" onClick={onConfirm} loading={pending}>
              Xóa văn bản
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
