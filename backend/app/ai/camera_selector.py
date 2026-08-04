import cv2


def list_cameras(
    max_devices=10
):

    cameras = []


    for i in range(max_devices):

        camera = cv2.VideoCapture(i)


        if camera.isOpened():

            cameras.append(i)

            camera.release()


    return cameras



if __name__ == "__main__":

    available = list_cameras()


    if len(available) == 0:

        print(
            "No camera found"
        )

    else:

        print(
            "Available cameras:"
        )

        for cam in available:
            print(
                f"Camera ID: {cam}"
            )