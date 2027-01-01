"""The API's operations. Each one hands over to the service. No rules live here."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status

from app.categories import Category
from app.schemas import (
    ErrorResponse,
    HistoryEntry,
    NewTicket,
    Options,
    StatusChange,
    Ticket,
    TicketSummary,
)
from app.ticket_service import TicketService
from app.workflow import TicketStatus

MEANINGS = {
    404: "The ticket does not exist",
    409: "Not possible in the ticket's current state: `invalid_transition` or `ticket_changed`",
    422: "The input is not valid. Nothing was saved",
    502: "Frappe reported an error: `frappe_error` or `frappe_access`",
    503: "Frappe is not reachable or not set up: `frappe_unavailable` or `frappe_not_ready`",
    504: "Frappe did not answer in time. After a write: `outcome_unknown`",
}


def _errors(*statuses: int) -> dict:
    every = sorted({*statuses, 502, 503, 504})
    return {code: {"model": ErrorResponse, "description": MEANINGS[code]} for code in every}


def _service(request: Request) -> TicketService:
    return request.app.state.tickets


Service = Annotated[TicketService, Depends(_service)]
TicketId = Annotated[str, Path(pattern="^[A-Za-z0-9-]{1,140}$", examples=["0008"])]

router = APIRouter(prefix="/api")


@router.post(
    "/tickets", status_code=status.HTTP_201_CREATED, responses=_errors(422), tags=["Tickets"]
)
def create_ticket(new: NewTicket, tickets: Service, response: Response) -> Ticket:
    """Creates a ticket. Its status is Open."""
    ticket = tickets.create(new)
    response.headers["Location"] = f"/api/tickets/{ticket.id}"
    return ticket


@router.get("/tickets", responses=_errors(422), tags=["Tickets"])
def list_tickets(
    tickets: Service,
    status: Annotated[TicketStatus | None, Query(description="Only this status")] = None,
    category: Annotated[Category | None, Query(description="Only this category")] = None,
) -> list[TicketSummary]:
    """Lists tickets, newest first. Both filters can be combined."""
    return tickets.list_tickets(status, category)


@router.get("/tickets/{ticket_id}", responses=_errors(404, 422), tags=["Tickets"])
def get_ticket(ticket_id: TicketId, tickets: Service) -> Ticket:
    """Returns the details of a ticket and the statuses it can change to."""
    return tickets.get(ticket_id)


@router.get("/tickets/{ticket_id}/history", responses=_errors(404, 422), tags=["Tickets"])
def get_history(ticket_id: TicketId, tickets: Service) -> list[HistoryEntry]:
    """Returns every change of status, oldest first, as stored in Frappe."""
    return tickets.history(ticket_id)


@router.patch("/tickets/{ticket_id}/status", responses=_errors(404, 409, 422), tags=["Tickets"])
def change_status(ticket_id: TicketId, change: StatusChange, tickets: Service) -> Ticket:
    """Changes the status: Open to In Progress, or In Progress to Resolved with a note."""
    return tickets.change_status(ticket_id, change)


@router.get("/options", tags=["Tickets"])
def get_options() -> Options:
    """Returns the statuses and categories for the form and the filters."""
    return Options(statuses=list(TicketStatus), categories=list(Category))
