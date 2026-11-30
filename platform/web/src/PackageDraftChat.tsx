// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần của khung chat soạn bản nháp cấu hình gói (ADR 0071) mà PackageDraftPage.tsx ghép lại: tin của người gửi,
// câu trả lời của trợ lý (bản nháp, hay lỗi viết như một câu trả lời) và khung soạn tin. Mọi chữ của người gửi và của
// mô hình hiện như chữ thường.

import { Alert, Group, Loader, Text, Textarea, UnstyledButton } from "@mantine/core";
import { IconArrowUp, IconPlayerStopFilled } from "@tabler/icons-react";
import type { FormEvent, KeyboardEvent } from "react";
import { ApiError } from "./api";
import { useBranding } from "./branding";
import { errorText } from "./errorText";
import classes from "./PackageDraft.module.css";
import type { FileViewing } from "./PackageDraftFiles";
import { PackageDraftResult } from "./PackageDraftResult";
import type { PackageDraft } from "./packageDraft";

// Hai đường tới hạn mức: cổng chặn vì gửi quá nhiều (429), và API mô hình hết hạn mức mà dịch vụ trợ lý báo bằng 503
// cùng câu có chữ "hạn mức" (platform/services/assistant/app/providers.py). 503 đó cũng dùng cho mô hình quá tải, nên
// chỉ phân biệt được bằng câu; đổi câu bên dịch vụ thì đổi cả kiểm thử ở PackageDraftChat.test.tsx.
export function hitLimit(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false;
  return error.status === 429 || (error.status === 503 && error.message.includes("hạn mức"));
}

export type Turn = { id: number; text: string } & (
  | { state: "pending" }
  | { state: "done"; draft: PackageDraft }
  | { state: "failed"; error: unknown }
  | { state: "stopped" }
);

// onPick chỉ có ở lượt cuối: nút sửa nhanh dưới câu trả lời cũ sửa nhầm lên bản nháp đã bị thay.
type TurnProps = { turn: Turn; onPick?: (text: string) => void; viewing: FileViewing };

export function TurnView({ turn, onPick, viewing }: TurnProps) {
  const { assistantName } = useBranding();
  return (
    <>
      <div className={classes.user}>{turn.text}</div>
      <div className={classes.assistant}>
        <Text size="sm" fw={600} c="dimmed" mb={4}>
          {assistantName}
        </Text>
        <Reply turn={turn} onPick={onPick} viewing={viewing} />
      </div>
    </>
  );
}

function Reply({ turn, onPick, viewing }: TurnProps) {
  const { assistantName } = useBranding();
  if (turn.state === "pending") {
    // Dịch vụ chưa báo tiến độ từng bước, nên chỉ nói đang làm gì; không giả các bước bằng đồng hồ.
    return (
      <Group gap="sm" role="status" wrap="nowrap">
        <Loader size="sm" type="dots" aria-hidden />
        <Text c="dimmed">{assistantName} đang soạn câu trả lời…</Text>
      </Group>
    );
  }
  if (turn.state === "stopped") return <Text>Đã dừng. Sửa mô tả rồi gửi lại khi bạn sẵn sàng.</Text>;
  if (turn.state === "done") return <PackageDraftResult draft={turn.draft} onPick={onPick} viewing={viewing} />;
  const { text } = errorText(turn.error);
  // Chạm hạn mức là việc người gửi phải chờ, không gửi lại ngay được, nên mới tách thành khung đỏ; lỗi khác là một
  // câu trả lời bình thường kèm cách làm tiếp.
  if (hitLimit(turn.error)) {
    return (
      <Alert color="red" title="Đã chạm hạn mức">
        {text}
      </Alert>
    );
  }
  return <Text>Chưa soạn được bản nháp. {text}</Text>;
}

type ComposerProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  busy: boolean;
  followUp: boolean;
  inputId: string;
};

export function Composer({ value, onChange, onSubmit, onStop, busy, followUp, inputId }: ComposerProps) {
  const { assistantName } = useBranding();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };
  // Enter gửi, Shift+Enter xuống dòng, như các khung chat; đang gõ dở bằng bộ gõ tiếng Việt thì Enter là chọn chữ.
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      onSubmit();
    }
  };
  return (
    <form onSubmit={submit}>
      <div className={classes.composerRow}>
        <Textarea
          id={inputId}
          aria-label="Bạn muốn ứng dụng làm gì?"
          placeholder={followUp ? "Bổ sung hay sửa mô tả" : `Nhắn cho ${assistantName}`}
          variant="unstyled"
          size="md"
          value={value}
          onChange={(event) => onChange(event.currentTarget.value)}
          onKeyDown={onKeyDown}
          autosize
          minRows={1}
          maxRows={6}
          classNames={{ root: classes.inputRoot, input: classes.input }}
        />
        {/* Đang soạn thì nút gửi thành nút dừng hình vuông, cùng chỗ và cùng cỡ. */}
        {busy ? (
          <UnstyledButton className={classes.send} aria-label="Dừng" onClick={onStop}>
            <IconPlayerStopFilled size={16} />
          </UnstyledButton>
        ) : (
          <UnstyledButton type="submit" className={classes.send} aria-label="Gửi" disabled={!value.trim()}>
            <IconArrowUp size={18} />
          </UnstyledButton>
        )}
      </div>
    </form>
  );
}
