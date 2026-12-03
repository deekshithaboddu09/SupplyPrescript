
from fastapi import APIRouter, Depends, HTTPException

from backend.models.shipment import (
    DecisionRequest,
    DecisionSubmissionRequest,
    DecisionOption,
)
from backend.services.prescriptive_engine import evaluate_options
from backend.database.db import get_connection
from backend.api.dependencies import get_current_user
from backend.api.routes import load_shipments

router = APIRouter(tags=["decisions"])


# Trusted decision options maintained by the backend.
# Client-submitted cost and delay values are never trusted.
DECISION_OPTIONS = {
    "SHP-4092": {
        "opt-a": {
            "name": "Option A: Air Freight Expedite",
            "cost": 24500,
            "delay_days": 0,
        },
        "opt-b": {
            "name": "Option B: Switch Supplier",
            "cost": 12800,
            "delay_days": 1.5,
        },
        "opt-c": {
            "name": "Option C: Accept Delay",
            "cost": 0,
            "delay_days": 4.0,
        },
    },
    "SHP-1044": {
        "opt-a": {
            "name": "Option A: Secondary Air Courier",
            "cost": 14000,
            "delay_days": 0,
        },
        "opt-b": {
            "name": "Option B: Local Inventory Reserve",
            "cost": 8500,
            "delay_days": 1.0,
        },
        "opt-c": {
            "name": "Option C: Accept Delay",
            "cost": 0,
            "delay_days": 3.0,
        },
    },
    "SHP-7703": {
        "opt-a": {
            "name": "Option A: Priority Customs Expedite",
            "cost": 6500,
            "delay_days": 0,
        },
        "opt-b": {
            "name": "Option B: Alternate Carrier Reroute",
            "cost": 3200,
            "delay_days": 0.5,
        },
        "opt-c": {
            "name": "Option C: Accept Delay",
            "cost": 0,
            "delay_days": 1.5,
        },
    },
}


def get_authoritative_shipment(shipment_id):
    shipments = load_shipments()

    for shipment in shipments:
        if shipment.get("id") == shipment_id:
            return shipment

    raise HTTPException(
        status_code=404,
        detail="Shipment not found",
    )


def get_authoritative_option(shipment, option_id):
    shipment_id = shipment["id"]

    options = DECISION_OPTIONS.get(shipment_id)

    # Normal shipments can only use the standard delivery option.
    if options is None and str(shipment.get("status", "")).upper() == "NORMAL":
        options = {
            "opt-std": {
                "name": "Standard Delivery Plan",
                "cost": 0,
                "delay_days": 0,
            }
        }

    if not options or option_id not in options:
        raise HTTPException(
            status_code=400,
            detail="Selected option is not available for this shipment",
        )

    option_data = options[option_id]

    return DecisionOption(
        id=option_id,
        name=option_data["name"],
        cost=option_data["cost"],
        delay_days=option_data["delay_days"],
    )


# Evaluate decision options
@router.post("/decisions/evaluate")
def evaluate_decision(
    request: DecisionRequest,
    current_user=Depends(get_current_user),
):
    results = evaluate_options(
        request.penalty,
        request.current_delay_days,
        request.options,
    )

    return {
        "shipment_id": request.shipment_id,
        "method": "linear_delay_penalty_demo_rule",
        "recommendation": results[0].model_dump() if results else None,
        "options": [result.model_dump() for result in results],
        "notice": (
            "Demo estimate based on supplied assumptions; "
            "validate with real operational data before business use."
        ),
    }


# Submit a decision for Admin approval
@router.post("/decisions/submit")
def submit_decision(
    request: DecisionSubmissionRequest,
    current_user=Depends(get_current_user),
):
    # Fetch authoritative shipment data from the backend.
    shipment = get_authoritative_shipment(request.shipment_id)

    penalty = float(shipment["penalty"])
    current_delay_days = float(shipment["delay_days"])

    # Only use the option ID supplied by the client.
    # Ignore its name, cost and delay values.
    selected_option = get_authoritative_option(
        shipment,
        request.selected_option.id,
    )

    results = evaluate_options(
        penalty,
        current_delay_days,
        [selected_option],
    )

    if not results:
        raise HTTPException(
            status_code=400,
            detail="Unable to evaluate the selected decision option",
        )

    result = results[0]

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO decisions (
                user_id,
                shipment_id,
                option_id,
                option_name,
                cost,
                delay_days,
                penalty,
                penalty_avoided,
                net_benefit,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                current_user["id"],
                shipment["id"],
                selected_option.id,
                selected_option.name,
                selected_option.cost,
                selected_option.delay_days,
                penalty,
                result.penalty_avoided,
                result.net_benefit,
            ),
        )

        decision_id = cursor.lastrowid
        connection.commit()

        saved_decision = connection.execute(
            """
            SELECT *
            FROM decisions
            WHERE id = ?
            """,
            (decision_id,),
        ).fetchone()

        return {
            "message": (
                "Decision submitted successfully. "
                "Waiting for Admin approval."
            ),
            "decision": dict(saved_decision),
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# Get decisions submitted by the logged-in user
@router.get("/decisions/my")
def get_my_decisions(
    current_user=Depends(get_current_user),
):
    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT *
            FROM decisions
            WHERE user_id = ?
            ORDER BY submitted_at DESC
            """,
            (current_user["id"],),
        ).fetchall()

        return {
            "decisions": [dict(row) for row in rows]
        }

    finally:
        connection.close()
