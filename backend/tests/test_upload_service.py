from app.services.upload_service import build_upload_key


def test_upload_keys_are_scoped_by_category_and_user():
    plate_key = build_upload_key(7, "plate", "image/jpeg")
    slot_key = build_upload_key(7, "slot", "image/png")

    assert plate_key.startswith("plates/7/")
    assert plate_key.endswith(".jpg")
    assert slot_key.startswith("slot-observations/7/")
    assert slot_key.endswith(".png")
