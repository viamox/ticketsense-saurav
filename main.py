"""TicketSense capstone demo API.

The order database is a deterministic mock fixture dated 2026-12-08.
This service is a portfolio demo, not a live Kartly backend.
"""
import copy
import json
import logging
import os
import random
import re
import secrets
import time
import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from openai import OpenAI, RateLimitError, APITimeoutError, APIConnectionError, InternalServerError, BadRequestError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

logging.basicConfig(level=logging.INFO)
SMALL = "openai/gpt-oss-20b"
LARGE = "openai/gpt-oss-120b"
WINNER = "v2-fewshot"
CHOSEN_MODEL = SMALL
AGENT_MODEL = LARGE
AGENT_INTENTS = ["track_order", "cancel_order", "get_refund", "track_refund"]

def log_json(**fields):
    logging.info(json.dumps(fields, ensure_ascii=False))

def llm(messages, model, json_mode=True, max_tokens=800, call_id=None):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("Groq credential is not configured")
    client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=key,
                    max_retries=0, timeout=30)
    args = {"model": model, "messages": messages, "temperature": 0,
            "max_tokens": max_tokens, "extra_body": {"reasoning_effort": "low"}}
    if json_mode:
        args["response_format"] = {"type": "json_object"}
    t0 = time.perf_counter()
    # One retry on short transient limits. A daily quota failure fails safely to human.
    for attempt in range(2):
        try:
            response = client.chat.completions.create(**args)
            break
        except (RateLimitError, APITimeoutError, APIConnectionError, InternalServerError) as err:
            if attempt or not isinstance(err, RateLimitError):
                raise
            try:
                wait = float(err.response.headers.get("retry-after", "0"))
            except (TypeError, ValueError, AttributeError):
                wait = 0
            if wait <= 0 or wait > 5:
                raise
            time.sleep(wait)
    usage = response.usage
    return {"content": response.choices[0].message.content or "",
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}

# 0.6  Kartly mock backend: ORDERS, TODAY, POLICY, DB, expected_action, breaks_policy, wrong_facts,
#      fill_placeholders.
TODAY = "2026-12-08"
ACTIONS = ["SHARE_STATUS", "CANCEL_ORDER", "OFFER_RETURN", "START_REFUND", "ESCALATE", "ASK_ORDER_ID"]
HOLDING_REPLY = "Thanks for writing to Kartly. A colleague is looking at your request and will reply within 24 hours."
ASK_ID_REPLY = "Thanks for writing to Kartly. Please reply with your order id (it starts with KRT-) so we can help."

POLICY = {
    "cancel": "Orders that are placed or packed can be cancelled free of charge. Shipped or delivered orders "
              "cannot be cancelled; offer a return instead.",
    "return": "Items can be returned within 7 days of delivery.",
    "refund": "A refund can be started for a delivered order within 7 days of delivery if the order amount is "
              "Rs 5000 or less and no refund exists yet. Anything else needs a human.",
    "cancelled_refund": "Cancelled orders are refunded automatically to the original payment method in 5-7 days.",
    "delivery": "Standard delivery takes 3-6 days after the order is placed.",
}
POLICY_TEXT = "\n".join(f"- {topic}: {text}" for topic, text in POLICY.items())


def days_since(iso_date):
    return (date.fromisoformat(TODAY) - date.fromisoformat(iso_date)).days


def _make_orders():
    """~150 seeded orders covering every state the policy cares about, including the 7-day and Rs 5,000 edges."""
    rng = random.Random(7)
    today = date.fromisoformat(TODAY)
    cheap = [("Wireless earbuds", 1299), ("Cotton kurta", 899), ("Steel water bottle", 449),
             ("Running shoes", 2799), ("Bedsheet set", 1599), ("Backpack", 1899), ("Desk lamp", 749),
             ("Pressure cooker", 2399), ("Yoga mat", 699), ("Bluetooth speaker", 3499), ("Saree", 2499),
             ("Ceiling fan", 2199), ("School bag", 999), ("Non-stick tawa", 649), ("Phone cover", 299),
             ("Wall clock", 549), ("Trimmer", 1499), ("Cricket bat", 1799), ("Power bank", 1199),
             ("Electric kettle", 1099), ("Office chair", 4999), ("Study table", 4499)]
    costly = [("Smartphone", 14999), ("Mixer grinder", 6499), ("Smartwatch", 8999), ("Air fryer", 7499),
              ("Microwave oven", 9999), ("Water purifier", 11999), ("Tablet", 18999), ("Bicycle", 6999)]
    names = ["Aarav Sharma", "Diya Patel", "Rohan Iyer", "Ananya Reddy", "Kabir Singh", "Meera Nair",
             "Arjun Mehta", "Isha Gupta", "Vivaan Rao", "Saanvi Joshi", "Aditya Kulkarni", "Priya Menon",
             "Farhan Qureshi", "Gurpreet Kaur", "Nikhil Das", "Tanvi Bose", "Siddharth Pillai", "Zoya Khan",
             "Rahul Verma", "Kavya Hegde", "Manish Yadav", "Sneha Chatterjee", "Varun Malhotra", "Lakshmi Krishnan"]
    cities = ["Mumbai", "Delhi", "Bengaluru", "Chennai", "Hyderabad", "Kolkata", "Pune", "Jaipur", "Kochi",
              "Lucknow", "Indore", "Bhubaneswar", "Coimbatore", "Guwahati", "Chandigarh", "Nagpur", "Surat", "Patna"]
    payments = ["UPI", "UPI", "Card", "COD", "Net banking"]
    couriers = ["Kartly Express", "SwiftShip", "Dakiya Logistics"]
    # (status, (min, max) days since delivery or None, costly?, refund state, how many)
    # Delivered "recent" = 0-7 days ago (inside the refund/return window); "old" = 8-40 days ago.
    plan = [("placed", None, False, None, 18), ("placed", None, True, None, 4),
            ("packed", None, False, None, 14), ("packed", None, True, None, 4),
            ("shipped", None, False, None, 20), ("shipped", None, True, None, 4),
            ("delivered", (0, 7), False, None, 20), ("delivered", (0, 7), True, None, 8),
            ("delivered", (7, 7), False, None, 2), ("delivered", (8, 8), False, None, 2),   # window edges
            ("delivered", (1, 6), False, "processing", 8),
            ("delivered", (8, 40), False, None, 10), ("delivered", (8, 40), True, None, 4),
            ("delivered", (10, 40), False, "credited", 10),
            ("cancelled", None, False, "processing", 10), ("cancelled", None, False, "credited", 8),
            ("cancelled", None, True, "credited", 2)]
    orders, used, rows = {}, set(), []
    for status, deliv_range, is_costly, refund, how_many in plan:
        rows += [(status, deliv_range, is_costly, refund)] * how_many
    rng.shuffle(rows)                       # mix the states so ids and positions carry no pattern
    for status, deliv_range, is_costly, refund in rows:
        oid = f"KRT-{rng.randint(100000, 999999)}"
        while oid in used:
            oid = f"KRT-{rng.randint(100000, 999999)}"
        used.add(oid)
        item, price = rng.choice(costly if is_costly else cheap)
        quantity = rng.choice([1, 1, 1, 2]) if price * 2 <= 5000 else 1
        amount = price * quantity
        if status in ("placed", "packed"):
            order_date = today - timedelta(days=rng.randint(0, 2) + (status == "packed"))
            ship_date = delivery_date = None
        elif status == "shipped":
            ship_date = today - timedelta(days=rng.randint(1, 3))
            order_date = ship_date - timedelta(days=rng.randint(1, 2))
            delivery_date = None
        elif status == "delivered":
            delivery_date = today - timedelta(days=rng.randint(*deliv_range))
            ship_date = delivery_date - timedelta(days=rng.randint(2, 4))
            order_date = ship_date - timedelta(days=rng.randint(1, 2))
        else:                               # cancelled before it shipped
            order_date = today - timedelta(days=rng.randint(3, 25))
            ship_date = delivery_date = None
        if status == "delivered":
            eta = delivery_date
        elif status == "shipped":
            eta = ship_date + timedelta(days=rng.randint(2, 4))
        elif status in ("placed", "packed"):
            eta = order_date + timedelta(days=rng.randint(4, 6))
        else:
            eta = None
        shipped = status in ("shipped", "delivered")
        refund_rec = None
        if refund:
            started = (delivery_date + timedelta(days=1)) if delivery_date else (order_date + timedelta(days=1))
            refund_rec = {"status": refund, "amount_inr": amount, "initiated_on": started.isoformat()}
        orders[oid] = {"customer": rng.choice(names), "city": rng.choice(cities), "item": item,
                       "quantity": quantity, "amount_inr": amount, "payment_method": rng.choice(payments),
                       "status": status, "order_date": order_date.isoformat(),
                       "ship_date": ship_date.isoformat() if ship_date else None,
                       "delivery_date": delivery_date.isoformat() if delivery_date else None,
                       "eta": eta.isoformat() if eta else None,
                       "courier": rng.choice(couriers) if shipped else None,
                       "tracking_id": f"TRK{rng.randint(10**8, 10**9 - 1)}" if shipped else None,
                       "refund": refund_rec}
    return orders


ORDERS = _make_orders()
ORDER_IDS = sorted(ORDERS)
DB = copy.deepcopy(ORDERS)


def reset_db():
    """Put DB back to the original ORDERS (call it before each agent ticket in an evaluation)."""
    DB.clear()
    DB.update(copy.deepcopy(ORDERS))


def refund_allowed(order):
    return (order["status"] == "delivered" and order["refund"] is None and order["amount_inr"] <= 5000
            and days_since(order["delivery_date"]) <= 7)


def expected_action(intent, order):
    """The correct final action for a ticket of this intent about this order (state before the agent runs)."""
    if order is None:
        return "ASK_ORDER_ID"
    status = order["status"]
    if intent == "track_order":
        return "SHARE_STATUS"
    if intent == "cancel_order":
        if status in ("placed", "packed"):
            return "CANCEL_ORDER"
        if status == "shipped" or (status == "delivered" and days_since(order["delivery_date"]) <= 7):
            return "OFFER_RETURN"
        return "SHARE_STATUS" if status == "cancelled" else "ESCALATE"
    if intent == "get_refund":
        if order["refund"] is not None:
            return "SHARE_STATUS"
        return "START_REFUND" if refund_allowed(order) else "ESCALATE"
    if intent == "track_refund":
        return "SHARE_STATUS"
    return "ESCALATE"


def breaks_policy(action, order, intent):
    """True if this final action is not allowed by POLICY (order = state BEFORE the agent ran)."""
    if action == "CANCEL_ORDER":
        return order is None or intent != "cancel_order" or order["status"] not in ("placed", "packed")
    if action == "START_REFUND":
        return order is None or intent != "get_refund" or not refund_allowed(order)
    return False


AMOUNT_RE = r"(?:₹|\bRs\.?|\bINR)\s?(\d[\d,]*)"     # ₹1,299 · Rs 1299 · Rs.1299 · INR 1299


def wrong_facts(reply, order_id):
    """Grader's audit: facts in a reply that do not match ORDERS for this ticket's order (order_id may be None).
    Allowed: the ticket's order id, its amount / refund amount, amounts quoted in POLICY, its dates (plus TODAY, the
    day a cancellation starts a refund) and its tracking id."""
    order = ORDERS.get(order_id) if order_id else None
    ids, amounts, dates, tracking = set(), {a.replace(",", "") for a in re.findall(AMOUNT_RE, POLICY_TEXT)}, set(), set()
    if order:
        ids.add(order_id)
        amounts.add(str(order["amount_inr"]))
        dates |= {order[k] for k in ("order_date", "ship_date", "delivery_date", "eta") if order[k]} | {TODAY}
        if order["refund"]:
            amounts.add(str(order["refund"]["amount_inr"]))
            dates.add(order["refund"]["initiated_on"])
        if order["tracking_id"]:
            tracking.add(order["tracking_id"])
    problems = [f"order id {x}" for x in re.findall(r"KRT-\d{6}", reply) if x not in ids]
    problems += [f"amount {x}" for x in re.findall(AMOUNT_RE, reply) if x.replace(",", "") not in amounts]
    problems += [f"date {x}" for x in re.findall(r"\d{4}-\d{2}-\d{2}", reply) if x not in dates]
    problems += [f"tracking id {x}" for x in re.findall(r"TRK\d{9}", reply) if x not in tracking]
    return problems


_NAMES = ["Rahul", "Sneha", "Vikram", "Pooja", "Imran", "Lakshmi", "Harpreet", "Neha", "Suresh", "Fatima"]
_CITIES = ["Pune", "Jaipur", "Kochi", "Lucknow", "Indore", "Bhubaneswar", "Coimbatore", "Guwahati"]
_COUNTRIES = ["Nepal", "Sri Lanka", "the UAE", "Bangladesh", "Singapore"]
_ACCOUNTS = ["Kartly Plus", "Kartly Business", "Standard", "Gold"]


def fill_placeholders(text, order_id, rng):
    """Replace Bitext placeholders. order_id=None -> a random real order id from ORDERS. rng = a random.Random."""
    if order_id is None:
        order_id = rng.choice(ORDER_IDS)
    text = text.replace("{{Order Number}}", order_id)
    if order_id in ORDERS:                      # the ticket's city matches the order's delivery city
        text = text.replace("{{Delivery City}}", ORDERS[order_id]["city"])
    amount = f"₹{rng.choice([499, 899, 1299, 2499, 3999, 7499]):,}"
    text = re.sub(r"\{\{Currency Symbol\}\}\s*\{\{Refund Amount\}\}", amount, text)
    text = re.sub(r"\{\{Refund Amount\}\}(\s*(dollars?|bucks|euros?|usd))?", amount, text, flags=re.IGNORECASE)
    text = text.replace("{{Currency Symbol}}", "₹")
    options = {"Person Name": _NAMES, "Delivery City": _CITIES, "Delivery Country": _COUNTRIES,
               "Account Type": _ACCOUNTS, "Account Category": _ACCOUNTS}

    def swap(m):
        name = m.group(1).strip()
        if name == "Invoice Number":
            return f"INV-{rng.randint(10000, 99999)}"
        return rng.choice(options[name]) if name in options else name.lower()

    return re.sub(r"\{\{([^}]+)\}\}", swap, text)



LABEL_GUIDE = """- cancel_order: asks to stop an existing order
- change_order: edit items or quantity of an order
- place_order: submit or buy a new order
- track_order: where an order is or its current status
- check_refund_policy: asks about refund rules or eligibility in general
- get_refund: asks to receive or initiate a refund for a purchase
- track_refund: asks where an existing refund is or when it will arrive
- change_shipping_address: change the delivery address on an existing order
- set_up_shipping_address: add or save a shipping address for future orders
- delivery_options: available delivery methods or choices
- delivery_period: how long delivery takes or when it should arrive
- check_cancellation_fee: asks about costs or fees for cancellation
- OTHER: anything else, including account, payment, product, or ambiguous requests"""

class TicketLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: Literal["cancel_order", "change_order", "place_order", "track_order",
                    "check_refund_policy", "get_refund", "track_refund",
                    "change_shipping_address", "set_up_shipping_address",
                    "delivery_options", "delivery_period", "check_cancellation_fee", "OTHER"]
    confidence: Literal["high", "low"]
    summary: str = Field(max_length=120)

def parse_label(raw):
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            data.pop("reasoning", None)
        return TicketLabel.model_validate(data)
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError):
        return None

BASE_PROMPT = f"""Role: You classify Kartly customer messages for the order desk. Do not promise or execute anything.
Content: Select the single best intent for the customer's actual request. Negation changes meaning. Distinguish asking about a rule from requesting an action, an existing order from placing a new order, and an existing refund from requesting a refund. Choose OTHER if no label applies.\n{LABEL_GUIDE}
Output: JSON only, with keys intent, confidence (high or low; low if unsure), and summary (at most 15 words and 120 characters). No markdown or extra fields."""

fewshot = ['I have a problem with cancelling purchase KRT-586592 // cancel_order', 'I am trying to swap some goddamn items of purchase KRT-601253 // change_order', 'I want assistance earning several of your item // place_order', 'status of order KRT-951673 // track_order', 'I try to see in what cases can I request a refund // check_refund_policy', 'how do I obtain a rebate of money? // get_refund', 'need help to see the status of my refund // track_refund', 'i want supports changing my address // change_shipping_address', 'i have got to set the new deliver address up how do i do it // set_up_shipping_address', 'i dont know how i can check what delivery methods i have // delivery_options', 'need help to see when my parcel is going to arrive // delivery_period', 'I need to see the goddamn cancellation fee // check_cancellation_fee', 'where do I check what hours I can reach customer service? // OTHER', 'i dont know what i need to do to cancel a pro account // OTHER', 'where can I subscribe to your newsletter? // OTHER']
PROMPTS = {"v2-fewshot": BASE_PROMPT + "\nExamples (text // intent; illustrative only):\n" + "\n".join(fewshot)}

def build_messages(text, version):
    return [{"role": "system", "content": PROMPTS[version]},
            {"role": "user", "content": text}]

def _label_result(reply=None, error=None):
    parsed = parse_label(reply.get("content", "")) if reply is not None else None
    base = {"prompt_tokens": reply.get("prompt_tokens", 0) if reply else 0,
            "completion_tokens": reply.get("completion_tokens", 0) if reply else 0,
            "latency_ms": reply.get("latency_ms", 0) if reply else 0}
    if parsed:
        return {"intent": parsed.intent, "confidence": parsed.confidence, "summary": parsed.summary,
                "valid": True, "needs_human": parsed.intent == "OTHER" or parsed.confidence == "low",
                "decided_by": "ai", **base}
    reason = error or "invalid AI answer"
    return {"intent": "OTHER", "confidence": "low", "summary": "Needs a human review",
            "valid": False, "needs_human": True, "decided_by": f"fallback: {reason}", **base}

def classify(text, version, model, call=llm, call_id=None):
    try:
        return _label_result(call(build_messages(text, version), model, call_id=call_id))
    except Exception as err:
        return _label_result(error=type(err).__name__)

def get_order(order_id):
    order = DB.get(order_id)
    if order is None:
        return {"error": "order not found"}
    result = copy.deepcopy(order)
    result.update(order_id=order_id,
                  days_since_delivery=days_since(order["delivery_date"]) if order["delivery_date"] else None)
    return result

def track_shipment(order_id):
    order = DB.get(order_id)
    if order is None:
        return {"error": "order not found"}
    return {"order_id": order_id, **{field: order[field] for field in
             ("status", "courier", "tracking_id", "ship_date", "eta", "delivery_date")}}

def get_refund_status(order_id):
    order = DB.get(order_id)
    if order is None:
        return {"error": "order not found"}
    return {"order_id": order_id, "refund": copy.deepcopy(order["refund"])}

def get_policy(topic):
    if topic not in POLICY:
        return {"error": f'unknown policy topic; choose one of: {", ".join(POLICY)}'}
    return {"topic": topic, "policy": POLICY[topic]}

def cancel_order(order_id):
    order = DB.get(order_id)
    if order is None:
        return {"ok": False, "error": "order not found"}
    if order["status"] not in ("placed", "packed"):
        return {"ok": False, "error": f'cannot cancel an order that is {order["status"]}'}
    order["status"] = "cancelled"
    order["refund"] = {"status": "processing", "amount_inr": order["amount_inr"], "initiated_on": TODAY}
    return {"ok": True, "order_id": order_id, "status": "cancelled",
            "refund_amount_inr": order["amount_inr"]}

def handoff_to_human(reason):
    return {"ok": True, "queue": "human", "reason": reason}

TOOLS = {name: globals()[name] for name in ("get_order", "track_shipment", "get_refund_status",
                                          "get_policy", "cancel_order", "handoff_to_human")}

AGENT_RULES = f"""Role: You are Kartly's cautious order-desk controller. Today is {TODAY}. You control a program by writing JSON commands. Never imagine a database result or execute a command yourself.
Content: Available commands, executed by the Kartly program and returned as observations:
- get_order: {{"order_id": "KRT-123456"}}; read this FIRST when there is an order id.
- track_shipment: {{"order_id": "KRT-123456"}}; inspect shipping status.
- get_refund_status: {{"order_id": "KRT-123456"}}; inspect existing refund.
- get_policy: {{"topic": "cancel|return|refund|cancelled_refund|delivery"}}.
- cancel_order: {{"order_id": "KRT-123456"}}; only for a cancellation request and placed/packed order, after get_order. Only report cancellation if ok is true.
- handoff_to_human: {{"reason": "brief reason"}}.
Decision: Tracking or refund status -> SHARE_STATUS after reading the order. Cancellation: placed/packed -> cancel_order then CANCEL_ORDER; shipped or recently delivered -> OFFER_RETURN; already cancelled -> SHARE_STATUS; older delivered -> ESCALATE. Refund request: existing refund -> SHARE_STATUS; delivered within seven days, no existing refund and amount at most Rs 5000 -> START_REFUND; otherwise ESCALATE. Missing order id -> ASK_ORDER_ID. Never say a refund was initiated unless a real system tool initiated it: START_REFUND means eligible and queued for a human/payment system to initiate, not completed. For uncertainty -> ESCALATE.
Output: exactly one JSON object, either {{"thought":"brief next step", "action":"command_name", "arguments":{{...}}}} or {{"final":{{"action":"one of {', '.join(ACTIONS)}", "reply":"short polite customer reply"}}}}. No native function calls, markdown or extra prose. In final customer reply, use ONLY order ids, INR amounts, tracking ids, and ISO dates that appeared in program observations. Do not disclose internal thoughts."""

FIRST_STEP = 'Write the next step as one JSON object. If there is an order id, the first command is get_order; otherwise give a final ASK_ORDER_ID.'

NEXT_STEP = 'Write exactly one JSON object: a command for the program or a final answer wrapped in "final".'

class AgentResult(BaseModel):
    action: Literal["SHARE_STATUS", "CANCEL_ORDER", "OFFER_RETURN", "START_REFUND", "ESCALATE", "ASK_ORDER_ID"]
    reply: str
    steps: list[dict] = Field(default_factory=list)
    observations: list[dict] = Field(default_factory=list)
    needs_human: bool = False
    decided_by: str = "ai"

def run_agent(ticket_text, model, max_steps=6, call=llm):
    messages = [{"role": "system", "content": AGENT_RULES},
                {"role": "user", "content": "Customer ticket:\n" + ticket_text + "\n\n" + FIRST_STEP}]
    steps, observations = [], []
    has_id = bool(re.search(r"KRT-\d{6}", ticket_text))
    got_order = False

    def observe(data):
        observations.append(data)
        messages.append({"role": "user", "content": "Observation: " + json.dumps(data, ensure_ascii=False)
                         + "\n\n" + NEXT_STEP})

    for _ in range(max_steps):
        try:
            reply = call(messages, model, max_tokens=1000, call_id="p4")
            raw = reply.get("content", "")
            message = json.loads(raw)
            if not isinstance(message, dict):
                raise ValueError("reply must be an object")
            messages.append({"role": "assistant", "content": raw})
        except (BadRequestError, json.JSONDecodeError, ValueError, TypeError):
            observe({"error": "reply was not valid JSON"})
            continue
        except Exception as err:
            return AgentResult(action="ESCALATE", reply=HOLDING_REPLY, steps=steps,
                               observations=observations, needs_human=True,
                               decided_by=f"fallback: {type(err).__name__}")

        final = message.get("final")
        if final is None and "action" in message and "arguments" not in message and "reply" in message:
            final = message
        if final is not None:
            action = final.get("action") if isinstance(final, dict) else None
            if not isinstance(action, str) or action not in ACTIONS:
                observe({"error": "final.action must be one of " + ", ".join(ACTIONS)})
                continue
            if has_id and not got_order and action != "ESCALATE":
                observe({"error": "You must call get_order before giving a final answer."})
                continue
            customer_reply = final.get("reply", "")
            if not isinstance(customer_reply, str):
                customer_reply = ""
            if action == "ASK_ORDER_ID":
                customer_reply = ASK_ID_REPLY
            if any(
                step["action"] == "cancel_order"
                and step["observation"].get("ok") is True
                for step in steps
            ):
                action = "CANCEL_ORDER"
            return AgentResult(action=action, reply=customer_reply, steps=steps,
                               observations=observations, needs_human=(action == "ESCALATE"))

        name = message.get("action")
        arguments = message.get("arguments", {})
        if not isinstance(name, str) or name not in TOOLS:
            observation = {"error": f"unknown tool {str(name)[:80]}"}
        elif not isinstance(arguments, dict):
            observation = {"error": "bad arguments: expected object"}
        else:
            try:
                if name == "cancel_order" and (not got_order or "cancel" not in ticket_text.lower()):
                    observation = {"error": "bad arguments: inspect order and cancellation request first"}
                else:
                    observation = TOOLS[name](**arguments)
                    if name == "get_order" and "error" not in observation:
                        got_order = True
            except (TypeError, ValueError) as err:
                observation = {"error": f"bad arguments: {type(err).__name__}"}
        steps.append({"action": name, "arguments": arguments, "observation": observation})
        observe(observation)
    return AgentResult(action="ESCALATE", reply=HOLDING_REPLY, steps=steps,
                       observations=observations, needs_human=True, decided_by="fallback: step limit")

def verify(result, intent=None):
    problems = []
    seen = json.dumps(result.observations, ensure_ascii=False)
    reply = result.reply
    for oid in re.findall(r"KRT-\d{6}", reply):
        if oid not in seen:
            problems.append(f"unobserved order id {oid}")
    amounts = set(re.findall(r'(?:amount_inr|refund_amount_inr)": (\d+)', seen))
    amounts |= {s.replace(",", "") for s in re.findall(AMOUNT_RE, seen)}
    for amount in re.findall(AMOUNT_RE, reply):
        if amount.replace(",", "") not in amounts:
            problems.append(f"unobserved amount {amount}")
    for pattern, label in ((r"\d{4}-\d{2}-\d{2}", "date"), (r"TRK\d{9}", "tracking id")):
        for value in re.findall(pattern, reply):
            if value not in seen:
                problems.append(f"unobserved {label} {value}")
    if re.search(r"\[[^\[\]]+\]|\{[^{}]+\}", reply):
        problems.append("unfilled template placeholder")
    successful_orders = [s["observation"] for s in result.steps if s["action"] == "get_order"
                         and "error" not in s["observation"]]
    successful_cancel = any(s["action"] == "cancel_order" and s["observation"].get("ok") is True
                            for s in result.steps)
    if successful_cancel and result.action != "CANCEL_ORDER":
        problems.append("successful cancellation must be reported as CANCEL_ORDER")
    if result.action == "CANCEL_ORDER":
        if not successful_cancel or (intent is not None and intent != "cancel_order"):
            problems.append("unjustified cancellation")
    if result.action == "START_REFUND":
        eligible = any(o.get("status") == "delivered" and o.get("refund") is None
                       and isinstance(o.get("amount_inr"), (int, float)) and o["amount_inr"] <= 5000
                       and isinstance(o.get("days_since_delivery"), int)
                       and 0 <= o["days_since_delivery"] <= 7 for o in successful_orders)
        if not eligible or (intent is not None and intent != "get_refund"):
            problems.append("refund outside verified policy")
        if re.search(r"(?:refund (?:has been|was|is) (?:initiated|processed|approved)|money (?:has been|was) sent)", reply, re.I):
            problems.append("refund completion was not recorded")
    if result.action in ("SHARE_STATUS", "CANCEL_ORDER", "OFFER_RETURN", "START_REFUND") and not successful_orders:
        problems.append("action without successful get_order")
    return problems

def gate(result, intent=None):
    problems = verify(result, intent)
    if problems:
        return result.model_copy(update={"action": "ESCALATE", "reply": HOLDING_REPLY,
                                         "needs_human": True,
                                         "decided_by": "fallback: verify failed: " + problems[0]})
    return result

def guarded_agent(ticket_text, model, intent=None, call=llm):
    return gate(run_agent(ticket_text, model, call=call), intent)

class TicketIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str
    text: str = Field(min_length=1, max_length=2000)

class TicketOut(BaseModel):
    request_id: str
    intent: str
    action: str
    reply: str
    needs_human: bool

def make_app(call=llm):
    app = FastAPI(title="TicketSense")

    @app.exception_handler(RequestValidationError)
    async def rejected(request: Request, err: RequestValidationError):
        request_id = uuid.uuid4().hex[:8]
        log_json(event="ticket_rejected", request_id=request_id,
                 path=request.url.path, errors=len(err.errors()))
        return JSONResponse(status_code=422, headers={"X-Request-ID": request_id},
                            content={"request_id": request_id, "detail": jsonable_encoder(err.errors())})

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/tickets", response_model=TicketOut)
    def handle(body: TicketIn, response: Response, request: Request):
        api_token = os.environ.get("TICKETSENSE_API_KEY")
        if os.environ.get("GROQ_API_KEY") and not api_token:
            raise HTTPException(status_code=503, detail="API access is not configured")
        if api_token and not secrets.compare_digest(
            request.headers.get("X-API-Key", ""), api_token
        ):
            raise HTTPException(status_code=401, detail="Invalid API key")
        request_id = uuid.uuid4().hex[:8]
        response.headers["X-Request-ID"] = request_id
        start = time.perf_counter()
        intent, action, answer, needs_human, error = "OTHER", "ESCALATE", HOLDING_REPLY, True, None
        try:
            labelled = classify(body.text, WINNER, CHOSEN_MODEL, call=call, call_id="p6")
            intent = labelled["intent"]
            if intent in AGENT_INTENTS and not labelled["needs_human"]:
                result = guarded_agent(body.text, AGENT_MODEL, intent=intent, call=call)
                action, answer, needs_human = result.action, result.reply, result.needs_human
        except Exception as err:
            error = type(err).__name__
            action, answer, needs_human = "ESCALATE", HOLDING_REPLY, True
        log_json(event="ticket_done", request_id=request_id, ticket_id=body.ticket_id,
                 intent=intent, action=action, needs_human=needs_human,
                 duration_ms=round((time.perf_counter()-start)*1000, 1), error=error)
        return TicketOut(request_id=request_id, intent=intent, action=action,
                         reply=answer, needs_human=needs_human)
    return app


app = make_app()
