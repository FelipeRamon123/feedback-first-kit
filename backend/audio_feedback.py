MAX_BYTES = 4 * 1024 * 1024
MIME_TYPES = {"audio/webm": ".webm", "audio/mp4": ".m4a", "audio/ogg": ".ogg"}


def is_container(mime, data):
    if mime == "audio/webm":
        return data.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in data[:255]
    if mime == "audio/mp4":
        return len(data) >= 16 and data[4:8] == b"ftyp" and 16 <= int.from_bytes(data[:4], "big") <= len(data)
    if mime == "audio/ogg":
        return data.startswith(b"OggS\x00") and (b"OpusHead" in data[:256] or b"\x01vorbis" in data[:256])
    return False


