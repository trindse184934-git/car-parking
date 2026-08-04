from functools import lru_cache

from fastapi import APIRouter, UploadFile, File
from fastapi.responses import JSONResponse


router = APIRouter(
    prefix="/ai",
    tags=["AI Detection"]
)


@lru_cache
def get_detector():
    from app.ai.yolo_detector import VehicleDetector

    return VehicleDetector()



@router.post("/detect")
async def detect_vehicle(
    file: UploadFile = File(...)
):

    import cv2
    import numpy as np


    contents = await file.read()


    np_arr = np.frombuffer(
        contents,
        np.uint8
    )


    frame = cv2.imdecode(
        np_arr,
        cv2.IMREAD_COLOR
    )


    if frame is None:
        return JSONResponse(
            status_code=400,
            content={
                "error": "Invalid image"
            }
        )


    detections = get_detector().detect(
        frame
    )


    return {

        "total": len(detections),

        "detections": detections

    }
