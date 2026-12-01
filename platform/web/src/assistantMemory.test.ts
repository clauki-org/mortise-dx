// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm mã cuộc hội thoại (ADR 0101): đúng dạng UUID mà dịch vụ nhận (`conversation_id` trong
// contracts/assistant.openapi.json là chuỗi dạng uuid), và mỗi lần một mã khác.

import { describe, expect, it } from "vitest";
import { conversationId } from "./assistantMemory";

describe("conversationId", () => {
  it("là UUID bản 4, mỗi lần một mã", () => {
    const first = conversationId();
    expect(first).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(conversationId()).not.toBe(first);
  });
});
