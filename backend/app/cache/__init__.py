"""Disposable caches (CLAUDE.md §4: Redis is never the only copy of anything).

Only research source answers are cached (Phase 10). Business records (products, prices,
offers, store data, approvals, workflows) are always read from PostgreSQL.
"""
