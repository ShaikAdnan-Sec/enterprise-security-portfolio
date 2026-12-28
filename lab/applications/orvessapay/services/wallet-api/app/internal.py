import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

PROFILE_FIELDS = ("customer_id", "full_name", "given_name", "family_name", "gender", "date_of_birth", "country", "city", "national_id",
                  "phone", "email", "signup_date", "kyc_level", "wallet_id", "currency", "bnpl_eligible", "status")
SUMMARY_FIELDS = ("customer_id", "full_name", "phone", "email", "country", "kyc_level", "wallet_id", "status")
TICKET_FIELDS = ("ticket_id", "customer_id", "subject", "status", "created_at", "updated_at")


class Reply(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    author: str = Field(min_length=1, max_length=120)
    close: bool = False


def parse_tokens(value):
    tokens = {}
    for item in filter(None, (part.strip() for part in value.split(","))):
        caller, _, token = item.partition("=")
        tokens[token] = caller
    return tokens


def router(state):
    api = APIRouter(prefix="/internal")

    def caller(authorization: str = Header(default="")):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            for known, name in state["tokens"].items():
                if hmac.compare_digest(known, token):
                    return name
        raise HTTPException(status_code=401, detail="unauthorised")

    def staff(name: str = Depends(caller)):
        if name != "back-office":
            raise HTTPException(status_code=403, detail="forbidden")
        return name

    def readers(name: str = Depends(caller)):
        if name not in ("back-office", "support-assistant"):
            raise HTTPException(status_code=403, detail="forbidden")
        return name

    @api.get("/customers")
    def search(q: str = Query(min_length=2, max_length=80), limit: int = Query(default=25, ge=1, le=500), name: str = Depends(staff)):
        pattern = q.strip()
        with state["pool"].connection() as conn:
            rows = conn.execute(
                f"""SELECT {', '.join(SUMMARY_FIELDS)} FROM customers
                    WHERE customer_id = upper(%s) OR phone LIKE %s OR full_name ILIKE %s OR email ILIKE %s
                    ORDER BY customer_id LIMIT %s""",
                (pattern, pattern + "%", "%" + pattern + "%", pattern + "%", limit)).fetchall()
        return {"customers": [dict(zip(SUMMARY_FIELDS, r)) for r in rows]}

    @api.get("/customers/{customer_id}")
    def profile(customer_id: str, name: str = Depends(staff)):
        with state["pool"].connection() as conn:
            row = conn.execute(f"SELECT {', '.join(PROFILE_FIELDS)} FROM customers WHERE customer_id = %s", (customer_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="customer not found")
            cards = conn.execute("SELECT card_id, bin, last4, expiry FROM cards WHERE customer_id = %s ORDER BY card_id", (customer_id,)).fetchall()
        return {**dict(zip(PROFILE_FIELDS, row)), "cards": [dict(zip(("card_id", "bin", "last4", "expiry"), c)) for c in cards]}

    @api.get("/tickets")
    def tickets(status: str = "OPEN", customer_id: str | None = None, limit: int = Query(default=50, ge=1, le=200), name: str = Depends(readers)):
        with state["pool"].connection() as conn:
            rows = conn.execute(
                f"""SELECT {', '.join('t.' + f for f in TICKET_FIELDS)}, c.full_name FROM support_tickets t JOIN customers c USING (customer_id)
                    WHERE (%s = 'ALL' OR t.status = %s) AND (%s::text IS NULL OR t.customer_id = %s)
                    ORDER BY t.updated_at DESC LIMIT %s""",
                (status, status, customer_id, customer_id, limit)).fetchall()
        return {"tickets": [{**dict(zip(TICKET_FIELDS, r[:-1])), "customer_name": r[-1]} for r in rows]}

    @api.get("/tickets/{ticket_id}")
    def ticket(ticket_id: str, name: str = Depends(readers)):
        return state["ticket"](ticket_id)

    @api.post("/tickets/{ticket_id}/replies", status_code=201)
    def reply(ticket_id: str, body: Reply, name: str = Depends(staff)):
        status = "CLOSED" if body.close else "ANSWERED"
        with state["pool"].connection() as conn:
            updated = conn.execute("UPDATE support_tickets SET status = %s, updated_at = now() WHERE ticket_id = %s RETURNING customer_id",
                                   (status, ticket_id)).fetchone()
            if updated is None:
                raise HTTPException(status_code=404, detail="ticket not found")
            conn.execute("INSERT INTO ticket_messages (ticket_id, author_type, author, body) VALUES (%s, 'staff', %s, %s)",
                         (ticket_id, body.author, body.body))
        return state["ticket"](ticket_id)

    return api
