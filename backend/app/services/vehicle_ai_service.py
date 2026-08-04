from app.ai.camera import Camera
from app.ai.yolo_detector import VehicleDetector

import cv2
import os

from datetime import datetime



class VehicleAIService:


    def __init__(self):

        self.detector = VehicleDetector()




    def capture_vehicle(
        self,
        camera_id=0
    ):


        camera = Camera(
            source=camera_id
        )


        frame = camera.read()


        camera.release()



        if frame is None:

            raise Exception(
                "Cannot capture image"
            )



        # Detect vehicle

        detections = self.detector.detect(
            frame
        )


        # Không có xe

        if len(detections) == 0:

            return {

                "image_path": None,

                "detections": [],

                "plates": []

            }



        filename = (
            datetime.now()
            .strftime(
                "%Y%m%d_%H%M%S.jpg"
            )
        )



        folder = "uploads/vehicles"


        os.makedirs(
            folder,
            exist_ok=True
        )



        path = os.path.join(
            folder,
            filename
        )



        cv2.imwrite(
            path,
            frame
        )



        return {

            "image_path": path,

            "detections": detections,

            "plates": []

        }
