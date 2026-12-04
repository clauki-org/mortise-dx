// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Câu trả lời của trợ lý cho một lần soạn bản nháp gói (ADR 0115), viết cho người dùng phổ thông: lời mô hình tự viết
// cho đúng điều người dùng vừa nói (PackageDraftMessage.tsx), hay câu của giao diện khi không có lời dùng được; tệp
// model.yaml đã tạo (PackageDraftFiles.tsx); phần nhu cầu mà bản nháp chưa có; rồi nút tải tệp, cách cài và nút sửa
// nhanh. Người dùng không cần biết kỹ thuật, nên lỗi khi kiểm không hiện; chúng vẫn có trong phản hồi của API.
// PackageDraftChat.tsx gọi; tách ra để PackageDraftResult.test.tsx dựng mà không cần trình duyệt.

import { Button, Code, Stack, Text } from "@mantine/core";
import { IconBulb, IconDownload } from "@tabler/icons-react";
import classes from "./PackageDraft.module.css";
import { FileList, type FileViewing, saveFile } from "./PackageDraftFiles";
import { Message } from "./PackageDraftMessage";
import { type DraftConcern, type DraftGap, draftModelLine, type PackageDraft } from "./packageDraft";

// Câu của giao diện cho từng kết quả, vì lý do của dịch vụ nhắc tên tệp và lệnh. Dịch vụ không trả lời của mô hình khi
// bản nháp còn lỗi, vì lời viết trước bước kiểm có thể nói bản nháp đã xong.
const STATUS: Record<PackageDraft["outcome"], string | null> = {
  drafted: null,
  invalid: "Bản nháp còn lỗi nên chưa cài được; bộ phận kỹ thuật cần sửa trước khi cài.",
  refused: null,
};

// Nút sửa nhanh chỉ điền đầu câu vào ô nhập: một nhãn ngắn không đủ để soạn lại, người dùng gõ tiếp phần còn lại. Chỉ
// gợi ý điều mô hình dữ liệu làm được; quy trình duyệt nằm ngoài bản nháp (ADR 0115).
export const QUICK_EDITS = [
  { label: "Thêm trường dữ liệu", text: "Thêm trường dữ liệu: " },
  { label: "Đổi người được xem, sửa", text: "Đổi người được xem, sửa: " },
  { label: "Thêm số liệu thống kê", text: "Thêm số liệu thống kê: " },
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
      {draft.files.length > 0 && <FileList draft={draft} viewing={viewing} />}
      {draft.outcome !== "refused" && draft.to_write.length > 0 && <Gaps gaps={draft.to_write} />}
      {draft.files.length > 0 && (
        <div className={classes.footer}>
          <Button leftSection={<IconDownload size={16} aria-hidden />} onClick={() => saveAll(draft)}>
            Tải tệp mô hình dữ liệu
          </Button>
          {/* Cách cài chỉ hiện khi bản nháp qua bước kiểm: bản còn lỗi thì bộ sinh từ chối. */}
          {draft.outcome === "drafted" && draft.package && <NextStep packageId={draft.package} />}
        </div>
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

/**
 * Việc làm tiếp dưới nút tải, có đúng mã gói: tệp tải về chưa tự cài, và người nhận tệp cần biết đặt tệp ở đâu, chạy
 * lệnh nào. Lệnh để ở dạng mã cho dễ chép.
 */
function NextStep({ packageId }: { packageId: string }) {
  return (
    <div className={classes.hint} data-next-step>
      <IconBulb size={18} stroke={1.8} aria-hidden className={classes.hintIcon} />
      <Text size="sm">
        Gửi tệp này cho bộ phận kỹ thuật. Bộ phận kỹ thuật lưu tệp thành <Code>apps/{packageId}/model.yaml</Code>, sau
        đó cài ứng dụng bằng hai lệnh <Code>make model-gen APP={packageId}</Code> và{" "}
        <Code>make app-install APP={packageId}</Code>.
      </Text>
    </div>
  );
}

/** Phần nhu cầu mà bản nháp chưa có, mỗi phần một câu do dịch vụ viết, kèm đoạn người dùng đã viết về phần đó. */
function Gaps({ gaps }: { gaps: DraftGap[] }) {
  return (
    <div>
      <Text size="sm">Phần bản nháp chưa có, bộ phận kỹ thuật bổ sung sau khi cài:</Text>
      <ul className={classes.replyList}>
        {gaps.map((gap) => (
          <li key={gap.kind}>
            {gap.quotes.length > 0 && `${gap.quotes.map((quote) => `“${quote}”`).join(", ")}: `}
            {gap.explanation}
          </li>
        ))}
      </ul>
    </div>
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
      : "Mình chưa soạn được: mô tả này chưa có thông tin nào cần lưu trong một ứng dụng. Thử mô tả thông tin cần " +
          "lưu, ai nhập, ai xem và cần đếm số liệu gì.";
  }
  const concerns = draft.concerns.length > 0 ? " Còn vài chỗ cần bạn nói rõ thêm:" : "";
  return `Mình đã soạn bản nháp mô hình dữ liệu cho ứng dụng.${concerns}`;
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
