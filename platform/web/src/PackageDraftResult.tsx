// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Câu trả lời của trợ lý cho một lần soạn bản nháp cấu hình gói (ADR 0071), viết cho người dùng phổ thông: lời mô
// hình tự viết cho đúng điều người dùng vừa nói (PackageDraftMessage.tsx), hay câu của giao diện khi không có lời
// dùng được; các tệp đã tạo (PackageDraftFiles.tsx); rồi nút tải tệp và nút sửa nhanh. Người dùng không cần biết
// kỹ thuật, nên lỗi khi kiểm, phần bị tách ra và lập luận chi tiết không hiện; chúng vẫn có trong phản hồi của API.
// PackageDraftChat.tsx gọi; tách ra để PackageDraftResult.test.tsx dựng mà không cần trình duyệt.

import { Button, Stack, Text } from "@mantine/core";
import { IconBulb, IconDownload } from "@tabler/icons-react";
import { kindOf } from "./appNav";
import classes from "./PackageDraft.module.css";
import { FileList, type FileViewing, saveFile } from "./PackageDraftFiles";
import { Message } from "./PackageDraftMessage";
import { type DraftConcern, draftModelLine, type PackageDraft } from "./packageDraft";

// Câu của giao diện cho từng kết quả, vì lý do của dịch vụ nhắc tên trường và tệp.
// Dịch vụ không trả lời của mô hình cho hai kết quả này, vì lời viết trước bước kiểm có thể nói bản nháp đã xong.
const STATUS: Record<PackageDraft["outcome"], string | null> = {
  drafted: null,
  partial: "Một vài màn hình còn lỗi nên đã để riêng; các màn hình còn lại dùng được.",
  invalid: "Bản nháp còn lỗi ở phần khung chung, cần bộ phận kỹ thuật sửa trước khi dùng.",
  refused: null,
};

// Bản nháp chỉ có cấu hình màn hình, chưa có phần lưu dữ liệu (ADR 0071); giao diện tự nói dưới nút tải, như một
// gợi ý việc làm tiếp, vì lời của mô hình có thể không nhắc, và không ai được tưởng tải về là cài được ngay.
const NEXT_STEP =
  "Tải các tệp này rồi gửi cho bộ phận kỹ thuật: họ thêm phần lưu dữ liệu và cài ứng dụng cho bạn dùng.";

// Nút sửa nhanh chỉ điền đầu câu vào ô nhập: một nhãn ngắn không đủ để soạn lại, người dùng gõ tiếp phần còn lại.
export const QUICK_EDITS = [
  { label: "Thêm trường dữ liệu", text: "Thêm trường dữ liệu: " },
  { label: "Thêm người duyệt", text: "Thêm người duyệt: " },
  { label: "Sửa quy trình duyệt", text: "Sửa quy trình duyệt: " },
];

type Props = { draft: PackageDraft; onPick?: (text: string) => void; viewing?: FileViewing };

export function PackageDraftResult({ draft, onPick, viewing }: Props) {
  const reply = draft.reply ?? null;
  const missed = reply ? unmentioned(reply, draft) : [];
  return (
    <Stack gap="md">
      {reply ? <Message text={reply} /> : <Fallback draft={draft} />}
      {/* Chỗ chưa rõ đã qua bước kiểm không được lọt mất: lời của mô hình không trích đủ các đoạn đó thì hiện
          thêm ngay dưới lời; trích rồi thì thôi, cho khỏi lặp. */}
      {missed.length > 0 && <Concerns concerns={missed} />}
      {draft.files.length > 0 && (
        <>
          <FileList draft={draft} viewing={viewing} />
          <div className={classes.footer}>
            <Button leftSection={<IconDownload size={16} aria-hidden />} onClick={() => saveAll(draft)}>
              Tải tệp cấu hình ({draft.files.length})
            </Button>
            <div className={classes.hint}>
              <IconBulb size={18} stroke={1.8} aria-hidden className={classes.hintIcon} />
              <Text size="sm">{NEXT_STEP}</Text>
            </div>
          </div>
        </>
      )}
      {/* Nói mô hình nào soạn và nhu cầu đã đi đâu (máy chủ hay API ngoài), để quản trị viên biết dữ liệu rời
          máy chủ hay không (ADR 0021). */}
      <Text size="xs" c="dimmed">
        {draftModelLine(draft)}
      </Text>
      {draft.outcome !== "refused" && onPick && (
        <div className={classes.chips}>
          {QUICK_EDITS.map((edit) => (
            <button key={edit.label} type="button" className={classes.chip} onClick={() => onPick(edit.text)}>
              {edit.label}
            </button>
          ))}
        </div>
      )}
    </Stack>
  );
}

/** Câu của giao diện khi mô hình không viết lời dùng được, hay bản nháp còn lỗi nên lời đó bị bỏ. */
function Fallback({ draft }: { draft: PackageDraft }) {
  const status = STATUS[draft.outcome];
  return (
    <>
      <Text>{opening(draft)}</Text>
      {draft.concerns.length > 0 && <Concerns concerns={draft.concerns} />}
      {status && <Text>{status}</Text>}
    </>
  );
}

/** Nhận xét về nhu cầu mà lời của mô hình chưa trích đủ đoạn. */
function unmentioned(reply: string, draft: PackageDraft) {
  return draft.concerns.filter((concern) => !concern.quotes.every((quote) => reply.includes(quote)));
}

function opening(draft: PackageDraft): string {
  if (draft.outcome === "refused") {
    return draft.concerns.length > 0
      ? "Mình chưa soạn vì mô tả còn chỗ cần bạn nói rõ hơn; bạn sửa lại rồi gửi tiếp nhé."
      : "Mình chưa soạn được: các màn hình hiện có chưa làm được nhu cầu này. Thử mô tả dữ liệu cần lưu, ai nhập, " +
          "ai duyệt và cần xem số liệu gì.";
  }
  const kinds = [...new Set(draft.choices.map((choice) => kindOf(choice.component)))];
  const screens = kinds.length > 0 ? `, gồm ${kinds.join(", ").toLowerCase()}` : "";
  const concerns = draft.concerns.length > 0 ? " Còn vài chỗ cần bạn nói rõ thêm:" : "";
  return `Mình đã soạn bản nháp ${draft.choices.length} màn hình${screens}.${concerns}`;
}

// Mỗi nhận xét là một câu như trong tin nhắn: đoạn người dùng đã viết trong ngoặc kép, rồi lời giải thích; không
// thẻ, nhãn hay khung trích.
function Concerns({ concerns }: { concerns: DraftConcern[] }) {
  return (
    <ul className={classes.replyList}>
      {concerns.map((concern) => (
        <li key={`${concern.kind}/${concern.quotes.join("/")}`}>
          {concern.kind === "contradictory" ? "Hai chỗ " : "Chỗ "}
          {concern.quotes.map((quote) => `“${quote}”`).join(" và ")}: {concern.explanation}
        </li>
      ))}
    </ul>
  );
}

function saveAll(draft: PackageDraft) {
  for (const file of draft.files) saveFile(file);
}
