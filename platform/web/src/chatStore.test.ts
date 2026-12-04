// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần thuần của chatStore.ts: chỉ giữ lượt đã có câu trả lời, giới hạn số cuộc, khóa theo người dùng, đọc dữ liệu hỏng
// không lỗi và đăng xuất xóa hết.

import { describe, expect, it } from "vitest";
import { clearChats, KEPT, readStore, type Store, saved, storeKey, turnsOf, writeStore } from "./chatStore";
import type { Turn } from "./chatThread";

class MemoryStorage implements Storage {
  private data = new Map<string, string>();
  get length() {
    return this.data.size;
  }
  clear() {
    this.data.clear();
  }
  getItem(key: string) {
    return this.data.get(key) ?? null;
  }
  key(index: number) {
    return [...this.data.keys()][index] ?? null;
  }
  removeItem(key: string) {
    this.data.delete(key);
  }
  setItem(key: string, value: string) {
    this.data.set(key, value);
  }
}

type T = Turn<{ question: string }, string>;
const answered = (id: number, question: string): T => ({ id, question, asked: { question }, answer: `đáp ${id}` });
const empty: Store<{ question: string }, string> = { current: null, conversations: [] };

describe("chatStore", () => {
  it("chỉ giữ lượt đã có câu trả lời, bỏ lượt đang chờ và lượt lỗi", () => {
    const turns: T[] = [
      answered(0, "một"),
      { id: 1, question: "hai", asked: { question: "hai" } },
      { id: 2, question: "ba", asked: { question: "ba" }, error: new Error("hỏng") },
    ];
    const store = saved(empty, "c1", turns);
    expect(store.current).toBe("c1");
    expect(turnsOf(store, "c1").map((turn) => turn.question)).toEqual(["một"]);
  });

  it("cuộc vừa ghi lên đầu, cuộc chưa có lượt nào không chiếm chỗ, giữ tối đa KEPT cuộc", () => {
    let store = empty;
    for (let index = 0; index < KEPT + 3; index++) store = saved(store, `c${index}`, [answered(0, `câu ${index}`)]);
    expect(store.conversations).toHaveLength(KEPT);
    expect(store.conversations[0]?.id).toBe(`c${KEPT + 2}`);
    store = saved(store, "c5", [answered(0, "câu 5"), answered(1, "câu tiếp")]);
    expect(store.conversations[0]?.id).toBe("c5");
    expect(store.conversations).toHaveLength(KEPT);
    store = saved(store, "moi", []);
    expect(store.current).toBe("moi");
    expect(store.conversations.some((conversation) => conversation.id === "moi")).toBe(false);
  });

  it("xem lại một cuộc không đổi giờ của nó; thêm câu thì đổi", () => {
    let store = saved(empty, "c1", [answered(0, "một")], 100);
    store = saved(store, "c1", [answered(0, "một")], 200);
    expect(store.conversations[0]?.at).toBe(100);
    store = saved(store, "c1", [answered(0, "một"), answered(1, "hai")], 300);
    expect(store.conversations[0]?.at).toBe(300);
  });

  it("khóa theo người dùng; dữ liệu hỏng thì coi như chưa lưu", () => {
    const storage = new MemoryStorage();
    writeStore(storeKey("sub-a", "kho.hoi"), saved(empty, "c1", [answered(0, "một")]), storage);
    expect(readStore(storeKey("sub-a", "kho.hoi"), storage).current).toBe("c1");
    expect(readStore(storeKey("sub-b", "kho.hoi"), storage)).toEqual(empty);
    storage.setItem(storeKey("sub-a", "kho.hoi"), "{không phải json");
    expect(readStore(storeKey("sub-a", "kho.hoi"), storage)).toEqual(empty);
  });

  it("đăng xuất xóa mọi cuộc của mọi người dùng, giữ khóa khác của trang", () => {
    const storage = new MemoryStorage();
    writeStore(storeKey("sub-a", "kho.hoi"), saved(empty, "c1", [answered(0, "một")]), storage);
    writeStore(storeKey("sub-b", "kho.hoi"), saved(empty, "c2", [answered(0, "hai")]), storage);
    storage.setItem("mortise.sidebar-width", "300");
    clearChats(storage);
    expect(storage.length).toBe(1);
    expect(storage.getItem("mortise.sidebar-width")).toBe("300");
  });
});
