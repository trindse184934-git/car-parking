import boto3


def handler(event, context):
    task = event["task"]
    image = {"S3Object": {"Bucket": event["image_bucket"], "Name": event["image_key"]}}
    client = boto3.client("rekognition")

    if task == "SLOT_OCCUPANCY":
        response = client.detect_labels(Image=image, MaxLabels=20, MinConfidence=60)
        labels = response.get("Labels", [])
        vehicle_labels = {"Car", "Vehicle", "Truck", "Motorcycle", "Bus"}
        matches = [label for label in labels if label.get("Name") in vehicle_labels]
        best = max(matches, key=lambda label: label["Confidence"], default=None)
        return {
            "request_id": event["request_id"],
            "success": True,
            "occupied": best is not None,
            "confidence": round((best["Confidence"] / 100), 4) if best else 0,
            "provider": "REKOGNITION",
        }

    raise ValueError("Unsupported task")
