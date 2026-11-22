"""CPU fixture for candidate byte ranges in stock-sized pages."""

KV_ROW = 4 * 256 * 2
PAGE_TOKENS = 800
PAGE_BYTES = 2 * PAGE_TOKENS * KV_ROW
CONV_BYTES = 5 * (2 * 16 * 128 + 48 * 128) * 2
SSM_BYTES = 48 * 128 * 128 * 4


def check_attention(prefix, kernel, layout):
    # Fixture models adjacent K/V subpages inside each physical page.
    # Use different private pool IDs and leave a guard page between them.
    pool = bytearray(b"z") * (4 * PAGE_BYTES)
    source, dest = 1, 3
    for plane in range(2):
        for token in range(PAGE_TOKENS):
            subpage, local = divmod(token, kernel)
            start = source * PAGE_BYTES + (2 * subpage + plane) * kernel * KV_ROW
            for head in range(4):
                row = local * 4 + head if layout == "NHD" else head * kernel + local
                address = start + row * 512
                pool[address:address + 512] = bytes([(token + 67 * plane + 13 * head) % 121]) * 512
    original_source = pool[source * PAGE_BYTES:(source + 1) * PAGE_BYTES]
    for subpage in range((prefix + kernel - 1) // kernel):
        rows = min(kernel, prefix - subpage * kernel)
        for plane in range(2):
            base = (2 * subpage + plane) * kernel * KV_ROW
            spans = [(base, rows * KV_ROW)]
            if layout == "HND":
                spans = [(base + head * kernel * 512, rows * 512) for head in range(4)]
            for offset, size in spans:
                src = source * PAGE_BYTES + offset
                dst = dest * PAGE_BYTES + offset
                pool[dst:dst + size] = pool[src:src + size]

    expected = bytearray()
    for subpage in range(PAGE_TOKENS // kernel):
        for plane in range(2):
            coordinates = (
                ((local, head) for local in range(kernel) for head in range(4))
                if layout == "NHD"
                else ((local, head) for head in range(4) for local in range(kernel))
            )
            for local, head in coordinates:
                token = subpage * kernel + local
                marker = (token + 67 * plane + 13 * head) % 121 if token < prefix else 122
                expected.extend(bytes([marker]) * 512)
    assert pool[dest * PAGE_BYTES:(dest + 1) * PAGE_BYTES] == expected
    assert pool[source * PAGE_BYTES:(source + 1) * PAGE_BYTES] == original_source
    assert pool[:PAGE_BYTES] == pool[2 * PAGE_BYTES:3 * PAGE_BYTES] == b"z" * PAGE_BYTES


def check_recurrent():
    # Model one selected committed state row and two adjacent speculative rows.
    payload = CONV_BYTES + SSM_BYTES
    source = b"c" * CONV_BYTES + b"s" * SSM_BYTES + b"x" * (PAGE_BYTES - payload)
    dest = bytearray(b"z") * (3 * PAGE_BYTES)
    dest[:CONV_BYTES] = source[:CONV_BYTES]
    dest[CONV_BYTES:payload] = source[CONV_BYTES:payload]
    assert dest[:payload] == source[:payload]
    assert dest[payload:] == b"z" * (3 * PAGE_BYTES - payload)


if __name__ == "__main__":
    for prefix in (96, 112):
        for kernel in (16, 32):
            for layout in ("NHD", "HND"):
                check_attention(prefix, kernel, layout)
        checkpoint = 16 * prefix * 2 * KV_ROW + 48 * (CONV_BYTES + SSM_BYTES)
        print(f"P={prefix}: target {checkpoint} B/destination; "
              f"MTP ceiling {checkpoint + prefix * 2 * KV_ROW} B/destination")
    check_recurrent()
    print("PASS: 8 attention fixtures and 1 recurrent fixture")
