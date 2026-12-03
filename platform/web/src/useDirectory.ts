// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Đọc danh bạ người dùng của đơn vị một lần cho cả trang (directory.ts): mọi nơi dùng cùng câu, cùng context nên urql
// gửi một truy vấn. `pause` để nơi không cần tên người (danh mục không có trường người) không gửi gì.

import { useMemo } from "react";
import { useQuery } from "urql";
import { DIRECTORY_QUERY, type Directory, type DirectoryData, directoryOf, EMPTY_DIRECTORY } from "./directory";

export function useDirectory(pause = false): Directory {
  const [{ data }] = useQuery<DirectoryData>({ query: DIRECTORY_QUERY, pause });
  return useMemo(() => (data ? directoryOf(data.core_users) : EMPTY_DIRECTORY), [data]);
}
