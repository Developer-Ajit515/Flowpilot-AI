"""SQLAlchemy models. Importing this package registers every table on Base.metadata."""
from app.models.user import User, RefreshToken, UserActionToken  # noqa: F401
from app.models.organization import Organization, OrganizationMember, Subscription, UsageLimit  # noqa: F401
from app.models.crm import Client, ClientContact, ClientNote, Lead, LeadActivity, LeadScore  # noqa: F401
from app.models.project import Project, ProjectMember, Task, TaskComment, TaskAttachment  # noqa: F401
from app.models.invoice import Invoice, InvoiceItem, Payment  # noqa: F401
from app.models.document import Document, DocumentChunk  # noqa: F401
from app.models.ai import AIAction, AIToolCall, AIUsage, Conversation, Message  # noqa: F401
from app.models.meeting import Meeting, MeetingTask  # noqa: F401
from app.models.notification import Notification  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
from app.models.ml import MLModelVersion, MLPrediction  # noqa: F401
from app.models.automation import AutomationRule, AutomationRun  # noqa: F401
