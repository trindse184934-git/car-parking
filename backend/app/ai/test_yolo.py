import cv2
import os

from app.ai.yolo_detector import VehicleDetector


detector = VehicleDetector()


BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(__file__)
    )
)

image_path = os.path.join(
    BASE_DIR,
    "test_car.jpg"
)


print("Image path:", image_path)


image = cv2.imread(image_path)


if image is None:
    raise FileNotFoundError(
        f"Cannot load image: {image_path}"
    )


results = detector.detect(image)


print(results)