from ultralytics import YOLO

from app.config.settings import settings


class VehicleDetector:

    def __init__(self):
        self.model = YOLO(settings.YOLO_MODEL_NAME)


        self.vehicle_classes = [
            "car",
            "motorcycle",
            "bus",
            "truck"
        ]


        self.conf_threshold = 0.5



    def detect(self, frame):

        if frame is None:
            return []


        results = self.model(
            frame,
            conf=self.conf_threshold
        )


        detections = []


        for result in results:

            for box in result.boxes:


                cls_id = int(
                    box.cls[0]
                )


                label = self.model.names[
                    cls_id
                ]


                if label not in self.vehicle_classes:
                    continue


                confidence = float(
                    box.conf[0]
                )


                x1, y1, x2, y2 = map(
                    int,
                    box.xyxy[0]
                )


                detections.append({

                    "class": label,

                    "confidence": round(
                        confidence,
                        3
                    ),

                    "bbox": [
                        x1,
                        y1,
                        x2,
                        y2
                    ]

                })


        return detections
