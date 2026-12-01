// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Ô thuộc tính của trình thiết kế biểu mẫu (ADR 0096): nhãn, gợi ý, bắt buộc, kiểu ô, phần, nửa dòng của trường đang
// chọn. Chỉ đưa ra điều CSDL nhận (platform.config_override_form_problem): bắt buộc của gói không bỏ được, ô đánh dấu
// không đặt bắt buộc, kiểu ô theo kiểu trường. Thay đổi vào bản thiết kế của FormDesigner.tsx, lưu khi bấm "Lưu".

import { Button, Checkbox, Group, Paper, Select, Stack, Text, TextInput, Title } from "@mantine/core";
import { type Design, type Look, moveField, placeField, removeField, sectionsOf, setLook } from "./formDesign";

const WIDGET_LABELS: Record<string, string> = {
  text: "Một dòng",
  textarea: "Nhiều dòng",
  select: "Danh sách thả xuống",
  radio: "Nút chọn",
};

const NO_SECTION = "\u0000";

type Props = { design: Design; target?: string; onDesign: (design: Design) => void };

export function FormDesignProps({ design, target, onDesign }: Props) {
  const field = target ? design.fields[target] : undefined;
  if (!target || !field) {
    return (
      <Paper withBorder radius="md" p="sm" component="section" aria-label="Thuộc tính">
        <Text size="sm" c="dimmed">
          Chọn một trường trên biểu mẫu để đổi nhãn, gợi ý, bắt buộc, kiểu ô, phần và độ rộng.
        </Text>
      </Paper>
    );
  }
  const { look, base } = field;
  const placed = design.placed.includes(target);
  const set = (patch: Partial<Look>) => onDesign(setLook(design, target, patch));
  const sections = [...new Set(sectionsOf(design).map((section) => section.title))].filter((t) => t !== "");
  const requiredNote = base.required
    ? "Gói đặt bắt buộc; không bỏ được."
    : field.type === "boolean"
      ? "Ô đánh dấu không đặt bắt buộc được."
      : field.custom
        ? "Chỉ bắt buộc trên biểu mẫu này; muốn CSDL kiểm, đặt bắt buộc trong định nghĩa trường."
        : undefined;
  return (
    <Paper withBorder radius="md" p="sm" component="section" aria-label="Thuộc tính">
      <Stack gap="sm">
        <Title order={3} size="h5">
          {look.label}
        </Title>
        <TextInput label="Nhãn" value={look.label} onChange={(e) => set({ label: e.currentTarget.value })} />
        <TextInput
          label="Gợi ý"
          description="Một dòng hiện dưới nhãn"
          value={look.help}
          onChange={(e) => set({ help: e.currentTarget.value })}
        />
        <Checkbox
          label="Bắt buộc"
          description={requiredNote}
          checked={look.required}
          disabled={base.required || field.type === "boolean"}
          onChange={(e) => set({ required: e.currentTarget.checked })}
        />
        {field.widgets.length > 0 && (
          <Select
            label="Kiểu ô"
            data={field.widgets.map((widget) => ({ value: widget, label: WIDGET_LABELS[widget] ?? widget }))}
            value={look.widget}
            onChange={(value) => value && set({ widget: value })}
            allowDeselect={false}
          />
        )}
        {placed && (
          <>
            <Select
              label="Phần"
              data={[
                { value: NO_SECTION, label: "Không thuộc phần nào" },
                ...sections.map((title) => ({ value: title, label: title })),
              ]}
              value={look.section === "" ? NO_SECTION : look.section}
              onChange={(value) => {
                const section = value === NO_SECTION || value === null ? "" : value;
                // Sang phần khác thì đứng cuối phần đó.
                if (section !== look.section) onDesign(placeField(design, target, section, null));
              }}
              allowDeselect={false}
            />
            <Checkbox
              label="Nửa dòng"
              description="Hai trường nửa dòng liền nhau đứng chung một dòng"
              checked={look.width === "half"}
              onChange={(e) => set({ width: e.currentTarget.checked ? "half" : "full" })}
            />
            <Group gap="xs">
              <Button variant="default" size="xs" onClick={() => onDesign(moveField(design, target, -1))}>
                Lên
              </Button>
              <Button variant="default" size="xs" onClick={() => onDesign(moveField(design, target, 1))}>
                Xuống
              </Button>
              <Button
                variant="default"
                size="xs"
                color="red"
                disabled={look.required}
                onClick={() => onDesign(removeField(design, target))}
              >
                Bỏ khỏi biểu mẫu
              </Button>
            </Group>
          </>
        )}
      </Stack>
    </Paper>
  );
}
