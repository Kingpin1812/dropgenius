"""All ORM models. Importing this package registers every table on Base.metadata."""

from app.models.audit_event import AuditEvent
from app.models.auth_session import AuthSession
from app.models.evals import EvalRun
from app.models.listing import LISTING_STATUSES, Listing
from app.models.marketing import MARKETING_CHANNELS, MarketingDraft
from app.models.offer import OFFER_SOURCES, SupplierOffer
from app.models.product import PRODUCT_STATUSES, Product
from app.models.research import CandidateEvidence, ProductCandidate, ResearchRun
from app.models.store_orders import StoreOrder, StoreOrderItem, StoreSyncState
from app.models.supplier import Supplier
from app.models.user import User
from app.models.validation import RECOMMENDATIONS, PricingAssumptions, ProductValidation
from app.models.workflow import APPROVAL_STATUSES, RUN_STATUSES, Approval, WorkflowRun

__all__ = [
    "APPROVAL_STATUSES",
    "RUN_STATUSES",
    "Approval",
    "OFFER_SOURCES",
    "PRODUCT_STATUSES",
    "RECOMMENDATIONS",
    "AuditEvent",
    "AuthSession",
    "CandidateEvidence",
    "EvalRun",
    "LISTING_STATUSES",
    "Listing",
    "MARKETING_CHANNELS",
    "MarketingDraft",
    "PricingAssumptions",
    "Product",
    "ProductCandidate",
    "ProductValidation",
    "ResearchRun",
    "Supplier",
    "StoreOrder",
    "StoreOrderItem",
    "StoreSyncState",
    "SupplierOffer",
    "User",
    "WorkflowRun",
]
