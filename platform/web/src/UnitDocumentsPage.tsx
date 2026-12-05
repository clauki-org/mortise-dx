// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Văn bản của trợ lý" của quản trị đơn vị (ADR 0118): mọi văn bản trợ lý dùng làm căn cứ cho đơn vị, gồm văn
// bản cài sẵn theo gói và văn bản đơn vị tự tải lên; tải tệp Word lên, xem bản gốc, xóa văn bản đơn vị đã tải, tính lại
// véc-tơ còn thiếu. Dịch vụ trợ lý kiểm quyền và lấy đơn vị từ token; Shell.tsx chỉ đặt trang lên menu cho
// tenant_admin. Các phần ở UnitDocumentsParts.tsx, hộp xem ở UnitDocumentPreview.tsx.

import { Alert, Stack, Text } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { isTenantAdmin } from "./menu";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";
import { DocumentPreview } from "./UnitDocumentPreview";
import { ConfirmDelete, DocumentTable, ExternalModelNote, IndexStatus, UploadForm } from "./UnitDocumentsParts";
import { deleteDocument, fetchDocuments, reindexDocuments, type UnitDocument, uploadDocument } from "./unitDocuments";

const KEY = ["unit-documents"];
// Trong lúc dịch vụ tính véc-tơ ở nền, đọc lại danh sách để trạng thái tự đổi sang "Sẵn sàng".
const POLL_MS = 3000;

function Board() {
  const { getToken } = useSession();
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: KEY,
    queryFn: () => fetchDocuments(getToken()),
    refetchInterval: (query) => (query.state.data?.indexing ? POLL_MS : false),
  });
  const [opened, setOpened] = useState<UnitDocument | null>(null);
  const [removing, setRemoving] = useState<UnitDocument | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: KEY });

  const upload = useMutation({
    mutationFn: ({ file, title }: { file: File; title: string }) => uploadDocument(getToken(), file, title),
    onSuccess: async (saved) => {
      setDone(`Đã tải lên "${saved.title}", tách được ${saved.passages} đoạn.`);
      await refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (row: UnitDocument) => deleteDocument(getToken(), row.document_id),
    onSuccess: async (_, row) => {
      setRemoving(null);
      setDone(`Đã xóa "${row.title}".`);
      await refresh();
    },
  });
  const reindex = useMutation({ mutationFn: () => reindexDocuments(getToken()), onSuccess: refresh });

  if (list.error) return <ErrorNotice title="Không đọc được danh sách văn bản" error={list.error} onRetry={refresh} />;
  if (!list.data) return <Loading what="văn bản" />;
  const data = list.data;
  return (
    <Stack gap="lg">
      <ExternalModelNote model={data.external_model} />
      {done && (
        <Alert color="green" title="Đã lưu" role="status" withCloseButton onClose={() => setDone(null)}>
          {done}
        </Alert>
      )}
      <UploadForm
        // Tải xong thì ô chọn tệp và tên về trống cho lượt sau.
        key={upload.data?.document_id ?? "new"}
        maxBytes={data.max_bytes}
        pending={upload.isPending}
        error={upload.error}
        onUpload={(file, title) => upload.mutate({ file, title })}
      />
      <IndexStatus data={data} pending={reindex.isPending} error={reindex.error} onReindex={() => reindex.mutate()} />
      {data.documents.length === 0 ? (
        <Empty title="Đơn vị chưa có văn bản nào cho trợ lý" hint="Tải tệp Word lên ở ô bên trên." />
      ) : (
        <Stack gap="xs">
          <Text size="sm" c="gray.7">
            {data.documents.length} văn bản. Bấm tên để xem văn bản.
          </Text>
          <DocumentTable rows={data.documents} onOpen={setOpened} onDelete={setRemoving} />
        </Stack>
      )}
      <DocumentPreview document={opened} onClose={() => setOpened(null)} />
      <ConfirmDelete
        target={removing}
        pending={remove.isPending}
        error={remove.error}
        onClose={() => {
          setRemoving(null);
          remove.reset();
        }}
        onConfirm={() => removing && remove.mutate(removing)}
      />
    </Stack>
  );
}

export function UnitDocumentsPage() {
  const { getToken } = useSession();
  const header = (
    <PageHeader
      title="Văn bản của trợ lý"
      description="Văn bản trợ lý dùng làm căn cứ khi trả lời người của đơn vị: văn bản cài sẵn theo gói và văn bản đơn vị tự tải lên. Trợ lý chỉ trích nguyên văn từ các văn bản này."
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
      <Board />
    </Stack>
  );
}
