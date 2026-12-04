// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Giữ các lượt hỏi, đáp của màn hình trợ lý để mở lại được cuộc hội thoại cũ (ADR 0101). Trí nhớ ở dịch vụ chỉ có câu
// hỏi, không có câu trả lời; câu trả lời chỉ nằm ở đây, trong bộ nhớ phiên (sessionStorage) của thẻ trình duyệt đang
// mở. Bộ nhớ phiên mất khi đóng thẻ, khóa theo `sub` của người đăng nhập và bị xóa khi đăng xuất, nên người dùng sau
// trên cùng máy không đọc được câu trả lời, kể cả dòng dữ liệu, của người trước. useSavedThread nối nó với useThread.

import { useEffect, useRef, useState } from "react";
import { conversationId } from "./assistantMemory";
import { type Turn, useThread } from "./chatThread";
import { useSession } from "./session";

const PREFIX = "mortise.chat.";

/** Số cuộc hội thoại giữ cho mỗi màn hình; cuộc cũ hơn bị bỏ để bộ nhớ phiên (vài MB) không đầy. */
export const KEPT = 10;

/** `at`: lúc ghi lần cuối (mili giây), để xếp cùng các cuộc dịch vụ nhớ. */
export type Saved<Asked, Answer> = { id: string; at: number; turns: Turn<Asked, Answer>[] };
/** `current`: cuộc đang mở lần trước, để quay lại màn hình thì thấy đúng cuộc đó; `conversations`: mới nhất trước. */
export type Store<Asked, Answer> = { current: string | null; conversations: Saved<Asked, Answer>[] };

export const storeKey = (sub: string, scope: string) => `${PREFIX}${sub}.${scope}`;

// Không có bộ nhớ phiên (dựng trang ngoài trình duyệt khi kiểm thử) thì như bộ nhớ bị chặn.
const session = (): Storage | undefined => (typeof sessionStorage === "undefined" ? undefined : sessionStorage);

const empty = <Asked, Answer>(): Store<Asked, Answer> => ({ current: null, conversations: [] });

/** Bộ nhớ bị chặn (cửa sổ riêng tư, chính sách trình duyệt) hay dữ liệu hỏng thì coi như chưa lưu gì, không lỗi. */
export function readStore<Asked, Answer>(key: string, storage = session()): Store<Asked, Answer> {
  try {
    const parsed = JSON.parse(storage?.getItem(key) ?? "null");
    return parsed && Array.isArray(parsed.conversations) ? parsed : empty();
  } catch {
    return empty();
  }
}

/** Ghi lỗi (đầy bộ nhớ) thì bỏ qua: mở lại cuộc cũ là tiện ích, không được làm hỏng câu hỏi đang hỏi. */
export function writeStore<Asked, Answer>(key: string, store: Store<Asked, Answer>, storage = session()) {
  try {
    storage?.setItem(key, JSON.stringify(store));
  } catch {
    // Không chặn màn hình.
  }
}

/**
 * Ghi các lượt của cuộc `id` lên đầu danh sách và đặt nó là cuộc đang mở. Chỉ giữ lượt đã có câu trả lời: lượt đang
 * chờ mở lại sẽ chờ mãi, lượt lỗi mang đối tượng lỗi không chuyển thành JSON được. Cuộc chưa có lượt nào không chiếm
 * chỗ trong danh sách.
 */
export function saved<Asked, Answer>(
  store: Store<Asked, Answer>,
  id: string,
  turns: Turn<Asked, Answer>[],
  at = Date.now(),
): Store<Asked, Answer> {
  const answered = turns.filter((turn) => "answer" in turn && !("error" in turn));
  const before = store.conversations.find((conversation) => conversation.id === id);
  const others = store.conversations.filter((conversation) => conversation.id !== id);
  // Lượt không đổi (mở lại, quay lại trang) thì giữ giờ cũ: cuộc chỉ được xem lại không nhảy lên đầu lịch sử.
  const unchanged = before && before.turns.length === answered.length;
  const entry = { id, at: unchanged ? before.at : at, turns: answered };
  const conversations = answered.length > 0 ? [entry, ...others] : others;
  return { current: id, conversations: conversations.slice(0, KEPT) };
}

export const turnsOf = <Asked, Answer>(store: Store<Asked, Answer>, id: string) =>
  store.conversations.find((conversation) => conversation.id === id)?.turns ?? [];

/** Xóa mọi cuộc hội thoại đã giữ trên thẻ này, của mọi người dùng; gọi khi đăng xuất. */
export function clearChats(storage = session()) {
  if (!storage) return;
  try {
    const keys = Array.from({ length: storage.length }, (_, index) => storage.key(index));
    for (const key of keys) if (key?.startsWith(PREFIX)) storage.removeItem(key);
  } catch {
    // Bộ nhớ bị chặn thì cũng không có gì để xóa.
  }
}

/**
 * Cuộc hội thoại của một màn hình trợ lý (`scope`: gói và mục), mở lại được. Mở màn hình thì tiếp cuộc đang mở lần
 * trước trên thẻ này; `resume` mở một cuộc cũ: lượt đã giữ thì hiện lại, không giữ (thẻ khác, đã đóng thẻ) thì màn hình
 * trống nhưng câu hỏi tiếp vẫn đi cùng mã cuộc cũ, nên dịch vụ hiểu theo các câu đã hỏi.
 */
export function useSavedThread<Asked extends { question: string }, Answer>(
  scope: string,
  ask: (asked: Asked, conversation: string) => Promise<Answer>,
) {
  const { user } = useSession();
  const key = storeKey(user.profile.sub, scope);
  const [conversation, setConversation] = useState(() => readStore(key).current ?? conversationId());
  // Câu hỏi đọc mã cuộc lúc gửi: đổi cuộc rồi hỏi ngay thì câu đó thuộc cuộc mới, không thuộc cuộc mà hàm hỏi đã bắt.
  const current = useRef(conversation);
  const thread = useThread<Asked, Answer>(
    (asked) => ask(asked, current.current),
    () => turnsOf(readStore<Asked, Answer>(key), conversation),
  );
  useEffect(() => {
    writeStore(key, saved(readStore<Asked, Answer>(key), conversation, thread.turns));
  }, [key, conversation, thread.turns]);
  const open = (id: string) => {
    current.current = id;
    setConversation(id);
    thread.reset(turnsOf(readStore<Asked, Answer>(key), id));
  };
  return {
    conversation,
    thread,
    /** Các cuộc thẻ này còn giữ, kể cả cuộc dịch vụ không nhớ (chỉ bấm câu mẫu, trí nhớ ở dịch vụ tắt). */
    saved: () => readStore<Asked, Answer>(key).conversations,
    restart: () => open(conversationId()),
    resume: open,
    /** Xóa lịch sử: bỏ mọi cuộc đã giữ của màn hình này rồi mở cuộc mới. */
    forget: () => {
      writeStore(key, empty());
      open(conversationId());
    },
  };
}
