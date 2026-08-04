import cv2


class Camera:

    def __init__(
        self,
        source=0,
        width=1280,
        height=720
    ):

        self.source = source

        self.camera = cv2.VideoCapture(
            self.source
        )


        if not self.camera.isOpened():
            raise Exception(
                f"Cannot open camera: {source}"
            )


        self.camera.set(
            cv2.CAP_PROP_FRAME_WIDTH,
            width
        )

        self.camera.set(
            cv2.CAP_PROP_FRAME_HEIGHT,
            height
        )


    def read(self):

        success, frame = self.camera.read()

        if not success:
            return None

        return frame



    def release(self):

        if self.camera:
            self.camera.release()



    def __del__(self):

        self.release()