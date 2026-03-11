"""Mitsubishi AE-200 password obfuscation.

The AE-200 web interface obfuscates passwords before sending them over
WebSocket.  The scheme is a substitution cipher with per-session random
padding, keyed by a 5-digit PasswordKey that the client generates and
sends alongside the ciphertext.

Reverse-engineered from newweb.min.js (functions: encryption, decryption,
createCodeTable_, makePasswordKey).
"""

import random
import string

__all__ = ["encrypt", "decrypt", "make_password_key"]


def _create_code_table() -> dict[int, str]:
    """Build the 1-indexed, 62-entry substitution table.

    Index  1-26  -> a-z
    Index 27-52  -> A-Z
    Index 53-62  -> 0-9
    """
    table: dict[int, str] = {}
    for i in range(26):
        table[i + 1] = chr(ord("a") + i)
        table[i + 27] = chr(ord("A") + i)
    for i in range(10):
        table[i + 53] = chr(ord("0") + i)
    return table


_TABLE = _create_code_table()
_REV = {v: k for k, v in _TABLE.items()}


def _parse_key(key_str: str) -> tuple[int, int]:
    """Extract ``(s, delta)`` from a 5-digit key string.

    Given key digits D0 D1 D2 D3 D4:
      s     = D4  (padding insertion point, 1-4)
      delta = abs((D0+D1)%10 - (D2+D3)%10)  (cipher shift value)
    """
    s = int(key_str[4])
    delta = abs(
        (int(key_str[0]) + int(key_str[1])) % 10
        - (int(key_str[2]) + int(key_str[3])) % 10
    )
    return s, delta


def make_password_key() -> str:
    """Generate a random 5-digit key (matches JS ``makePasswordKey``)."""
    return f"{random.randint(0, 9999):04d}{random.randint(1, 4)}"


def encrypt(plaintext: str, key_str: str) -> str:
    """Obfuscate a plaintext password for the AE-200 login request.

    Passwords are 3-10 alphanumeric characters per the AE-200 UI.
    """
    s, delta = _parse_key(key_str)
    padding = "".join(random.choice(string.ascii_lowercase) for _ in range(delta))
    n = 0
    encoded = ""
    for ch in plaintext:
        o = (_REV[ch] + delta + n) % 62
        if o == 0:
            o = 62
        n = o
        encoded += _TABLE[o]
    return encoded[: s - 1] + padding + encoded[s - 1 :]


def decrypt(ciphertext: str, key_str: str) -> str:
    """Recover plaintext from an obfuscated AE-200 password."""
    s, delta = _parse_key(key_str)
    stripped = ciphertext[: s - 1] + ciphertext[s - 1 + delta :]
    plaintext = ""
    for r in range(len(stripped) - 1, -1, -1):
        cur = _REV[stripped[r]]
        prev = _REV[stripped[r - 1]] if r > 0 else 0
        idx = (cur - delta - prev) % 62
        if idx == 0:
            idx = 62
        plaintext = _TABLE[idx] + plaintext
    return plaintext
