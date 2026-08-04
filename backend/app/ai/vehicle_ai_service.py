import cv2
import os

from datetime import datetime

from app.ai.camera import Camera
from app.ai.yolo_detector import VehicleDetector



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


        filename = datetime.now().strftime(
            "%Y%m%d_%H%M%S.jpg"
        )


        folder = "uploads/vehicles"


        os.makedirs(
            folder,
            exist_ok=True
        )


        image_path = os.path.join(
            folder,
            filename
        )



        cv2.imwrite(
            image_path,
            frame
        )



        return {


            "image_path":
            image_path,


            "detections":
            detections,


            "plates": []

        }
