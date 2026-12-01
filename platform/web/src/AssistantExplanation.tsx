// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Lời giải thích của mô hình dưới câu trả lời dữ liệu theo ý định (ADR 0100). Dịch vụ chỉ gửi đoạn này khi mọi số và tên
// trong đoạn có trong câu trả lời; giao diện vẫn ghi rõ đây là chữ của mô hình, tách khỏi câu theo mẫu do mã viết, và
// hiện như chữ thường, không hiểu là định dạng.

import { Text } from "@mantine/core";
import type { Explanation } from "./assistant";

export function ExplanationNote({ explanation }: { explanation: Explanation }) {
  return (
    <Text size="sm" c="dimmed">
      Giải thích của mô hình (đã kiểm số và tên với câu trả lời): {explanation.text}
    </Text>
  );
}
