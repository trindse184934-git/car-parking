from app.ai.camera import Camera
import cv2


camera = Camera(
    source=0
)


frame = camera.read()


if frame is None:
    print("Camera failed")

else:

    print("Camera OK")

    cv2.imwrite(
        "test_capture.jpg",
        frame
    )


camera.release()