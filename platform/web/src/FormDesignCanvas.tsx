// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Hai ô kéo thả của trình thiết kế biểu mẫu (ADR 0096): "Trường có thể thêm" và khung biểu mẫu chia theo phần. Kéo
// thả bằng @dnd-kit (chuột, cảm ứng, và bàn phím: phím cách nhấc, mũi tên di chuyển, phím cách thả); mỗi thẻ còn có
// nút Lên, Xuống, Thêm để làm cùng việc mà không cần kéo. Mọi thao tác đổi bản thiết kế qua hàm thuần ở formDesign.ts;
// FormDesigner.tsx giữ trạng thái và đặt hai ô này cạnh ô thuộc tính.

import {
  type Announcements,
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  PointerSensor,
  useDroppable,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { ActionIcon, Badge, Button, Group, Paper, Stack, Text, TextInput, Title } from "@mantine/core";
import { IconArrowDown, IconArrowUp, IconGripVertical } from "@tabler/icons-react";
import { type ReactNode, useState } from "react";
import {
  addSection,
  type Design,
  dropOn,
  moveField,
  placeField,
  removeField,
  renameSection,
  sectionsOf,
} from "./formDesign";

const AVAILABLE = "available";
const sectionId = (index: number) => `section:${index}`;

type Props = {
  design: Design;
  selected?: string;
  onDesign: (design: Design) => void;
  onSelect: (target: string) => void;
  /** Ô thuộc tính, đặt trong cùng vùng kéo thả để bố cục ba cột do nơi gọi quyết định */
  children: (available: ReactNode, canvas: ReactNode) => ReactNode;
};

/** Lời đọc cho trình đọc màn hình bằng tiếng Việt; mặc định của thư viện là tiếng Anh. */
function announcements(nameOf: (id: string | number) => string): Announcements {
  return {
    onDragStart: ({ active }) => `Đã nhấc trường ${nameOf(active.id)}.`,
    onDragOver: ({ active, over }) =>
      over ? `Trường ${nameOf(active.id)} đang ở ${nameOf(over.id)}.` : `Trường ${nameOf(active.id)} ở ngoài vùng thả.`,
    onDragEnd: ({ active, over }) =>
      over ? `Đã thả trường ${nameOf(active.id)} ở ${nameOf(over.id)}.` : `Đã thả trường ${nameOf(active.id)}.`,
    onDragCancel: ({ active }) => `Đã hủy kéo trường ${nameOf(active.id)}.`,
  };
}

const INSTRUCTIONS = {
  draggable:
    "Nhấn phím cách hay Enter để nhấc trường, phím mũi tên để di chuyển, phím cách hay Enter để thả, Esc để hủy.",
};

export function FormDesignCanvas({ design, selected, onDesign, onSelect, children }: Props) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const sections = sectionsOf(design);
  const nameOf = (id: string | number) => {
    const key = String(id);
    if (key === AVAILABLE) return "danh sách trường có thể thêm";
    if (key.startsWith("section:")) return `phần ${sections[Number(key.slice(8))]?.title || "không tên"}`;
    return `"${design.fields[key]?.look.label ?? key}"`;
  };
  const drop = ({ active, over }: DragEndEvent) => {
    if (!over) return;
    const target = String(active.id);
    const at = String(over.id);
    if (at === AVAILABLE || design.available.includes(at)) onDesign(removeField(design, target));
    else if (at.startsWith("section:"))
      onDesign(placeField(design, target, sections[Number(at.slice(8))]?.title ?? "", null));
    else onDesign(dropOn(design, target, at));
    onSelect(target);
  };
  const available = (
    <DropZone id={AVAILABLE} label="Trường có thể thêm">
      <SortableContext id={AVAILABLE} items={design.available}>
        {design.available.length === 0 && (
          <Text size="sm" c="dimmed">
            Mọi trường đã ở trên biểu mẫu.
          </Text>
        )}
        {design.available.map((target) => (
          <FieldCard key={target} design={design} target={target} selected={selected} onSelect={onSelect}>
            <Button size="compact-xs" variant="light" onClick={() => onDesign(placeField(design, target, "", null))}>
              Thêm
            </Button>
          </FieldCard>
        ))}
      </SortableContext>
    </DropZone>
  );
  const canvas = (
    <Stack gap="sm">
      {sections.map((section, index) => (
        <DropZone key={sectionId(index)} id={sectionId(index)} label={section.title || "Không thuộc phần nào"}>
          {section.title !== "" && (
            <SectionName
              key={section.title}
              title={section.title}
              onRename={(to) => onDesign(renameSection(design, section.title, to))}
            />
          )}
          <SortableContext id={sectionId(index)} items={section.targets}>
            {section.targets.length === 0 && (
              <Text size="sm" c="dimmed">
                Kéo trường vào đây, hay chọn phần này ở ô "Phần" của trường.
              </Text>
            )}
            {section.targets.map((target) => (
              <FieldCard key={target} design={design} target={target} selected={selected} onSelect={onSelect}>
                <ActionIcon
                  variant="subtle"
                  aria-label={`Đưa "${design.fields[target]?.look.label}" lên`}
                  onClick={() => onDesign(moveField(design, target, -1))}
                >
                  <IconArrowUp size={16} />
                </ActionIcon>
                <ActionIcon
                  variant="subtle"
                  aria-label={`Đưa "${design.fields[target]?.look.label}" xuống`}
                  onClick={() => onDesign(moveField(design, target, 1))}
                >
                  <IconArrowDown size={16} />
                </ActionIcon>
              </FieldCard>
            ))}
          </SortableContext>
        </DropZone>
      ))}
      <NewSection onAdd={(title) => onDesign(addSection(design, title))} />
    </Stack>
  );
  return (
    <DndContext
      sensors={sensors}
      onDragEnd={drop}
      accessibility={{ announcements: announcements(nameOf), screenReaderInstructions: INSTRUCTIONS }}
    >
      {children(available, canvas)}
    </DndContext>
  );
}

function DropZone({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  const { setNodeRef, isOver } = useDroppable({ id });
  return (
    <Paper
      ref={setNodeRef}
      component="section"
      aria-label={label}
      withBorder
      radius="md"
      p="sm"
      bg={isOver ? "var(--mantine-color-default-hover)" : undefined}
    >
      <Stack gap="xs">{children}</Stack>
    </Paper>
  );
}

type CardProps = {
  design: Design;
  target: string;
  selected?: string;
  onSelect: (t: string) => void;
  children: ReactNode;
};

/** Thẻ của một trường: tay nắm để kéo, nhãn bấm để chọn, và nút của nơi đặt thẻ. */
function FieldCard({ design, target, selected, onSelect, children }: CardProps) {
  const { attributes, listeners, setNodeRef, transform, transition } = useSortable({ id: target });
  const field = design.fields[target];
  if (!field) return null;
  const tags = [
    field.look.required && "bắt buộc",
    field.look.width === "half" && "nửa dòng",
    field.custom && "tùy chỉnh",
  ];
  return (
    <Paper
      ref={setNodeRef}
      withBorder
      radius="sm"
      px="xs"
      py={4}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      bd={selected === target ? "2px solid var(--mantine-primary-color-filled)" : undefined}
    >
      <Group gap="xs" wrap="nowrap">
        <ActionIcon
          variant="subtle"
          color="gray"
          aria-label={`Kéo "${field.look.label}"`}
          {...attributes}
          {...listeners}
        >
          <IconGripVertical size={16} />
        </ActionIcon>
        <Button
          variant="subtle"
          size="compact-sm"
          justify="flex-start"
          style={{ flex: 1, minWidth: 0 }}
          aria-pressed={selected === target}
          onClick={() => onSelect(target)}
        >
          {field.look.label}
        </Button>
        {tags.filter(Boolean).map((tag) => (
          <Badge key={String(tag)} size="xs" variant="light">
            {tag}
          </Badge>
        ))}
        {children}
      </Group>
    </Paper>
  );
}

function SectionName({ title, onRename }: { title: string; onRename: (to: string) => void }) {
  const [draft, setDraft] = useState(title);
  return (
    <Group gap="xs" align="flex-end">
      <Title order={3} size="h5" style={{ flex: 1 }}>
        {title}
      </Title>
      <TextInput
        size="xs"
        label="Đổi tên phần"
        value={draft}
        onChange={(event) => setDraft(event.currentTarget.value)}
        onBlur={() => onRename(draft)}
      />
    </Group>
  );
}

function NewSection({ onAdd }: { onAdd: (title: string) => void }) {
  const [title, setTitle] = useState("");
  return (
    <Group gap="xs" align="flex-end">
      <TextInput
        label="Tên phần mới"
        value={title}
        onChange={(event) => setTitle(event.currentTarget.value)}
        style={{ flex: 1 }}
      />
      <Button
        variant="default"
        onClick={() => {
          onAdd(title);
          setTitle("");
        }}
        disabled={title.trim() === ""}
      >
        Thêm phần
      </Button>
    </Group>
  );
}
