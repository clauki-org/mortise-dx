// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Ô tìm kiếm chung (ADR 0093): trên thanh trên cùng của Shell.tsx từ cỡ `md`, và đầu trang kết quả (SearchPage.tsx).
// Gửi là mở /search?q=<chữ>; trang kết quả mới gọi Hasura. Dưới cỡ `md` thanh trên không đủ chỗ cho ô gõ, nên chỉ có
// nút mở trang kết quả, ở đó có ô gõ.

import { ActionIcon, TextInput } from "@mantine/core";
import { IconSearch } from "@tabler/icons-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";
import { searchPath } from "./search";

type Props = { initial?: string; autoFocus?: boolean; width?: number | string };

export function SearchBox({ initial = "", autoFocus = false, width = 260 }: Props) {
  const [text, setText] = useState(initial);
  const navigate = useNavigate();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim() !== "") navigate(searchPath(text));
  };
  return (
    <search aria-label="Tìm kiếm chung" style={{ width, maxWidth: "100%" }}>
      <form onSubmit={submit}>
        <TextInput
          type="search"
          aria-label="Tìm trong mọi ứng dụng"
          placeholder="Tìm trong mọi ứng dụng"
          value={text}
          onChange={(event) => setText(event.currentTarget.value)}
          leftSection={<IconSearch size={16} aria-hidden />}
          autoFocus={autoFocus}
        />
      </form>
    </search>
  );
}

/** Nút mở trang kết quả ở màn hình hẹp. */
export function SearchLink() {
  return (
    <ActionIcon component={Link} to="/search" variant="subtle" size="lg" aria-label="Tìm kiếm">
      <IconSearch size={18} aria-hidden />
    </ActionIcon>
  );
}
