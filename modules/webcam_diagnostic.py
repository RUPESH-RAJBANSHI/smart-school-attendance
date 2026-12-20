
import cv2
import time

tests = [
    ("DirectShow_Default", cv2.CAP_DSHOW, None, 640, 480),
    ("DirectShow_MJPG", cv2.CAP_DSHOW, "MJPG", 640, 480),
    ("DirectShow_YUY2", cv2.CAP_DSHOW, "YUY2", 640, 480),
    ("DirectShow_HD", cv2.CAP_DSHOW, "MJPG", 1280, 720),
    ("Default_Backend", cv2.CAP_ANY, None, 640, 480),
]

for name, backend, fmt, width, height in tests:
    print(f"\nTesting: {name}")

    cap = cv2.VideoCapture(0, backend)

    if not cap.isOpened():
        print("Could not open camera")
        cap.release()
        continue

    if fmt:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fmt))

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    print("Backend:", cap.get(cv2.CAP_PROP_BACKEND))
    print("Requested format:", fmt or "Default")
    print("Actual width:", cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    print("Actual height:", cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    frame = None
    success = False

    for _ in range(10):
        success, frame = cap.read()
        time.sleep(0.1)

    if success and frame is not None:
        print("Frame shape:", frame.shape)
        print("Brightness:", frame.mean())
        cv2.imwrite(f"{name}.jpg", frame)
        print("Saved:", f"{name}.jpg")
    else:
        print("Failed to read frame")

    cap.release()

print("\nAll tests completed.")
