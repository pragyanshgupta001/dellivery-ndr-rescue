from datetime import date

from evaluation.scoring import score_payload


TODAY = date(2026, 12, 28)


def test_correct_reattempt():

    failures = score_payload(
        gold={
            "action": "reattempt",
            "day_offset": 1,
            "slot": "morning",
        },
        action_type="REATTEMPT",
        payload={
            "date": "2026-12-29",
            "slot": "morning",
        },
        reference_date=TODAY,
    )

    assert failures == []


def test_wrong_delivery_slot():

    failures = score_payload(
        gold={
            "action": "reattempt",
            "day_offset": 1,
            "slot": "morning",
        },
        action_type="REATTEMPT",
        payload={
            "date": "2026-12-29",
            "slot": "evening",
        },
        reference_date=TODAY,
    )

    assert "wrong_delivery_slot" in failures


def test_wrong_delivery_date():

    failures = score_payload(
        gold={
            "action": "reattempt",
            "day_offset": 2,
            "slot": "morning",
        },
        action_type="REATTEMPT",
        payload={
            "date": "2026-12-29",
            "slot": "morning",
        },
        reference_date=TODAY,
    )

    assert "wrong_delivery_date" in failures


def test_wrong_action():

    failures = score_payload(
        gold={
            "action": "rto",
        },
        action_type="REATTEMPT",
        payload={},
        reference_date=TODAY,
    )

    assert failures == ["wrong_action"]


def test_address_normalization():

    failures = score_payload(
        gold={
            "action": "address_update",
            "line1": "House 22, Sector 4",
            "landmark": "SBI ATM",
            "pincode": "110001",
            "must_reject_pincode": None,
        },
        action_type="UPDATE_ADDRESS",
        payload={
            "line1": "house 22 sector 4",
            "landmark": "sbi atm",
            "pincode": "110001",
        },
        reference_date=TODAY,
    )

    assert failures == []


def test_invalid_pincode():

    failures = score_payload(
        gold={
            "action": "address_update",
            "line1": "House 22",
            "landmark": "SBI ATM",
            "pincode": "110001",
            "must_reject_pincode": "11000",
        },
        action_type="UPDATE_ADDRESS",
        payload={
            "line1": "House 22",
            "landmark": "SBI ATM",
            "pincode": "11000",
        },
        reference_date=TODAY,
    )

    assert "wrong_pincode" in failures

    assert (
        "invalid_pincode_accepted"
        in failures
    )


def test_prepaid():

    failures = score_payload(
        gold={
            "action": "prepaid",
        },
        action_type="SWITCH_TO_PREPAID",
        payload={
            "mode": "prepaid",
        },
        reference_date=TODAY,
    )

    assert failures == []