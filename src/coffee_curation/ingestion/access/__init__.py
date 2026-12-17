"""Shared read-only access. Browser dependencies load only on demand."""

from .http import Access, AccessError, HostBudget

__all__ = ["Access", "AccessError", "HostBudget"]
