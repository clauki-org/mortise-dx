// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tùy chọn của thư viện yaml để đọc, ghi tệp cấu hình giao diện (configTransfer.ts, configTransferCheck.ts) theo cùng
// luật với PyYAML, thư viện của scripts/preset-config.py. Cả hai theo YAML 1.1 (`yes`, `on` là true), nhưng bản 1.1 của
// thư viện yaml coi thêm `y`, `n` là true, false và `1e3` là số, còn PyYAML coi là chữ. Không chỉnh thì lựa chọn
// `[Y, N]` do máy chủ xuất thành true, false khi nhập trên trang và bị từ chối, và tệp trang xuất đặt nháy chỗ PyYAML
// không đặt.

import type { SchemaOptions } from "yaml";

const BOOL = "tag:yaml.org,2002:bool";
const PY_TRUE = /^(?:[Yy]es|YES|[Tt]rue|TRUE|[Oo]n|ON)$/;
const PY_FALSE = /^(?:[Nn]o|NO|[Ff]alse|FALSE|[Oo]ff|OFF)$/;
// Số mũ của PyYAML cần dấu chấm và dấu của số mũ: 1.5e+3 là số, 1e3 là chữ.
const PY_FLOAT_EXP = /^[-+]?(?:[0-9][0-9_]*\.[0-9_]*|\.[0-9_]+)[eE][-+][0-9]+$/;

type Tags = Exclude<SchemaOptions["customTags"], undefined | null>;
type TagList = Extract<Tags, unknown[]>;

function pythonTags(tags: TagList): TagList {
  return tags.map((tag) => {
    if (typeof tag !== "object" || !("test" in tag) || !tag.test) return tag;
    if (tag.tag === BOOL) return { ...tag, test: tag.identify?.(true) ? PY_TRUE : PY_FALSE };
    if (/\[eE\]/.test(String(tag.test))) return { ...tag, test: PY_FLOAT_EXP };
    return tag;
  }) as TagList;
}

export const YAML_11 = { version: "1.1", customTags: pythonTags } as const;
