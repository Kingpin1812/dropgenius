"""All ORM models. Importing this package registers every table on Base.metadata."""

from app.models.audit_event import AuditEvent
from app.models.auth_session import AuthSession
from app.models.offer import OFFER_SOURCES, SupplierOffer
from app.models.product import PRODUCT_STATUSES, Product
from app.models.research import CandidateEvidence, ProductCandidate, ResearchRun
from app.models.supplier import Supplier
from app.models.user import User
from app.models.validation import RECOMMENDATIONS, PricingAssumptions, ProductValidation

__all__ = [
    "OFFER_SOURCES",
    "PRODUCT_STATUSES",
    "RECOMMENDATIONS",
    "AuditEvent",
    "AuthSession",
    "CandidateEvidence",
    "PricingAssumptions",
    "Product",
    "ProductCandidate",
    "ProductValidation",
    "ResearchRun",
    "Supplier",
    "SupplierOffer",
    "User",
]
