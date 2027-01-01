"""What the API accepts and returns. Nothing outside these shapes reaches the browser."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app import validation
from app.categories import Category
from app.workflow import TicketStatus


class Request(BaseModel):
    # An unknown field, such as a status for a new ticket, is an error and not silently ignored.
    model_config = ConfigDict(extra="forbid")


class NewTicket(Request):
    title: Annotated[str, AfterValidator(validation.title)] = Field(
        description=f"At most {validation.MAX_SHORT_TEXT} characters, no text in angle brackets",
        examples=["VPN client closes on start"],
    )
    description: Annotated[str, AfterValidator(validation.long_text)] = Field(
        description=f"Plain text, at most {validation.MAX_LONG_TEXT} characters",
        examples=["It worked yesterday. The window disappears after two seconds."],
    )
    category: Category
    requester_email: Annotated[str, AfterValidator(validation.email)] = Field(
        examples=["asha@campus.example"]
    )


class StatusChange(Request):
    status: TicketStatus
    # A blank note is not refused here but by the workflow, which first checks the change itself.
    resolution_note: Annotated[str | None, AfterValidator(validation.note)] = Field(
        default=None,
        description="Required when the new status is Resolved, otherwise not allowed",
    )


class TicketSummary(BaseModel):
    id: str = Field(examples=["0008"])
    title: str
    # Text and not TicketStatus, because Helpdesk has further statuses, such as Closed.
    status: str
    category: Category | None = Field(description="null if the ticket has no category of ours")
    requester_email: str | None
    resolution_note: str | None = Field(description="As saved in Frappe, without formatting")
    created_at: datetime


class Ticket(TicketSummary):
    description: str
    updated_at: datetime
    allowed_statuses: list[TicketStatus] = Field(description="Possible next statuses")


class HistoryEntry(BaseModel):
    from_status: str
    to_status: str
    changed_at: datetime
    changed_by: str = Field(
        description="The Frappe user. Campus Helpdesk API stands for a change through this API",
        examples=["Administrator"],
    )
    resolution_note: str | None


class Options(BaseModel):
    statuses: list[TicketStatus]
    categories: list[Category]


class ErrorBody(BaseModel):
    code: str = Field(examples=["validation_error"])
    message: str = Field(examples=["Please correct the highlighted fields."])
    fields: dict[str, str] = Field(
        description="Problems by field name, empty if none applies",
        examples=[{"requester_email": "Enter a valid email address, such as asha@campus.example."}],
    )


class ErrorResponse(BaseModel):
    error: ErrorBody
