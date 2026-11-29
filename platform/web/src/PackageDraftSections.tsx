// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần của kết quả soạn bản nháp cấu hình gói (ADR 0071) mà PackageDraftResult.tsx ghép lại: nhận xét của mô hình
// về nhu cầu, các mục bị tách ra vì còn lỗi, và thẻ một tệp kèm nút tải. Tách khỏi PackageDraftResult.tsx để mỗi tệp
// dưới khoảng 200 dòng. Mọi chữ của mô hình hiện như chữ thường.

import { Badge, Blockquote, Button, Code, Group, List, Paper, Stack, Text, Title } from "@mantine/core";
import { download } from "./CatalogExport";
import { type DraftConcern, type DraftFile, type DraftSetAside, downloadName } from "./packageDraft";

const CONCERN_KIND: Record<DraftConcern["kind"], string> = {
  unclear: "Chưa rõ",
  contradictory: "Mâu thuẫn",
};

export function Concerns({ concerns }: { concerns: DraftConcern[] }) {
  return (
    <Stack gap="sm">
      <Title order={2} size="h4">
        Chỗ nhu cầu chưa rõ hay mâu thuẫn
      </Title>
      {concerns.map((concern) => (
        <Paper key={`${concern.kind}/${concern.quotes.join("/")}`} withBorder radius="md" p="md">
          <Stack gap="xs">
            <Badge variant="light" color="yellow">
              {CONCERN_KIND[concern.kind]}
            </Badge>
            {concern.quotes.map((quote) => (
              <Blockquote key={quote} p="xs" cite="Đoạn trong nhu cầu">
                {quote}
              </Blockquote>
            ))}
            <LabelledText label="Giải thích của mô hình, chưa kiểm:" text={concern.explanation} />
          </Stack>
        </Paper>
      ))}
    </Stack>
  );
}

export function SetAside({ parts }: { parts: DraftSetAside[] }) {
  return (
    <Stack gap="sm">
      <Title order={2} size="h4">
        Phần đã tách ra vì còn lỗi
      </Title>
      {parts.map((part) => (
        <Paper key={part.item ?? part.files.map((file) => file.path).join("/")} withBorder radius="md" p="md">
          <Stack gap="xs">
            <SetAsideTitle part={part} />
            <List size="sm" spacing={4}>
              {part.reasons.map((reason) => (
                <List.Item key={reason}>{reason}</List.Item>
              ))}
            </List>
            {part.files.map((file) => (
              <FileCard key={file.path} file={file} />
            ))}
          </Stack>
        </Paper>
      ))}
    </Stack>
  );
}

function SetAsideTitle({ part }: { part: DraftSetAside }) {
  if (part.item === null) return <Text fw={600}>Tệp không thuộc mục nào</Text>;
  return (
    <Text fw={600}>
      Mục <Code>{part.item}</Code>
      {part.component && (
        <>
          {" "}
          dùng <Code>{part.component}</Code>
        </>
      )}
    </Text>
  );
}

export function FileCard({ file }: { file: DraftFile }) {
  const save = () => download(new Blob([file.content], { type: "application/yaml" }), downloadName(file.path));
  return (
    <Paper component="section" withBorder radius="md" p="md" aria-label={file.path}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" gap="sm">
          <Group gap="xs" miw={0}>
            <Code>{file.path}</Code>
            {file.component && <Badge variant="light">{file.component}</Badge>}
          </Group>
          <Button variant="default" size="compact-sm" aria-label={`Tải tệp ${file.path}`} onClick={save}>
            Tải tệp
          </Button>
        </Group>
        <Code block>{file.content}</Code>
      </Stack>
    </Paper>
  );
}

export function LabelledText({ label, text }: { label: string; text: string }) {
  return (
    <Text size="sm">
      <Text span fw={600}>
        {label}{" "}
      </Text>
      {text}
    </Text>
  );
}
