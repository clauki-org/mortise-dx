<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0104. Bộ giả lập có nhịp ngày đêm và nút điều khiển trên web cho bản demo

- Trạng thái: Chấp nhận
- Ngày: 2026-12-02
- Sửa đổi: [ADR 0018](0018-threshold-rules-in-bridge.md) (luật dạng dải), [ADR 0067](0067-field-operations-package.md)
  (luật `low-output`)

## Bối cảnh

Bộ giả lập thiết bị (ADR 0012) gửi số đo đi ngẫu nhiên quanh một giá trị, không đổi theo giờ, không bao giờ mất tín
hiệu. Muốn trình diễn luật ngưỡng mở hồ sơ thì người trình diễn phải gõ `make simulate ARGS="--set ..."` ở terminal,
rồi chờ hết thời gian giữ của luật (5 phút với độ ẩm kho lưu trữ, 10 phút với sản lượng thấp). Cả hai không hợp với
một buổi trình diễn trên trình duyệt.

Ba ràng buộc:

- Thiết bị giả vẫn đi đúng đường của thiết bị thật: MQTT, tài khoản riêng của từng thiết bị, chủ đề theo tenant. Nút
  bấm không được ghi thẳng vào Scorpio hay mở hồ sơ hộ.
- Trang điều khiển chỉ là công cụ demo: bản cài không bật thì không có trang, không có đường nào ở cổng.
- Quản trị xã này không thấy, không điều khiển được thiết bị của xã khác.

Công suất điện mặt trời theo ngày đêm làm lộ một lỗi của luật sản lượng thấp (`apps/field-ops/rules/low-output.yaml`,
dưới 1 kW trong 10 phút): ban đêm công suất về 0, luật mở hồ sơ sửa chữa cho mọi công tơ mỗi đêm. Hợp đồng luật
ngưỡng chỉ có `above` hay `below`, không có điều kiện nào khác. Đã xét:

- Khung giờ trên luật (chỉ xét từ 6 tới 18 giờ): demo buổi tối thì nút "Công suất 0,5 kW" không mở được hồ sơ.
- Công tơ không gửi `power` ban đêm: trái với công tơ thật, vốn báo 0.
- Luật dải: cho khai cả `above` lẫn `below`, số đo phải nằm giữa. Luật sản lượng thấp thành `above: 0`, `below: 1`.

## Quyết định

**Nhịp ngày đêm** (`devices/simulator/rhythm.py`), theo giờ địa phương `SIMULATOR_UTC_OFFSET` (mặc định 7):

- `power`: 0 từ 18 giờ tới 6 giờ; ban ngày là nửa hình sin đỉnh lúc 12 giờ, không dưới 2,5 kW. `energy` của công tơ
  có công suất cộng đúng điện năng phát.
- `temperature`: thấp nhất khoảng 3 giờ, cao nhất khoảng 15 giờ.
- `occupied`: phần lớn là có người từ 7 giờ 30 tới 17 giờ thứ Hai tới thứ Sáu, hiếm khi ngoài giờ.
- `humidity` trôi giữa 50 và 70%.

Giá trị tự nhiên luôn nằm xa ngưỡng của luật mẫu. Thời gian giữ ngắn ở bản demo sẽ khiến số đo tự trôi qua ngưỡng mở
hồ sơ trước khi người trình diễn bấm, và nút bấm sau đó không mở được gì vì hồ sơ của luật đã mở.

**Mất tín hiệu**: mỗi lượt gửi, một thiết bị bình thường có xác suất `dropout` (trong danh sách thiết bị, mặc định
0,005) im lặng từ 30 tới 120 giây. Thiết bị đang bị ép giá trị không tự im. `--once` của `make smoke` không bao giờ
mất tín hiệu. Thêm thiết bị: `xa-b` có công tơ `meter-01` và cảm biến phòng `room-101`, `xa-a` có cảm biến phòng máy
chủ `server-room-01`, `dmt` có `meter-d04` với `dropout` 0,03. `make seed` cấp tài khoản cho chúng từ cùng hai tệp
như trước.

**Luật dải**: `contracts/threshold-rule.schema.json` đổi `oneOf` thành `anyOf`. Có cả hai thì số đo phải lớn hơn `above`
và nhỏ hơn `below`; ngưỡng ghi vào hồ sơ là `below`. Luật sản lượng thấp khai `above: 0`. Đổi lại, công tơ báo 0 giữa
ban ngày (hỏng hẳn) cũng không mở hồ sơ; bản cài có thiết bị thật cần thêm luật cho trường hợp đó.

**API điều khiển** trong chính bộ giả lập (`control.py`, thư viện chuẩn `http.server` cùng PyJWT), chỉ chạy khi
`SIMULATOR_CONTROL=on`. Trạng thái nằm trong bộ nhớ: khởi động lại là về bình thường.

- `GET /v1/simulator/devices`: thiết bị của đơn vị, số đo, giá trị ép, tình trạng (`normal`, `override`, `silent`,
  `dropout`), lần gửi cuối, kèm tên, đơn vị và giá trị bấm nhanh của từng số đo. Web chỉ hiện những gì API trả, nên
  `platform/web` không biết số đo nào.
- `PUT .../<thiết bị>/overrides/<số đo>` với `{"value": ...}`; `POST .../<thiết bị>/silence`; `POST .../<thiết
  bị>/reset`.
- Giá trị ép được gửi lại mỗi lượt (5 giây) qua MQTT bằng tài khoản của thiết bị, nên luật có thời gian giữ thấy một
  chuỗi lần đo vượt.
- Dịch vụ tự kiểm chữ ký token bằng JWKS của Keycloak như các dịch vụ khác của lõi, đòi vai trò `tenant_admin` và đúng
  một tenant. Tenant lấy từ token, không bao giờ từ đường dẫn hay thân yêu cầu. Thiết bị của tenant khác trả 404,
  không phải 403, để không lộ tên thiết bị.
- API không có tệp trong `contracts/`: đây là công cụ demo của `devices/`, không phải API của lõi mà gói hay thành
  phần gọi; dạng của nó ghi ở đây và trong `control.py`, kiểm thử ở `devices/simulator/tests/test_control.py`.

**Dịch vụ và cổng**: `make simulate` dùng `docker compose run`, mà container chạy một lần không có tên dịch vụ trong
mạng, cổng không gọi tới được. Nên thêm dịch vụ `simulator-control` (profile cùng tên, cùng image với `simulator`),
chạy lâu, nằm ở cả mạng `ot` (gửi MQTT) và mạng mặc định (nhận lời gọi từ cổng, đọc JWKS).

APISIX standalone đọc `apisix.yaml` tĩnh, không có route theo điều kiện. Route `simulator` luôn được khai với
`status: ${{SIMULATOR_ROUTE_STATUS:=0}}`: APISIX thay biến môi trường rồi đổi chuỗi số thành số, route có status 0 không
được nạp, và đường `/v1/simulator/*` rơi xuống route `api-unknown`, trả 404. `scripts/compose.sh up` đọc
`SIMULATOR_CONTROL` (on hoặc off, giá trị khác thì dừng), đặt `SIMULATOR_ROUTE_STATUS=1` và thêm profile
`simulator-control` khi bật. `compose.yaml` để 0 khi biến thiếu, nên gọi `docker compose` thẳng thì route luôn tắt.

**Trang "Giả lập thiết bị"** (`/device-simulator`) ở nhóm "Chung" của menu, chỉ cho `tenant_admin`. Shell hỏi
`GET /v1/simulator/devices` một lần: trả lời được thì có mục menu; 404 hay lỗi khác thì không. Người không phải quản trị không hỏi.
Đây là cách web đã dùng để biết bản cài có máy chủ thư hay không: hỏi API, không có tệp cấu hình riêng cho giao diện.

**Trần thời gian giữ** `IOT_HOLD_SECONDS_MAX` cho iot-bridge, trống theo mặc định. Có giá trị thì luật giữ lâu hơn bị
rút về trần lúc đọc luật; `core.threshold_rules` và tệp của gói giữ nguyên số thật. Kịch bản demo đặt 30.

## Hệ quả

- Trình diễn hội tụ IT/OT trên trình duyệt: bấm "Độ ẩm 78%", sau thời gian giữ của bản demo (`IOT_HOLD_SECONDS_MAX`)
  hồ sơ kiểm tra kho mở trên bảng việc của người duyệt xã. Lệnh `make simulate ARGS="--set ..."` vẫn còn làm đường dự phòng.
- Bản cài bật thì có thêm một dịch vụ chạy lâu gửi số đo giả cho mọi thiết bị demo. Không bật trên bản cài có thiết bị
  thật. Chạy cùng lúc với `make simulate` thì hai luồng số đo xen nhau.
- Bản cài đang chạy cần `make seed` lại để thiết bị mới có tài khoản MQTT; trước đó `make smoke` báo bộ giả lập lỗi.
- `make smoke` chạy khi trang điều khiển đang bật có thể thấy giá trị của dịch vụ chạy lâu đè lên mã kiểm của bài bộ
  giả lập (`meter-01` của `xa-a`). Nên chạy smoke với `SIMULATOR_CONTROL=off`.
- Luật dải là một thay đổi hợp đồng tương thích ngược: luật chỉ có `above` hay chỉ có `below` xét như cũ.
- Gắn thiết bị với phòng (#90): [ADR 0105](0105-devices-screen.md).
