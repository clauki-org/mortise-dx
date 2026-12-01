// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách trình sửa bước của trang "Thiết kế quy trình" vẽ (ADR 0102): mỗi bước một vùng có tên đọc được, nút lên,
// xuống, xóa có nhãn cho trình đọc màn hình, bước đã có không bật tắt được nút quyết định, nhánh rẽ vẽ các bước con.
// Dựng ra HTML bằng react-dom/server, không cần trình duyệt hay máy chủ.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ProcessSteps } from "./ProcessSteps";
import { newBranch, newTask, type ProcessDesign, type TaskStep } from "./processDesign";

const approve: TaskStep = {
  kind: "task",
  id: "approve",
  name: "Duyệt",
  role: "manager",
  authority: false,
  four_eyes: true,
  due: "P3D",
  fields: ["comment", "approved"],
  decision: { variable: "approved", end_id: "rejected", end_name: "Từ chối" },
};
const supply: ProcessDesign = {
  name: "Đề nghị",
  seal: false,
  steps: [approve],
  end_id: "approved",
  end_name: "Đã duyệt",
};

const html = (design: ProcessDesign) =>
  renderToStaticMarkup(
    <MantineProvider>
      <ProcessSteps
        design={design}
        roles={["manager", "user"]}
        existing={new Set(["approve"])}
        taken={[]}
        disabled={false}
        onChange={() => undefined}
      />
    </MantineProvider>,
  );

describe("trình sửa bước", () => {
  it("bước mới có vùng, ô tên và nút lên có nhãn như bài e2e tìm", () => {
    const markup = html({ ...supply, steps: [approve, newTask(supply)] });
    expect(markup).toContain('aria-label="Bước người làm: Bước mới"');
    expect(markup).toContain('aria-label="Đưa Bước mới lên"');
    expect(markup).toContain("Tên bước");
    expect(markup).toContain("Thêm bước người làm");
    expect(markup).toContain("Thêm nhánh rẽ");
  });

  it("bước đã có giữ nút quyết định", () => {
    const markup = html(supply);
    expect(markup).toContain("Bước đã có giữ nguyên nút của nó");
    expect(markup).toContain("Đã có");
  });

  it("nhánh rẽ vẽ bước con và không cho thêm nhánh thứ hai", () => {
    const markup = html({ ...supply, steps: [newBranch(supply), approve] });
    expect(markup).toContain('aria-label="Nhánh rẽ: Nhánh rẽ"');
    expect(markup).toContain("Khi điều kiện đúng thì làm:");
    expect(markup).not.toContain("Thêm nhánh rẽ");
  });
});
