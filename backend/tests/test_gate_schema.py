import pytest
from pydantic import ValidationError

from app.schemas.gate import GateCheckInRequest, GateCheckOutRequest


def test_gate_check_in_request_requires_a_manual_plate_and_uploaded_image():
    with pytest.raises(ValidationError):
        GateCheckInRequest(qr_token="qr", event_id="event")

    with pytest.raises(ValidationError):
        GateCheckInRequest(qr_token="qr", event_id="event", plate_number="51A12345")

    request = GateCheckInRequest(qr_token="qr", event_id="event", plate_number="51A12345", image_key="plates/1/car.jpg")
    assert request.plate_number == "51A12345"


def test_confirmed_gate_check_out_requires_exit_plate_and_image():
    with pytest.raises(ValidationError):
        GateCheckOutRequest(qr_token="qr", event_id="event", confirmed=True)

    request = GateCheckOutRequest(
        qr_token="qr",
        event_id="event",
        confirmed=True,
        plate_number="51A12345",
        image_key="plates/1/exit.jpg",
    )
    assert request.confirmed is True


def test_denied_gate_check_out_does_not_require_exit_evidence():
    request = GateCheckOutRequest(qr_token="qr", event_id="event", confirmed=False)
    assert request.confirmed is False
