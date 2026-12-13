"""PyInstaller entry point for the standalone book-loader binary.

Setting BOOK_LOADER_SELFTEST=1 runs a self-check instead of the CLI. The smoke
test uses it to confirm the frozen bundle can import every module and that the
crypto libraries behave, without touching the network or real authorization.
"""

import os
import sys


def _selftest() -> int:
    import importlib
    import pkgutil

    import book_loader

    failures = []

    # 1. Every book_loader module must import (Windows-only code paths are
    #    guarded inside functions, so plain imports should succeed on macOS).
    for mod in pkgutil.walk_packages(book_loader.__path__, "book_loader."):
        try:
            importlib.import_module(mod.name)
        except Exception as e:  # noqa: BLE001
            failures.append(f"import {mod.name}: {e!r}")

    # 2. Crypto round trips with the APIs the DRM code uses.
    try:
        try:
            from Cryptodome import Random
            from Cryptodome.Cipher import AES, ARC4, PKCS1_v1_5
            from Cryptodome.Hash import SHA
            from Cryptodome.PublicKey import RSA
            from Cryptodome.Util.asn1 import DerSequence
        except ImportError:
            from Crypto import Random
            from Crypto.Cipher import AES, ARC4, PKCS1_v1_5
            from Crypto.Hash import SHA
            from Crypto.PublicKey import RSA
            from Crypto.Util.asn1 import DerSequence

        key, iv, data = Random.get_random_bytes(16), Random.get_random_bytes(16), b"x" * 32
        ct = AES.new(key, AES.MODE_CBC, iv).encrypt(data)
        assert AES.new(key, AES.MODE_CBC, iv).decrypt(ct) == data, "AES-CBC"
        assert AES.new(key, AES.MODE_ECB).decrypt(AES.new(key, AES.MODE_ECB).encrypt(data)) == data, "AES-ECB"
        assert ARC4.new(key).decrypt(ARC4.new(key).encrypt(data)) == data, "ARC4"
        rsa_key = RSA.generate(2048)
        msg = b"book-loader"
        enc = PKCS1_v1_5.new(rsa_key.publickey()).encrypt(msg)
        assert PKCS1_v1_5.new(rsa_key).decrypt(enc, None) == msg, "RSA PKCS1_v1_5"
        SHA.new(msg).digest()
        DerSequence([1, 2]).encode()

        from oscrypto import keys
        from oscrypto.asymmetric import dump_private_key, load_private_key

        der = rsa_key.export_key(format="DER")
        parsed = keys.parse_private(der)
        dump_private_key(load_private_key(parsed), None, target_ms=20)
    except Exception as e:  # noqa: BLE001
        failures.append(f"crypto: {e!r}")

    # 3. WeasyPrint must load the bundled native libraries.
    try:
        import weasyprint

        print(f"weasyprint {weasyprint.__version__}")
    except Exception as e:  # noqa: BLE001
        failures.append(f"weasyprint: {e!r}")

    for f in failures:
        print(f"SELFTEST FAIL: {f}", file=sys.stderr)
    print("SELFTEST OK" if not failures else f"SELFTEST FAILED ({len(failures)})")
    return 1 if failures else 0


if __name__ == "__main__":
    if os.environ.get("BOOK_LOADER_SELFTEST") == "1":
        sys.exit(_selftest())

    from book_loader.cli import cli

    cli(prog_name="book-loader")
