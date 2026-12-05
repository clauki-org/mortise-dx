// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung chat dùng chung của hai trợ lý: màn hình trợ lý hỏi đáp (Assistant*.tsx, ChatThread.tsx) và "Tạo ứng dụng bằng
// trợ lý" (PackageDraftPage.tsx). Thanh trên có tiêu đề và nút của màn hình; giữa là cột hội thoại cuộn riêng, rộng
// vừa đọc; ô nhập dính đáy; lịch sử ở khung bên phải, màn hẹp thì thành ngăn kéo. Các mảnh nhỏ (bong bóng câu hỏi, câu
// trả lời có biểu tượng, dòng đang trả lời, lời chào có câu gợi ý, ô nhập) cũng ở đây để hai màn hình giống nhau.

import { Drawer, Group, Loader, Text, Textarea, ThemeIcon, Title, UnstyledButton } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { IconArrowUp, IconPlayerStopFilled, IconSparkles } from "@tabler/icons-react";
import { createContext, type FormEvent, type KeyboardEvent, type ReactNode, useContext, useId } from "react";
import { useBlock } from "./blockContext";
import classes from "./ChatLayout.module.css";

/**
 * Nút của trang chứa khung chat, đặt cuối thanh trên cạnh nút của màn hình: nút "Chỉnh sửa" của quản trị org
 * (EditMode.tsx) nằm trong thanh này thay vì đứng một mình trên một thanh riêng, để lại một khoảng trống trên khung.
 */
export const ChatBarExtra = createContext<ReactNode>(null);

type HistoryPanel = { label: string; open: boolean; onClose: () => void; content: ReactNode };

type LayoutProps = {
  title: string;
  /** Nút của màn hình trên thanh trên: cuộc mới, mở lịch sử. */
  actions?: ReactNode;
  /** Tên vùng hội thoại cho trình đọc màn hình. */
  label: string;
  children: ReactNode;
  composer: ReactNode;
  /** Khung phụ bên phải cột hội thoại, ví dụ khung đọc tệp. */
  aside?: ReactNode;
  history?: HistoryPanel;
};

export function ChatLayout({ title, actions, label, children, composer, aside, history }: LayoutProps) {
  const inBlock = useBlock() !== null;
  // Cùng mốc với khung đọc tệp (PackageDraftFiles.module.css): hẹp hơn thì khung bên phải không còn chỗ cạnh cột chat.
  const narrow = useMediaQuery("(max-width: 62em)");
  const extra = useContext(ChatBarExtra);
  return (
    <div className={classes.viewport} data-block={inBlock || undefined}>
      <div className={classes.main}>
        <div className={classes.bar}>
          <Title order={inBlock ? 2 : 1} size="h4">
            {title}
          </Title>
          {extra ? (
            <Group gap="xs">
              {actions}
              {extra}
            </Group>
          ) : (
            actions
          )}
        </div>
        <section className={classes.thread} aria-label={label}>
          <div className={classes.column}>{children}</div>
        </section>
        <div className={classes.dock}>
          <div className={classes.column}>{composer}</div>
        </div>
      </div>
      {aside}
      {history?.open && !narrow && (
        <aside className={classes.history} aria-label={history.label}>
          {history.content}
        </aside>
      )}
      {history && narrow && (
        <Drawer opened={history.open} onClose={history.onClose} position="right" size="85%" title={history.label}>
          {history.content}
        </Drawer>
      )}
    </div>
  );
}

/** Tin của người hỏi: chữ thường trong bong bóng bên phải. */
export function UserBubble({ children }: { children: ReactNode }) {
  return <div className={classes.user}>{children}</div>;
}

/**
 * Câu trả lời bên trái cạnh biểu tượng nhỏ của trợ lý, có tên người nói để trình đọc màn hình biết ai trả lời. Bảng,
 * câu trích, mục "Chi tiết" và thẻ tệp nằm trong phần thân.
 */
export function AssistantMessage({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className={classes.reply}>
      <ThemeIcon variant="light" radius="xl" size={30} aria-hidden>
        <IconSparkles size={17} stroke={1.8} />
      </ThemeIcon>
      <div className={classes.replyBody}>
        <Text size="xs" fw={700} c="dimmed" mb={4}>
          {name}
        </Text>
        {children}
      </div>
    </div>
  );
}

/** Dòng đang trả lời trong luồng tin; `role="status"` để trình đọc màn hình báo mà không đọc lại cả cuộc. */
export function Typing({ children }: { children: ReactNode }) {
  return (
    <div role="status" style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <Loader size="sm" type="dots" aria-hidden />
      <Text c="dimmed">{children}</Text>
    </div>
  );
}

type WelcomeProps = { title: string; description?: ReactNode; children?: ReactNode };

/** Lời chào giữa cột khi chưa có tin nào, câu gợi ý (SuggestionChip) ngay dưới. */
export function ChatWelcome({ title, description, children }: WelcomeProps) {
  return (
    <div className={classes.welcome}>
      <Title order={2} fz={{ base: 24, sm: 30 }} lh={1.2}>
        {title}
      </Title>
      {description && (
        <Text c="dimmed" maw={640}>
          {description}
        </Text>
      )}
      {children && <div className={classes.chips}>{children}</div>}
    </div>
  );
}

type ChipProps = { children: string; disabled?: boolean; onClick: () => void };

/** Câu gợi ý dạng viên thuốc; tên của nút là đúng câu, để bấm bằng bàn phím và trình đọc màn hình đọc đủ. */
export function SuggestionChip({ children, disabled, onClick }: ChipProps) {
  return (
    <UnstyledButton className={classes.chip} disabled={disabled} onClick={onClick}>
      {children}
    </UnstyledButton>
  );
}

// Mantine tự đặt aria-describedby theo `description` của nó và đè giá trị truyền vào; lời gợi ý ở đây nằm dưới cả khung
// nhập nên nối bằng tay. InputBase nhận `withAria` nhưng kiểu của Textarea không khai, nên truyền qua một đối tượng.
const OWN_ARIA = { withAria: false };

type InputProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  /** Tên của ô cho trình đọc màn hình và e2e. */
  label: string;
  placeholder: string;
  /** Tên của nút gửi. */
  sendLabel: string;
  busy: boolean;
  /** Dòng nhạt dưới ô, nối vào ô bằng aria-describedby. */
  hint: ReactNode;
  inputId?: string;
  /** Có thì lúc đang chờ nút gửi thành nút dừng. */
  onStop?: () => void;
  /** Khóa nút gửi khi ô trống. */
  blockEmpty?: boolean;
};

/**
 * Ô nhập dùng chung: một ô bo tròn tự cao theo chữ, nút gửi tròn có biểu tượng nằm trong ô. Enter gửi, Shift+Enter
 * xuống dòng; bộ gõ tiếng Việt (Telex, VNI) dùng Enter để chốt chữ đang gõ, lúc đó không gửi.
 */
export function ChatInput(props: InputProps) {
  const { value, onChange, onSubmit, label, placeholder, sendLabel, busy, hint, inputId, onStop, blockEmpty } = props;
  const hintId = useId();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    onSubmit();
  };
  return (
    <form onSubmit={submit}>
      <div className={classes.composerRow}>
        <Textarea
          {...OWN_ARIA}
          id={inputId}
          aria-label={label}
          aria-describedby={hintId}
          placeholder={placeholder}
          variant="unstyled"
          size="md"
          value={value}
          onChange={(event) => onChange(event.currentTarget.value)}
          onKeyDown={onKeyDown}
          autosize
          minRows={1}
          maxRows={8}
          classNames={{ root: classes.inputRoot, input: classes.input }}
        />
        {busy && onStop ? (
          <UnstyledButton className={classes.send} aria-label="Dừng" onClick={onStop}>
            <IconPlayerStopFilled size={16} />
          </UnstyledButton>
        ) : (
          <UnstyledButton
            type="submit"
            className={classes.send}
            aria-label={sendLabel}
            disabled={busy || (blockEmpty && !value.trim())}
          >
            <IconArrowUp size={18} />
          </UnstyledButton>
        )}
      </div>
      <Text id={hintId} size="xs" c="dimmed" className={classes.hint}>
        {hint}
      </Text>
    </form>
  );
}
