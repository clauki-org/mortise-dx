// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần vẽ trường của thành phần biểu mẫu, dùng chung cho trang biểu mẫu trên menu (FormPanel.tsx) và biểu mẫu mở từ
// danh mục (CatalogForm.tsx): rjsf với bộ kiểm formValidator, ô danh sách chọn SourceChoice, lỗi tiếng Việt. Nơi gọi
// giữ giá trị và quyết định gửi đi đâu; phần nút gửi đến qua children.

import { Box, Fieldset, SimpleGrid, Stack } from "@mantine/core";
import { Form as MantineForm } from "@rjsf/mantine";
import type { ObjectFieldTemplateProps, RJSFValidationError } from "@rjsf/utils";
import { type ReactNode, useMemo } from "react";
import { DateTimeField } from "./DateTimeField";
import {
  clearDependents,
  type FormConfig,
  formRole,
  formSchema,
  hasLayout,
  type LayoutSection,
  type Values,
} from "./formConfig";
import { formValidator } from "./formValidator";
import { type FormContext, SourceChoice } from "./SourceChoice";

// Ô nhập của Mantine đã tự hiện lỗi dưới ô; danh sách lỗi riêng của rjsf dưới mỗi trường sẽ lặp lại cùng lỗi đó.
const NoFieldErrorList = () => null;
export const TEMPLATES = { FieldErrorTemplate: NoFieldErrorList };

// Bề rộng của phần chứa dòng (khung phần hay biểu mẫu) từ đó hai trường mới chia đôi: mỗi ô còn khoảng 170px, đủ cho
// nhãn ngắn và ô ngày. Máy tính bảng dọc chia đôi, điện thoại 390px xếp chồng. Đo theo phần chứa (container query),
// không theo màn hình: cùng một biểu mẫu nằm ở trang riêng, trong hộp thoại hay ở cột hẹp của màn hình xử lý việc; đo
// theo màn hình thì cột hẹp cũng chia đôi và ô bị ép còn quá nhỏ.
const TWO_COLUMNS_FROM = "360px";

/**
 * Phần và dòng của biểu mẫu (formLayout trong formConfig.ts): phần có tên là một khung có tiêu đề, dòng hai trường
 * chia đôi khi biểu mẫu đủ rộng và xếp chồng trên điện thoại. Chỉ dùng khi cấu hình có phần hay nửa dòng; biểu mẫu
 * khác giữ đúng cách vẽ một cột của rjsf. Biểu mẫu của bước quy trình (TaskScreen.tsx) dùng chung template này.
 */
function LayoutTemplate({ properties, uiSchema }: ObjectFieldTemplateProps) {
  const layout = (uiSchema?.["ui:options"]?.layout ?? []) as LayoutSection[];
  const content = new Map(properties.filter((p) => !p.hidden).map((p) => [p.name, p.content]));
  const rows = (section: LayoutSection) =>
    section.rows.map((row) => (
      <SimpleGrid key={row.join(" ")} type="container" cols={{ base: 1, [TWO_COLUMNS_FROM]: row.length }}>
        {row.map((name) => (
          <Box key={name}>{content.get(name)}</Box>
        ))}
      </SimpleGrid>
    ));
  return (
    <Stack gap="sm" mb="sm">
      {layout.map((section, index) =>
        section.title === undefined ? (
          // biome-ignore lint/suspicious/noArrayIndexKey: phần không tên không có khóa nào khác; thứ tự là khóa.
          <Stack key={index} gap="sm">
            {rows(section)}
          </Stack>
        ) : (
          // biome-ignore lint/suspicious/noArrayIndexKey: hai phần có thể cùng tên; thứ tự là khóa.
          <Fieldset key={index} legend={section.title}>
            <Stack gap="sm">{rows(section)}</Stack>
          </Fieldset>
        ),
      )}
    </Stack>
  );
}
export const LAYOUT_TEMPLATES = { ...TEMPLATES, ObjectFieldTemplate: LayoutTemplate };
const WIDGETS = { sourceChoice: SourceChoice, vnDateTime: DateTimeField };

// Ô đánh dấu bắt buộc mang luật const: true; thông điệp chung "Giá trị không đúng" không nói phải làm gì.
const transformErrors = (errors: RJSFValidationError[]) =>
  errors.map((error) => (error.name === "const" ? { ...error, message: "Cần đánh dấu ô này" } : error));

type Props = {
  config: FormConfig;
  values: Values;
  onValues: (update: (previous: Values) => Values) => void;
  onSubmit: (data: Values) => void;
  children: ReactNode;
};

export function FormFields({ config, values, onValues, onSubmit, children }: Props) {
  const { schema, uiSchema } = useMemo(() => formSchema(config), [config]);
  const context: FormContext = { values, role: formRole(config) };
  return (
    <MantineForm
      schema={schema}
      uiSchema={uiSchema}
      formData={values}
      formContext={context}
      validator={formValidator}
      widgets={WIDGETS}
      templates={hasLayout(config) ? LAYOUT_TEMPLATES : TEMPLATES}
      transformErrors={transformErrors}
      onChange={(event) => onValues((previous) => clearDependents(config, previous, event.formData ?? {}))}
      onSubmit={(event) => onSubmit(event.formData ?? {})}
      showErrorList={false}
      noHtml5Validate
    >
      {children}
    </MantineForm>
  );
}
