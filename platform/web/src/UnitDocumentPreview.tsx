// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Hộp xem một văn bản của trang "Văn bản của trợ lý" (ADR 0119). Văn bản đơn vị tải lên: đọc bản gốc .docx qua
// /v1/files bằng token người xem rồi vẽ ngay trong trình duyệt bằng docx-preview (Apache-2.0), kèm nút "Tải bản gốc".
// Thư viện chỉ nạp khi mở hộp, nên trang khác không tải thêm byte nào. Văn bản cài theo gói không có tệp Word: hộp
// hiện nguồn công bố của văn bản. Không hiện từng đoạn đã tách.

import { Alert, Anchor, Button, Group, Modal, Stack, Text } from "@mantine/core";
import { useEffect, useRef, useState } from "react";
import { ApiError, downloadFile } from "./api";
import { formatDateTime, formatNumber } from "./format";
import { ErrorNotice, Loading } from "./States";
import { useSession } from "./session";
import { downloadName, publicSource, SOURCE_LABEL, type UnitDocument } from "./unitDocuments";

// Liên kết trong tệp do người tải đặt: chỉ giữ địa chỉ web và thư, mở ở thẻ mới không kèm trang gốc. Địa chỉ dạng
// javascript: đã bị CSP chặn, bỏ hẳn để bấm vào không có gì xảy ra thay vì lỗi trên console.
function safeLinks(root: HTMLElement) {
  for (const link of root.querySelectorAll("a")) {
    const href = link.getAttribute("href") ?? "";
    if (/^(https?:|mailto:)/i.test(href)) {
      link.target = "_blank";
      link.rel = "noopener noreferrer";
    } else if (!href.startsWith("#")) {
      link.removeAttribute("href");
    }
  }
}

async function readOriginal(token: string | undefined, fileId: string): Promise<Blob> {
  const response = await fetch(`/v1/files/${encodeURIComponent(fileId)}/content`, {
    headers: { Authorization: `Bearer ${token ?? ""}` },
  }).catch(() => {
    throw new ApiError(0, "Không kết nối được máy chủ; kiểm tra mạng rồi thử lại");
  });
  if (!response.ok) throw new ApiError(response.status, `Không đọc được bản gốc (mã ${response.status})`, false);
  return response.blob();
}

function WordView({ fileId }: { fileId: string }) {
  // Làm mới token đổi phiên (getToken mới) mà tệp vẫn là tệp đó: đọc token qua ref để hộp xem không tải và vẽ lại
  // giữa lúc người dùng đang đọc.
  const { getToken } = useSession();
  const token = useRef(getToken);
  token.current = getToken;
  const target = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "done" | Error>("loading");
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [{ renderAsync }, original] = await Promise.all([
        import("docx-preview"),
        readOriginal(token.current(), fileId),
      ]);
      if (cancelled || !target.current) return;
      // Ảnh thành data: URL vì CSP không mở blob:; bỏ phông nhúng (font-src chỉ cùng origin) và khối HTML nhúng
      // (altChunk), là nội dung ngoài Word mà trang không kiểm được.
      await renderAsync(original, target.current, undefined, {
        className: "docx",
        inWrapper: true,
        breakPages: true,
        ignoreFonts: true,
        useBase64URL: true,
        renderAltChunks: false,
        renderComments: false,
        renderChanges: false,
      });
      safeLinks(target.current);
      if (!cancelled) setState("done");
    })().catch((error: unknown) => {
      if (!cancelled) setState(error instanceof Error ? error : new Error(String(error)));
    });
    return () => {
      cancelled = true;
    };
  }, [fileId]);
  return (
    <Stack gap="xs">
      {state === "loading" && <Loading what="bản gốc" />}
      {state instanceof Error && <ErrorNotice title="Không hiện được bản gốc" error={state} />}
      <div ref={target} data-testid="docx-preview" style={{ maxHeight: "70vh", overflow: "auto" }} />
    </Stack>
  );
}

function Download({ document }: { document: UnitDocument }) {
  const { getToken } = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  if (!document.file_id) return null;
  const fileId = document.file_id;
  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      await downloadFile(getToken(), fileId, downloadName(document.title));
    } catch (failed) {
      setError(failed);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Stack gap="xs" align="flex-end">
      <Button variant="light" onClick={run} loading={busy}>
        Tải bản gốc
      </Button>
      {Boolean(error) && <ErrorNotice title="Không tải được bản gốc" error={error} />}
    </Stack>
  );
}

export function DocumentPreview({ document, onClose }: { document: UnitDocument | null; onClose: () => void }) {
  const source = document ? publicSource(document) : null;
  return (
    <Modal
      opened={document !== null}
      onClose={onClose}
      title={document?.title ?? ""}
      size="62rem"
      closeButtonProps={{ "aria-label": "Đóng" }}
    >
      {document && (
        <Stack>
          <Group justify="space-between" align="flex-start">
            <Text size="sm" c="gray.7">
              {SOURCE_LABEL[document.source]}, nạp lúc {formatDateTime(document.created_at)},{" "}
              {formatNumber(document.passages)} đoạn
            </Text>
            <Download document={document} />
          </Group>
          {document.file_id ? (
            <WordView fileId={document.file_id} />
          ) : (
            <Alert color="gray" title="Văn bản này không có tệp Word">
              <Stack gap="xs">
                <Text size="sm">
                  Văn bản được nạp sẵn cùng gói, chép từ nguồn công bố; trợ lý trích nguyên văn từ bản đã nạp.
                </Text>
                {source ? (
                  <Anchor href={source} target="_blank" rel="noopener noreferrer" size="sm">
                    Mở nguồn công bố
                  </Anchor>
                ) : (
                  <Text size="sm">Văn bản mẫu của bản cài, không có nguồn bên ngoài.</Text>
                )}
              </Stack>
            </Alert>
          )}
        </Stack>
      )}
    </Modal>
  );
}
