"""Stage 1 runs at registration time and leaves the run at stage_done = '1'."""
from uepp.services.document_service import register_document

__all__ = ["register_document"]
