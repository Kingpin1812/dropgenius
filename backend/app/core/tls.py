"""Make Python verify HTTPS certificates against the operating system's trust store.

Python normally uses its own bundled certificate list. Antivirus HTTPS scanning (e.g.
AVG Web/Mail Shield) and corporate proxies re-sign traffic with a root that only the
OS trusts, so outbound calls (Langfuse, external APIs) fail with
CERTIFICATE_VERIFY_FAILED. `truststore` (the library pip uses) keeps verification ON
but checks against the OS store — exactly what the browser trusts.
"""

import truststore

_injected = False


def use_system_trust_store() -> None:
    """Switch the whole process to OS certificate verification (idempotent)."""
    global _injected
    if not _injected:
        truststore.inject_into_ssl()
        _injected = True
