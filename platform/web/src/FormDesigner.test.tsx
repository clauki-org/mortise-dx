// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách trình thiết kế biểu mẫu vẽ (ADR 0096): khung chia theo phần, thẻ có tay nắm và nút lên xuống có nhãn cho
// trình đọc màn hình, trường ẩn ở ô "Trường có thể thêm", ô thuộc tính theo kiểu trường. Dựng ra HTML bằng
// react-dom/server từ một bản thiết kế của designOf(), không cần trình duyệt hay máy chủ.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { CustomField } from "./customFields";
import { FormDesignCanvas } from "./FormDesignCanvas";
import { FormDesignProps } from "./FormDesignProps";
import type { FormConfig } from "./formConfig";
import { type Design, designOf } from "./formDesign";

const form: FormConfig = {
  title: "Tạo thư mục",
  fields: [
    { name: "code", label: "Mã thư mục", type: "string", required: true },
    { name: "name", label: "Tên thư mục", type: "string" },
    { name: "kind", label: "Loại", type: "choice", choices: [{ value: "a", label: "A" }] },
  ],
  submit: { label: "Tạo", insert: "app_x_folders" },
  done: { message: "Xong" },
};

const checkedOn: CustomField = {
  root_tenant_id: "root",
  source: "app_x_folders",
  code: "checked_on",
  label: "Ngày kiểm",
  kind: "date",
  choices: null,
  required: false,
};

const design = designOf(
  form,
  [checkedOn],
  [
    { kind: "section", target: "custom.checked_on", value: "Kiểm tra" },
    { kind: "hidden", target: "kind", value: true },
  ],
);

const noop = () => {};

function canvas(value: Design): string {
  return renderToStaticMarkup(
    <MantineProvider>
      <FormDesignCanvas design={value} onDesign={noop} onSelect={noop}>
        {(available, body) => (
          <>
            {available}
            {body}
          </>
        )}
      </FormDesignCanvas>
    </MantineProvider>,
  );
}

const props = (target?: string) =>
  renderToStaticMarkup(
    <MantineProvider>
      <FormDesignProps design={design} target={target} onDesign={noop} />
    </MantineProvider>,
  );

describe("FormDesignCanvas", () => {
  it("chia khung theo phần, trường ẩn ở ô trường có thể thêm, nút có nhãn đọc được", () => {
    const html = canvas(design);
    expect(html).toContain('aria-label="Trường có thể thêm"');
    expect(html).toContain('aria-label="Không thuộc phần nào"');
    expect(html).toContain('aria-label="Kiểm tra"');
    expect(html).toContain('aria-label="Kéo &quot;Ngày kiểm&quot;"');
    expect(html).toContain('aria-label="Đưa &quot;Tên thư mục&quot; lên"');
    const available = html.slice(html.indexOf("Trường có thể thêm"), html.indexOf("Không thuộc phần nào"));
    expect(available).toContain("Loại");
    expect(available).toContain(">Thêm<");
  });
});

describe("FormDesignProps", () => {
  it("chưa chọn trường thì hướng dẫn chọn", () => {
    expect(props()).toContain("Chọn một trường trên biểu mẫu");
  });

  it("trường gói bắt buộc: ô bắt buộc bị khóa, có kiểu ô của trường chữ", () => {
    const html = props("code");
    expect(html).toMatch(/<input[^>]*disabled[^>]*type="checkbox"|<input[^>]*type="checkbox"[^>]*disabled/);
    expect(html).toContain("Gói đặt bắt buộc");
    expect(html).toContain("Kiểu ô");
  });

  it("trường ngày tùy chỉnh: không có kiểu ô, nói rõ bắt buộc chỉ trên biểu mẫu này", () => {
    const html = props("custom.checked_on");
    expect(html).not.toContain("Kiểu ô");
    expect(html).toContain("Chỉ bắt buộc trên biểu mẫu này");
    expect(html).toContain("Bỏ khỏi biểu mẫu");
  });
});
