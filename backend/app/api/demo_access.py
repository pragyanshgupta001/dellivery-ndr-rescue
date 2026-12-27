"""Intentionally public, isolated read-only demo. No database, TMS or LLM calls."""
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException

DEMO_CODE = "dellivery-demo"
DEMO_READ_ROUTES = frozenset({
    "/api/ops/metrics",
    "/api/ops/ndrs",
    "/api/ops/conversations/{id}",
    "/api/ops/shipments/{id}/timeline",
    "/api/ops/brands",
    "/api/ops/brand-config",
})


def demo_allowed(request):
    route = request.scope.get("route")
    return request.method == "GET" and getattr(route, "path", None) in DEMO_READ_ROUTES


def _id(value):
    return uuid5(NAMESPACE_URL, "dellivery-isolated-demo/" + value)


# Every example is invented, never copied from a real customer.
_EXAMPLES = (
    ("Demo Home", "CUSTOMER_NOT_REACHABLE", "en", "RESOLVED", "REATTEMPT",
     ("[DEMO] We missed you. Which delivery slot works?",
      "Tomorrow morning, please.",
      "Please confirm tomorrow morning.",
      "Yes, please.",
      "[DEMO] Re-attempt scheduled. Thank you!")),
    ("Demo Style", "ADDRESS_ISSUE", "hinglish", "ACTIVE", None,
     ("[DEMO] Aapka address confirm karna hai.",
      "Address change karna hai.",
      "Please share the corrected address and six-digit pincode.")),
    ("Demo Home", "CUSTOMER_REFUSED", "hi", "RESOLVED", "CONFIRM_RTO",
     ("[DEMO] क्या आप अपना ऑर्डर लेना चाहते हैं?",
      "नहीं, मुझे ऑर्डर नहीं चाहिए।",
      "कृपया पुष्टि करें कि आप ऑर्डर वापस करना चाहते हैं।",
      "हाँ।",
      "[DEMO] वापसी की पुष्टि हो गई। धन्यवाद।")),
    ("Demo Care", "CUSTOMER_NOT_REACHABLE", "ta", "HANDOFF", None,
     ("[DEMO] உங்கள் பொருளை வழங்க முடியவில்லை. எப்போது வழங்கலாம்?",
      "[DEMO] ஒரு பிரதிநிதி உங்களுக்கு உதவுவார்.")),
    ("Demo Care", "CUSTOMER_NOT_REACHABLE", "en", "UNCONTACTED", None, ()),
    ("Demo Style", "CUSTOMER_NOT_REACHABLE", "en", "ACTION_PENDING", None,
     ("[DEMO] We can arrange another delivery attempt.",
      "Tomorrow afternoon.",
      "Please confirm tomorrow afternoon.",
      "Yes.",
      "[DEMO] The write-back is awaiting reconciliation.")),
)


class PublicDemoService:
    """Same read shapes as OpsService/BrandConfigService, isolated fixtures only."""

    def __init__(self):
        self.now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        self.rows = []
        self.views = {}
        self.timelines = {}
        for i, (brand, reason, language, status, outcome, texts) in enumerate(_EXAMPLES, 1):
            ndr, shipment, convo = (_id(f"{i}/{key}") for key in ("ndr", "shipment", "conversation"))
            attempted = self.now - timedelta(hours=i + 2)
            contacted = attempted + timedelta(minutes=10) if texts else None
            resolved = contacted + timedelta(minutes=15) if outcome else None
            timeline = [{"event_type": "DELIVERY_FAILED", "actor": "SYSTEM", "created_at": attempted}]
            if contacted:
                timeline.append({"event_type": "CONVERSATION_STARTED", "actor": "SYSTEM", "created_at": contacted})
            if outcome:
                timeline.append({"event_type": "ACTION_SUCCEEDED", "actor": "SYSTEM", "created_at": resolved})
            if status == "HANDOFF":
                timeline.append({"event_type": "HUMAN_HANDOFF", "actor": "SYSTEM", "created_at": self.now})
            if status == "ACTION_PENDING":
                timeline.append({"event_type": "ACTION_OUTCOME_UNKNOWN", "actor": "SYSTEM", "created_at": self.now})
            row = {
                "ndr_event_id": ndr, "ndr_id": f"DEMO-NDR-{i:03}",
                "shipment_id": shipment, "awb": f"DEMO-AWB-{i:03}", "brand": brand,
                "reason_code": reason, "attempt_no": 1, "attempted_at": attempted,
                "ndr_status": "CLOSED" if outcome else "OPEN",
                "shipment_status": "REATTEMPT_SCHEDULED" if outcome == "REATTEMPT" else
                    "RTO_CONFIRMED" if outcome == "CONFIRM_RTO" else "NDR",
                "conversation_id": convo if texts else None, "conversation_status": status,
                "language": language, "contacted_at": contacted, "human_takeover": status == "HANDOFF",
            }
            self.rows.append(row)
            self.timelines[shipment] = timeline
            if not texts:
                continue
            messages = [
                {
                    "id": _id(f"{i}/message/{j}"), "sender": "AGENT" if j % 2 == 0 or status == "HANDOFF" else "CUSTOMER",
                    "text": text, "language": language, "created_at": contacted + timedelta(minutes=j),
                }
                for j, text in enumerate(texts)
            ]
            actions = []
            if outcome or status == "ACTION_PENDING":
                actions.append({
                    "action_type": outcome or "REATTEMPT",
                    "status": "SUCCEEDED" if outcome else "UNKNOWN",
                    "attempts": 1, "proposal_version": 1, "completed_at": resolved,
                })
            self.views[convo] = {
                "conversation_id": convo, "shipment_id": shipment, "awb": row["awb"],
                "brand": brand, "reason_code": reason, "status": status, "language": language,
                "intent": outcome, "outcome": outcome, "human_takeover": row["human_takeover"],
                "opted_out": False, "reminder_sent": status == "HANDOFF", "contacted_at": contacted,
                "resolved_at": resolved, "messages": messages, "actions": actions, "timeline": timeline,
            }

    async def get_metrics(self):
        return {"total_ndrs": 6, "contacted": 5, "resolved": 2, "rescued": 1,
                "rescued_pct": 20.0, "pending_actions": 1, "human_takeover": 1,
                "average_resolution_minutes": 15.0, "median_resolution_minutes": 15.0}

    async def list_ndrs(self, page=1, per_page=20, status=None, brand=None, reason_code=None, q=None):
        rows = [r for r in self.rows if
                (not status or r["conversation_status"] == status) and
                (not brand or r["brand"].lower() == brand.lower()) and
                (not reason_code or r["reason_code"] == reason_code) and
                (not q or q.lower() in r["awb"].lower())]
        return {"items": rows[(page-1)*per_page:page*per_page],
                "page": page, "per_page": per_page, "total": len(rows)}

    async def get_conversation(self, conversation_id):
        if conversation_id not in self.views:
            raise HTTPException(404, "Demo conversation not found")
        return self.views[conversation_id]

    async def get_shipment_timeline(self, shipment_id):
        if shipment_id not in self.timelines:
            raise HTTPException(404, "Demo shipment not found")
        return self.timelines[shipment_id]

    async def list_brands(self):
        return [{"brand": name, "configured": True} for name in sorted({r["brand"] for r in self.rows})]

    async def get_config(self, brand):
        if brand not in {r["brand"] for r in self.rows}:
            raise HTTPException(404, "Demo brand not found")
        return {"brand": brand, "configured": True, "valid": True, "revision": "0" * 64,
                "policy": {"tone": "friendly", "allowed_actions": ["REATTEMPT", "UPDATE_ADDRESS",
                            "SWITCH_TO_PREPAID", "CONFIRM_RTO", "OPT_OUT"],
                           "languages": ["en", "hi", "hinglish", "ta"]}}
