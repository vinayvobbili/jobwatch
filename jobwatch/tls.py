"""Which certificates jobwatch trusts for HTTPS and IMAP: the ones this computer's operating system does.

Python verifies against OpenSSL's own certificate file, and some builds' is behind the system's: the Pythons uv
installs read /etc/ssl/cert.pem on macOS, which lacks newer roots that the Keychain (and so the browser and curl)
trusts. A careers site certified under one then failed with CERTIFICATE_VERIFY_FAILED while it opened fine in a
browser. truststore hands the check to the operating system (Keychain on macOS, the certificate store on Windows,
OpenSSL's usual files elsewhere). Verification stays on, and SSL_CERT_FILE still adds certificates of your own.
"""

from __future__ import annotations

import truststore


def use_system_trust() -> None:
    """Make every TLS connection this process opens from now on verify against the operating system's trust store.
    For the programs jobwatch runs as (the command line, the MCP server), once, before anything connects; safe to
    call again."""
    truststore.inject_into_ssl()
