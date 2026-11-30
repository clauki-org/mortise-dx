// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Hiện lời trả lời tự do của trợ lý soạn bản nháp cấu hình gói (ADR 0071) như một tin nhắn: đoạn cách nhau một
// dòng trống, dòng bắt đầu bằng "- " là một ý trong danh sách. Dịch vụ (platform/services/assistant/app/
// draft_reply.py) đã bỏ ký hiệu markdown; mọi chữ hiện như chữ thường, không dựng HTML từ chữ của mô hình.
// PackageDraftResult.tsx gọi.

import { Text } from "@mantine/core";
import classes from "./PackageDraft.module.css";

type Block = { kind: "text"; lines: string[] } | { kind: "list"; items: string[] };

export function Message({ text }: { text: string }) {
  return (
    <div className={classes.message}>
      {blocks(text).map((block, index) =>
        block.kind === "list" ? (
          // biome-ignore lint/suspicious/noArrayIndexKey: lời không đổi sau khi hiện, thứ tự khối là khóa duy nhất ổn định.
          <ul key={index} className={classes.replyList}>
            {block.items.map((item, at) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: hai ý có thể trùng chữ.
              <li key={at}>{item}</li>
            ))}
          </ul>
        ) : (
          // biome-ignore lint/suspicious/noArrayIndexKey: như trên.
          <Text key={index} style={{ whiteSpace: "pre-line" }}>
            {block.lines.join("\n")}
          </Text>
        ),
      )}
    </div>
  );
}

/** Tách lời thành đoạn và danh sách; dòng "- " liền nhau gộp thành một danh sách, kể cả khi nằm giữa đoạn. */
export function blocks(text: string): Block[] {
  const result: Block[] = [];
  for (const paragraph of text.split(/\n\s*\n/)) {
    for (const line of paragraph.split("\n").map((part) => part.trim())) {
      if (!line) continue;
      const item = line.match(/^[-*•]\s+(.*)$/)?.[1];
      const last = result.at(-1);
      if (item !== undefined) {
        if (last?.kind === "list") last.items.push(item);
        else result.push({ kind: "list", items: [item] });
      } else if (last?.kind === "text") last.lines.push(line);
      else result.push({ kind: "text", lines: [line] });
    }
    // Dòng trống ngắt đoạn: khối sau là khối mới dù cùng loại.
    result.push({ kind: "text", lines: [] });
  }
  return result.filter((block) => (block.kind === "list" ? block.items.length > 0 : block.lines.length > 0));
}
