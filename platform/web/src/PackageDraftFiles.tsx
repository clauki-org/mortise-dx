// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các tệp của bản nháp cấu hình gói (ADR 0071) ngay dưới lời trả lời, như tệp đính kèm trong khung chat: mỗi tệp một
// thẻ có tên màn hình, đường dẫn và câu giải thích vì sao chọn; bấm thẻ thì mở khung đọc bên phải
// (PackageDraftViewer.tsx). Câu giải thích là `why` của lập luận đã qua bước kiểm; công dụng chép từ hợp đồng nhắc
// khóa cấu hình và ADR nên không hiện. PackageDraftResult.tsx ghép.

import { Text, ThemeIcon, UnstyledButton } from "@mantine/core";
import { IconFileCode } from "@tabler/icons-react";
import { kindOf } from "./appNav";
import { download } from "./CatalogExport";
import classes from "./PackageDraftFiles.module.css";
import { type DraftFile, downloadName, type PackageDraft } from "./packageDraft";

/** Tệp đang mở trong khung đọc và cách mở một tệp; trang giữ, để tệp của lượt cũ vẫn mở được. */
export type FileViewing = { open: string | null; onOpen: (file: DraftFile) => void };

const APP_FILE = "app.yaml";

/** Tải một tệp của bản nháp về máy; nút tải trong khung đọc và nút tải mọi tệp dùng chung. */
export function saveFile(file: DraftFile) {
  download(new Blob([file.content], { type: "application/yaml" }), downloadName(file.path));
}

export function FileList({ draft, viewing }: { draft: PackageDraft; viewing?: FileViewing }) {
  return (
    <ul className={classes.files} aria-label="Tệp đã tạo">
      {draft.files.map((file) => (
        <li key={file.path}>
          <UnstyledButton
            className={classes.file}
            aria-pressed={viewing?.open === file.path}
            onClick={() => viewing?.onOpen(file)}
          >
            <ThemeIcon variant="light" size="lg" radius="sm" aria-hidden>
              <IconFileCode size={18} stroke={1.8} />
            </ThemeIcon>
            <span className={classes.fileText}>
              <Text span fw={600} size="sm" display="block">
                {title(file)}
              </Text>
              <Text span size="xs" c="dimmed" ff="monospace" display="block">
                {file.path}
              </Text>
              <Text span size="sm" display="block" mt={4}>
                {explain(file, draft)}
              </Text>
            </span>
          </UnstyledButton>
        </li>
      ))}
    </ul>
  );
}

function title(file: DraftFile): string {
  if (file.path === APP_FILE) return "Khai báo ứng dụng";
  if (file.component && file.item) return `${kindOf(file.component)}: ${file.item}`;
  return "Tệp không màn hình nào dùng";
}

// app.yaml không có lập luận vì không phải một màn hình; tệp không có lập luận nào qua bước kiểm thì nói thẳng, thay
// vì để trống làm người đọc tưởng giao diện lỗi.
function explain(file: DraftFile, draft: PackageDraft): string {
  if (file.path === APP_FILE) return "Tên ứng dụng, menu và danh sách màn hình; mọi tệp khác được gắn vào đây.";
  const choice = draft.choices.find((candidate) => candidate.item === file.item);
  const reasons = choice?.arguments.map((argument) => argument.why) ?? [];
  return reasons.length > 0 ? reasons.join(" ") : "Chưa có lời giải thích cho tệp này.";
}
