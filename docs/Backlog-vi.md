# Backlog

## [Vừa] Dispose có thể free handle khi op native còn đang chạy; op song song có thể treo

- Vị trí: `TqkLibraryScrcpyPython/Scrcpy.py:553` (Dispose), các op `with self._countdown_event` (GetScreenShot, ReadAudioRaw, SendControl).
- Vấn đề: `Semaphore(1)` vừa tuần tự hoá mọi op vừa làm cổng dispose. Dispose chờ tối đa 5s rồi vẫn `ScrcpyFree` dù op chưa xong (use-after-free nếu op native bị kẹt). Op đã qua kiểm `_is_disposed` rồi mới chờ semaphore thì treo vĩnh viễn khi Dispose chiếm semaphore trước.
- Vì sao: cần thiết kế lại kiểu đếm tham chiếu (như `CountdownEvent` bên C#) để op song song được và Dispose chờ đúng; thay đổi lớn, cần quyết.
- Ghi: 2026-12-06.

## [Vừa] Connect khi đang kết nối làm rò socket và tiến trình adb server cũ

- Vị trí: `TqkLibraryScrcpyPython/Scrcpy.py:147`, `:284`.
- Vấn đề: Connect không kiểm/không Stop phiên cũ; khi thành công thì ghi đè `_serverProcess`/`_activeSockets`, phiên cũ không bao giờ được đóng.
- Vì sao: cần chọn hành vi (tự Stop phiên cũ hay trả False); đổi hành vi công khai.
- Ghi: 2026-12-06.

## [Thấp] ScrcpyServerConfig.LogLevel không bao giờ được gửi cho server

- Vị trí: `TqkLibraryScrcpyPython/Configs/ScrcpyServerConfig.py:28`.
- Vấn đề: property tồn tại nhưng `_get_server_arguments` không phát `log_level=...`, đặt giá trị nào cũng bị bỏ qua.
- Vì sao: cần đối chiếu mặc định log level của scrcpy-server 4.0 (và bản C#) để biết khi nào phải phát tham số.
- Ghi: 2026-12-06.

## [Thấp] ReadAudioRaw không trả None khi native báo lỗi

- Vị trí: `TqkLibraryScrcpyPython/Scrcpy.py:407`.
- Vấn đề: docstring nói trả None nếu lỗi, nhưng luôn trả `(pts, bytes)`; chưa rõ native báo lỗi bằng giá trị pts nào (âm khác -1?).
- Vì sao: cần đọc mã native `ScrcpyReadAudioRaw` để chốt quy ước.
- Ghi: 2026-12-06.

## [Thấp] SetClipboard từ chối chuỗi rỗng

- Vị trí: `TqkLibraryScrcpyPython/Controls/ScrcpyControlHelper.py:196`.
- Vấn đề: protocol scrcpy cho phép text rỗng (xoá clipboard thiết bị) nhưng helper ném ValueError.
- Vì sao: nới điều kiện là đổi hành vi API công khai; cần user duyệt.
- Ghi: 2026-12-06.
