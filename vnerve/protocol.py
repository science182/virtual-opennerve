"""OpenNerve packet format, shared by the virtual device and the client.

Request:  [opcode, length, payload..., crc_lo, crc_hi]
Response: [opcode, length, status, payload..., crc_lo, crc_hi]
"""
from binascii import crc_hqx

REQ_HEADER, RESP_HEADER, CRC = 2, 3, 2

SHUTDOWN, REBOOT, BLE_DISCONNECT = 0xA0, 0xA1, 0xA2
START_SCHEDULE, STOP_SCHEDULE = 0xA3, 0xA4
START_STIM, STOP_STIM = 0xA5, 0xA6
IMPEDANCE, BATTERY, SENSOR = 0xA7, 0xA8, 0xA9
READ_HP, WRITE_HP, READ_SP, WRITE_SP = 0xAA, 0xAB, 0xAC, 0xAD
READ_LOG, ERASE_LOG = 0xAE, 0xAF
GET_RTC, SET_RTC = 0xB0, 0xB1
AUTH, READ_BLE, WRITE_BLE = 0xF0, 0xF1, 0xF2
OPCODES = {*range(0x47, 0x4A), *range(0xA0, 0xB4), *range(0xF0, 0xF7)}
MAX_PAYLOAD = 239

OK, INVALID = 0x00, 0x01
CRC_ERR, LEN_ERR, OPCODE_ERR, USER_CLASS_ERR = 0xF0, 0xF1, 0xF2, 0xF3


def _seal(body):
    return body + crc_hqx(body, 0xFFFF).to_bytes(2, "little")   # CRC-16/CCITT-FALSE


def request(opcode, payload=b""):
    return _seal(bytes([opcode, len(payload)]) + bytes(payload))


def response(opcode, status=OK, payload=b""):
    return _seal(bytes([opcode, len(payload), status]) + bytes(payload))


def _valid(frame):
    return crc_hqx(frame[:-CRC], 0xFFFF) == int.from_bytes(frame[-CRC:], "little")


def parse_request(frame):
    """(opcode, payload), or None if the length or CRC is wrong."""
    if len(frame) < REQ_HEADER + CRC or len(frame) != REQ_HEADER + frame[1] + CRC or not _valid(frame):
        return None
    return frame[0], frame[REQ_HEADER:-CRC]


class ResponseReader:
    """Splits a byte stream into (opcode, status, payload), resyncing after corrupt bytes."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data):
        self.buf += data
        out = []
        while len(self.buf) >= RESP_HEADER + CRC:
            if self.buf[0] not in OPCODES or self.buf[1] > MAX_PAYLOAD:
                del self.buf[0]         # cannot start a frame, so don't wait for its "length"
                continue
            n = RESP_HEADER + self.buf[1] + CRC
            if len(self.buf) < n:
                break
            frame = bytes(self.buf[:n])
            if _valid(frame):
                out.append((frame[0], frame[2], frame[RESP_HEADER:-CRC]))
                del self.buf[:n]
            else:
                del self.buf[0]
        return out
