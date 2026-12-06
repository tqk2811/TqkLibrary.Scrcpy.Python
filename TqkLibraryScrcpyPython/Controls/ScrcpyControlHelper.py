import struct
import io
import random
import math
from typing import List, Union, Callable, Any, Tuple, Optional
from collections import namedtuple
from ..Enums import * # Giả sử các enum đã được import ở đây
from ..Structs import(
    Rectangle, # Giả sử Rectangle có các thuộc tính x, y, width, height
    Size,
)
from ..Exceptions import InvalidRangeException

class ScrcpyControlHelper:
    """
    Tương đương với ScrcpyControlHelper.cs
    Giúp tạo các gói lệnh điều khiển nhị phân scrcpy.

    Layout gói bám theo scrcpy 4.0:
    https://github.com/Genymobile/scrcpy/blob/master/app/src/control_msg.c
    """

    # --- Internal Helper for Message Packing ---

    @staticmethod
    def _write_control_message(type: ScrcpyControlType, *payload_parts: Tuple[str, Any]) -> bytes:
        """
        Hàm chung để đóng gói thông báo điều khiển.
        payload_parts: Tuple của (format_char, value)
        Format chars (Big-Endian): B (uint8), I (uint32), q (int64), H (uint16), h (int16), ? (bool), s (bytes)
        Lưu ý: value phải là số nguyên đã chuẩn hoá; enum hoặc int từ người gọi đi qua _enum_value() trước khi đưa vào đây.
        """
        with io.BytesIO() as stream:
            # Viết loại thông báo (1 byte, uint8)
            stream.write(struct.pack('>B', type.value))

            for fmt, value in payload_parts:
                if fmt == 's':
                    stream.write(value)
                elif fmt == 'Rectangle':
                    stream.write(struct.pack('>i', int(value.X)))
                    stream.write(struct.pack('>i', int(value.Y)))
                    stream.write(struct.pack('>H', int(value.Width)))
                    stream.write(struct.pack('>H', int(value.Height)))
                else:
                    # Đóng gói giá trị số
                    stream.write(struct.pack('>' + fmt, value))
            return stream.getvalue()

    @staticmethod
    def _create_empty(type: ScrcpyControlType) -> bytes:
        """Tạo gói lệnh chỉ chứa loại (type)"""
        return ScrcpyControlHelper._write_control_message(type)

    @staticmethod
    def _enum_value(value: Any) -> int:
        """Nhận cả member enum lẫn int thô (các tham số mặc định như meta_state=0x8000,
        button=1 là int, gọi .value trên int sẽ ném AttributeError)."""
        return int(value.value) if hasattr(value, 'value') else int(value)

    # --- Fixed-Point Helpers (Giữ nguyên) ---

    @staticmethod
    def to_unsigned_fixed_point_16(f: float) -> int:
        """
        Convert a float between 0 and 1 to an unsigned 16-bit fixed-point value (0.16)
        """
        if not 0.0 <= f <= 1.0:
            # Đây là logic bảo vệ của Python, nhưng giữ lại check của C#
            pass

        # 0x1p16f là 2^16 = 65536.0
        u = int(f * 65536.0)
        return min(u, 0xFFFF)

    @staticmethod
    def to_signed_fixed_point_16(f: float) -> int:
        """
        Convert a float between -1 and 1 to a signed 16-bit fixed-point value (1.15)
        """
        if not -1.0 <= f <= 1.0:
            raise InvalidRangeException("Float must be in range [-1.0, 1.0]")

        # 0x1p15f là 2^15 = 32768.0
        i = int(f * 32768.0)

        # Giới hạn giá trị
        i = min(i, 0x7FFF) # Int16 max: 32767
        i = max(i, -32768) # Int16 min: -32768
        return i

    # --- Command Encoders (Đã sửa) ---

    @staticmethod
    def inject_keycode(
            action: AndroidKeyEventAction,
            keycode: AndroidKeyCode,
            repeat: int = 1,
            meta_state: AndroidKeyEventMeta = 0x8000) -> bytes: # META_META_ON (0x8000)
        """TYPE_INJECT_KEYCODE"""
        # C#: (type, action, keycode, repeat, metaState)
        # Loại: B (byte), action: B (byte), keycode: I (uint), repeat: I (uint), metaState: I (uint)
        # action (AndroidKeyEventAction): byte -> B
        # keycode (AndroidKeyCode): uint -> I
        # repeat (uint): uint -> I
        # meta_state (AndroidKeyEventMeta): uint -> I
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_INJECT_KEYCODE,
            ('B', ScrcpyControlHelper._enum_value(action)),
            ('I', ScrcpyControlHelper._enum_value(keycode)),
            ('I', repeat), # repeat là uint/int32 trong scrcpy, dùng I
            ('I', ScrcpyControlHelper._enum_value(meta_state))
        )

    @staticmethod
    def inject_text(text: str) -> bytes:
        """TYPE_INJECT_TEXT"""
        if not text:
            raise ValueError("Text cannot be empty or None")

        # scrcpy nhận UTF-8 (C#: Encoding.UTF8.GetBytes). Bản cũ ép 'ascii' nên
        # mọi ký tự ngoài ASCII đều ném UnicodeEncodeError.
        utf8_text = text.encode('utf-8')
        # C#: (type, (UInt32)utf8_text.Length, utf8_text)
        # length: UInt32 -> I, text: bytes -> s
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_INJECT_TEXT,
            ('I', len(utf8_text)),
            ('s', utf8_text)
        )

    @staticmethod
    def inject_touch_event(
            action: AndroidMotionEventAction,
            pointer_id: int,
            position: Rectangle,
            pressure: float,
            buttons: AndroidMotionEventButton,
            action_button: AndroidMotionEventButton) -> bytes:
        """TYPE_INJECT_TOUCH_EVENT"""
        if pressure not in (1.0, 0.0):
            raise InvalidRangeException("pressure must be 0.0f or 1.0f")

        # C#: (type, action, pointerId, position, ToUnsignedFixedPoint16(pressure), actionButton, buttons)
        # action (AndroidMotionEventAction): byte -> B
        # pointer_id (long): int64 -> q
        # position: Rectangle -> Rectangle (4 x H)
        # pressure (ushort): uint16 -> H
        # action_button (AndroidMotionEventButton): int/enum 4 bytes -> I
        # buttons (AndroidMotionEventButton): int/enum 4 bytes -> I
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_INJECT_TOUCH_EVENT,
            ('B', ScrcpyControlHelper._enum_value(action)),
            ('q', pointer_id),
            ('Rectangle', position),
            ('H', ScrcpyControlHelper.to_unsigned_fixed_point_16(pressure)),
            ('I', ScrcpyControlHelper._enum_value(action_button)),
            ('I', ScrcpyControlHelper._enum_value(buttons))
        )

    @staticmethod
    def inject_scroll_event(
        position: Rectangle,
        v_scroll: float,
        h_scroll: float,
        button: AndroidMotionEventButton) -> bytes:
        """TYPE_INJECT_SCROLL_EVENT

        scrcpy 3.3+ mở rộng khoảng scroll từ [-1, 1] lên [-16, 16]: giá trị được chia 16 rồi mới
        đóng thành fixed-point 1.15. Giữ công thức cũ thì scroll nhạy sai 16 lần.
        """
        if not (-16.0 <= v_scroll <= 16.0):
            raise InvalidRangeException("vScroll must be in range -16.0f <= vScroll <= 16.0f")
        if not (-16.0 <= h_scroll <= 16.0):
            raise InvalidRangeException("hScroll must be in range -16.0f <= hScroll <= 16.0f")

        h = max(-1.0, min(1.0, h_scroll / 16.0))
        v = max(-1.0, min(1.0, v_scroll / 16.0))

        # C#: (type, position, ToSignedFixedPoint16(hScroll), ToSignedFixedPoint16(vScroll), button)
        # position: Rectangle -> Rectangle (4 x H)
        # hScroll (short): int16 -> h
        # vScroll (short): int16 -> h
        # button (AndroidMotionEventButton): int/enum (giả định 4 bytes) -> I
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_INJECT_SCROLL_EVENT,
            ('Rectangle', position),
            ('h', ScrcpyControlHelper.to_signed_fixed_point_16(h)),
            ('h', ScrcpyControlHelper.to_signed_fixed_point_16(v)),
            ('I', ScrcpyControlHelper._enum_value(button))
        )

    @staticmethod
    def set_clipboard(text: str, paste: bool, sequence: int) -> bytes:
        """TYPE_SET_CLIPBOARD"""
        if not text:
            raise ValueError("Text cannot be empty or None")

        utf8_text = text.encode('utf-8')
        # C#: (type, sequence, paste, (UInt32)utf8_text.Length, utf8_text)
        # sequence (long): int64 -> q
        # paste (bool): bool -> ?
        # length (UInt32): uint32 -> I
        # text: bytes -> s
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_SET_CLIPBOARD,
            ('q', sequence),
            ('?', paste),
            ('I', len(utf8_text)),
            ('s', utf8_text)
        )

    @staticmethod
    def get_clipboard(copy_key: CopyKey) -> bytes:
        """TYPE_GET_CLIPBOARD"""
        # C#: (type, copyKey)
        # copy_key (CopyKey): byte -> B
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_GET_CLIPBOARD,
            ('B', ScrcpyControlHelper._enum_value(copy_key))
        )

    @staticmethod
    def set_display_power(on: bool) -> bytes:
        """TYPE_SET_DISPLAY_POWER (scrcpy 3.0+, thay TYPE_SET_SCREEN_POWER_MODE của 2.x)"""
        # C#: (type) rồi WriteByte(on ? 1 : 0)
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_SET_DISPLAY_POWER,
            ('B', 1 if on else 0)
        )

    @staticmethod
    def back_or_screen_on(key_event_action: AndroidKeyEventAction) -> bytes:
        """TYPE_BACK_OR_SCREEN_ON"""
        # C#: (type, KeyEventAction)
        # key_event_action (AndroidKeyEventAction): byte -> B
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_BACK_OR_SCREEN_ON,
            ('B', ScrcpyControlHelper._enum_value(key_event_action))
        )

    @staticmethod
    def expand_notification_panel() -> bytes:
        """TYPE_EXPAND_NOTIFICATION_PANEL"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.TYPE_EXPAND_NOTIFICATION_PANEL)

    @staticmethod
    def expand_settings_panel() -> bytes:
        """TYPE_EXPAND_SETTINGS_PANEL"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.TYPE_EXPAND_SETTINGS_PANEL)

    @staticmethod
    def collapse_panel() -> bytes:
        """TYPE_COLLAPSE_PANELS"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.TYPE_COLLAPSE_PANELS)

    @staticmethod
    def rotate_device() -> bytes:
        """TYPE_ROTATE_DEVICE"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.TYPE_ROTATE_DEVICE)

    @staticmethod
    def open_hard_keyboard_setting() -> bytes:
        """OPEN_HARD_KEYBOARD_SETTINGS"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.OPEN_HARD_KEYBOARD_SETTINGS)

    # --- UHID Commands ---

    @staticmethod
    def uhdi_create(
            id: int,
            data: bytes,
            name: Optional[str] = None,
            vendor_id: int = 0,
            product_id: int = 0) -> bytes:
        """TYPE_UHID_CREATE

        Layout scrcpy 3.1+: type, id(u16), vendorId(u16), productId(u16), nameLen(u8),
        name(UTF-8, tối đa 127 byte), dataLen(u16), data.
        """
        name_bytes = name.encode('utf-8') if name else b''
        if len(name_bytes) > 127:
            name_bytes = name_bytes[:127]

        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_UHID_CREATE,
            ('H', id),
            ('H', vendor_id),
            ('H', product_id),
            ('B', len(name_bytes)),
            ('s', name_bytes),
            ('H', len(data)),
            ('s', data)
        )

    @staticmethod
    def uhdi_input(id: int, data: bytes) -> bytes:
        """TYPE_UHID_INPUT"""
        # C#: (type, id, (UInt16)data.Length, data)
        # id (UInt16): uint16 -> H
        # length (UInt16): uint16 -> H
        # data: bytes -> s
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_UHID_INPUT,
            ('H', id),
            ('H', len(data)),
            ('s', data)
        )

    @staticmethod
    def uhid_destroy(id: int) -> bytes:
        """TYPE_UHID_DESTROY (scrcpy 3.1+)"""
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_UHID_DESTROY,
            ('H', id)
        )

    # --- scrcpy 3.0+ / 4.0 commands ---

    @staticmethod
    def start_app(name: str) -> bytes:
        """TYPE_START_APP (scrcpy 3.0+)

        name: tên package, tối đa 255 byte UTF-8. Thêm tiền tố '+' để force-stop app trước khi mở.
        """
        if not name:
            raise ValueError("name cannot be empty or None")

        name_bytes = name.encode('utf-8')
        if len(name_bytes) > 255:
            name_bytes = name_bytes[:255]

        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_START_APP,
            ('B', len(name_bytes)),
            ('s', name_bytes)
        )

    @staticmethod
    def reset_video() -> bytes:
        """TYPE_RESET_VIDEO (scrcpy 3.0+)"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.TYPE_RESET_VIDEO)

    @staticmethod
    def camera_set_torch(on: bool) -> bytes:
        """TYPE_CAMERA_SET_TORCH (scrcpy 4.0+)"""
        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_CAMERA_SET_TORCH,
            ('B', 1 if on else 0)
        )

    @staticmethod
    def camera_zoom_in() -> bytes:
        """TYPE_CAMERA_ZOOM_IN (scrcpy 4.0+)"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.TYPE_CAMERA_ZOOM_IN)

    @staticmethod
    def camera_zoom_out() -> bytes:
        """TYPE_CAMERA_ZOOM_OUT (scrcpy 4.0+)"""
        return ScrcpyControlHelper._create_empty(ScrcpyControlType.TYPE_CAMERA_ZOOM_OUT)

    @staticmethod
    def resize_display(width: int, height: int) -> bytes:
        """TYPE_RESIZE_DISPLAY (scrcpy 4.0+)

        Chỉ hợp lệ với display ảo flex (new_display + flex_display=true); server từ chối lệnh
        resize trên display không phải flex. Server tự giới hạn và debounce nên kích thước áp
        dụng thực tế có thể khác một chút.
        """
        if not (1 <= width <= 65535):
            raise InvalidRangeException("width must be in range 1..65535")
        if not (1 <= height <= 65535):
            raise InvalidRangeException("height must be in range 1..65535")

        return ScrcpyControlHelper._write_control_message(
            ScrcpyControlType.TYPE_RESIZE_DISPLAY,
            ('H', width),
            ('H', height)
        )
