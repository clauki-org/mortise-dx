// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tệp của bản nháp gói (ADR 0115) ngay dưới lời trả lời, như tệp đính kèm trong khung chat: một thẻ có tên, đường
// dẫn và câu nói tệp dùng làm gì; bấm thẻ thì mở khung đọc bên phải (PackageDraftViewer.tsx). Bản nháp chỉ có một tệp
// model.yaml, nhưng phản hồi vẫn là danh sách tệp nên giao diện vẫn lặp. PackageDraftResult.tsx ghép.

import { Text, ThemeIcon, UnstyledButton } from "@mantine/core";
import { IconFileCode } from "@tabler/icons-react";
import { download } from "./CatalogExport";
import classes from "./PackageDraftFiles.module.css";
import type { DraftFile, PackageDraft } from "./packageDraft";

// Người đọc không cần biết bộ sinh: câu chỉ nói tệp chứa gì và các màn hình đến từ đâu.
const EXPLAIN =
  "Các loại thông tin cần quản lý, ai được xem và sửa, số liệu cần đếm; danh sách, biểu mẫu và bảng số liệu của " +
  "ứng dụng được tạo từ tệp này.";

/**
 * Tệp đang mở trong khung đọc và cách mở một tệp; trang giữ, để tệp của lượt cũ vẫn mở được. So theo chính tệp, không
 * theo đường dẫn: mọi lượt đều có một model.yaml, so theo đường dẫn thì thẻ của mọi lượt cùng hiện đang mở.
 */
export type FileViewing = { open: DraftFile | null; onOpen: (file: DraftFile) => void };

/** Tải một tệp của bản nháp về máy; nút tải trong khung đọc và nút tải mọi tệp dùng chung. */
export function saveFile(file: DraftFile) {
  download(new Blob([file.content], { type: "application/yaml" }), file.path);
}

export function FileList({ draft, viewing }: { draft: PackageDraft; viewing?: FileViewing }) {
  return (
    <ul className={classes.files} aria-label="Tệp đã tạo">
      {draft.files.map((file) => (
        <li key={file.path}>
          <UnstyledButton
            className={classes.file}
            aria-pressed={viewing?.open === file}
            onClick={() => viewing?.onOpen(file)}
          >
            <ThemeIcon variant="light" size="lg" radius="sm" aria-hidden>
              <IconFileCode size={18} stroke={1.8} />
            </ThemeIcon>
            <span className={classes.fileText}>
              <Text span fw={600} size="sm" display="block">
                Mô hình dữ liệu của ứng dụng
              </Text>
              <Text span size="xs" c="dimmed" ff="monospace" display="block">
                {file.path}
              </Text>
              <Text span size="sm" display="block" mt={4}>
                {EXPLAIN}
              </Text>
            </span>
          </UnstyledButton>
        </li>
      ))}
    </ul>
  );
}
