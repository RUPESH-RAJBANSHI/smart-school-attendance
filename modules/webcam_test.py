
import cv2

for backend_name, backend in [
    ("DirectShow", cv2.CAP_DSHOW),
    ("MSMF", cv2.CAP_MSMF),
    ("Default", cv2.CAP_ANY)
]:
    for index in range(4):
        print(f"\nTesting {backend_name}, camera {index}")

        cap = cv2.VideoCapture(index, backend)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        if not cap.isOpened():
            print("Camera could not open")
            cap.release()
            continue

        ret, frame = cap.read()

        if ret and frame is not None:
            print("Frame received:", frame.shape)
            cv2.imshow("Camera Test", frame)
            cv2.waitKey(1500)
        else:
            print("No valid frame")

        cap.release()
        cv2.destroyAllWindows()
