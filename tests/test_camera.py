import threading

import numpy as np
import pytest

import modules.camera as camera_module


class FakeCapture:
    def __init__(self, opened, read=None):
        self.opened = opened
        self.reader = read
        self.released = False
        self.release_thread = None

    def isOpened(self):
        return self.opened

    def set(self, property_id, value):
        return True

    def read(self):
        return self.reader()

    def release(self):
        self.released = True
        self.release_thread = threading.get_ident()


def make_camera_stream(read, monkeypatch):
    capture = FakeCapture(True, read)
    monkeypatch.setattr(
        camera_module,
        "_open_camera_capture",
        lambda source: capture,
    )
    camera = object.__new__(camera_module.CameraStream)
    camera.source = 0
    camera.frame = None
    camera.frame_time = None
    camera.frame_count = 0
    camera.running = True
    camera.lock = threading.Lock()
    camera.error = None
    camera.thread = None
    camera.cap = None
    camera.first_read_failure_time = None
    camera.read_failure_error = None
    camera.ready_event = threading.Event()
    camera.owns_pc_camera = False
    return camera


def test_create_camera_stream_uses_default_pc_webcam(monkeypatch):
    created = []

    def fake_camera_stream(source):
        created.append(source)
        return "camera"

    monkeypatch.setattr(camera_module, "CameraStream", fake_camera_stream)

    result = camera_module.create_camera_stream("PC webcam")

    assert result == "camera"
    assert created == [0]


def test_create_camera_stream_builds_android_video_url(monkeypatch):
    created = []

    def fake_camera_stream(source):
        created.append(source)
        return "camera"

    monkeypatch.setattr(camera_module, "CameraStream", fake_camera_stream)

    result = camera_module.create_camera_stream(
        "Android IP camera",
        "http://192.168.1.3:8080",
    )

    assert result == "camera"
    assert created == ["http://192.168.1.3:8080/video"]


def test_create_camera_stream_requires_android_address():
    with pytest.raises(ValueError, match="Enter your Android camera address"):
        camera_module.create_camera_stream("Android IP camera")


def test_create_camera_stream_rejects_unknown_source():
    with pytest.raises(ValueError, match="Select a supported camera source"):
        camera_module.create_camera_stream("Unknown camera")


def test_create_camera_stream_reuses_healthy_stream(monkeypatch):
    existing_stream = type(
        "ExistingStream",
        (),
        {"source": 0, "running": True, "error": None},
    )()

    def unexpected_camera_stream(source):
        raise AssertionError("A matching healthy stream should be reused")

    monkeypatch.setattr(
        camera_module,
        "CameraStream",
        unexpected_camera_stream,
    )

    assert camera_module.create_camera_stream(
        "PC webcam",
        existing_stream=existing_stream,
    ) is existing_stream


def test_replace_camera_stream_preserves_existing_stream_on_failure(monkeypatch):
    class FakeStream:
        def __init__(self, source, error=None):
            self.source = source
            self.running = error is None
            self.error = error
            self.stop_calls = 0

        def stop(self):
            self.stop_calls += 1
            self.running = False

    existing_stream = FakeStream(0)
    failed_stream = FakeStream(
        "http://192.168.1.3:8080/video",
        "Android camera unavailable",
    )
    monkeypatch.setattr(
        camera_module,
        "CameraStream",
        lambda source: failed_stream,
    )

    active_stream, error = camera_module.replace_camera_stream(
        existing_stream,
        "Android IP camera",
        "http://192.168.1.3:8080",
    )

    assert active_stream is existing_stream
    assert error == "Android camera unavailable"
    assert existing_stream.stop_calls == 0
    assert failed_stream.stop_calls == 1


def test_replace_camera_stream_stops_existing_after_candidate_opens(monkeypatch):
    class FakeStream:
        def __init__(self, source):
            self.source = source
            self.running = True
            self.error = None
            self.stop_calls = 0

        def stop(self):
            self.stop_calls += 1
            self.running = False

    existing_stream = FakeStream(0)
    candidate_stream = FakeStream("http://192.168.1.3:8080/video")
    monkeypatch.setattr(
        camera_module,
        "CameraStream",
        lambda source: candidate_stream,
    )

    active_stream, error = camera_module.replace_camera_stream(
        existing_stream,
        "Android IP camera",
        "http://192.168.1.3:8080",
    )

    assert active_stream is candidate_stream
    assert error is None
    assert existing_stream.stop_calls == 1


def test_pc_webcam_prefers_directshow_on_windows(monkeypatch):
    capture = FakeCapture(True)
    calls = []

    def fake_video_capture(*args):
        calls.append(args)
        return capture

    monkeypatch.setattr(camera_module.os, "name", "nt")
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", fake_video_capture)

    result = camera_module._open_camera_capture(0)

    assert result is capture
    assert calls == [(0, camera_module.cv2.CAP_DSHOW)]


def test_android_camera_uses_ffmpeg_with_bounded_timeouts(monkeypatch):
    capture = FakeCapture(True)
    calls = []

    def fake_video_capture(*args):
        calls.append(args)
        return capture

    monkeypatch.setattr(camera_module.cv2, "VideoCapture", fake_video_capture)

    result = camera_module._open_camera_capture(
        "http://192.168.1.3:8080/video",
    )

    assert result is capture
    assert calls == [
        (
            "http://192.168.1.3:8080/video",
            camera_module.cv2.CAP_FFMPEG,
            [
                camera_module.cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                camera_module.CAMERA_FFMPEG_OPEN_TIMEOUT_MILLISECONDS,
                camera_module.cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                1500,
            ],
        )
    ]


def test_pc_webcam_falls_back_when_directshow_cannot_open(monkeypatch):
    directshow_capture = FakeCapture(False)
    default_capture = FakeCapture(True)
    captures = iter([directshow_capture, default_capture])
    calls = []

    def fake_video_capture(*args):
        calls.append(args)
        return next(captures)

    monkeypatch.setattr(camera_module.os, "name", "nt")
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", fake_video_capture)

    result = camera_module._open_camera_capture(0)

    assert result is default_capture
    assert directshow_capture.released
    assert calls == [(0, camera_module.cv2.CAP_DSHOW), (0,)]


def test_camera_stream_opens_reads_and_releases_on_capture_thread(monkeypatch):
    read_started = threading.Event()
    finish_read = threading.Event()
    thread_ids = {}

    def read():
        thread_ids["read"] = threading.get_ident()
        read_started.set()
        finish_read.wait(timeout=2)
        return True, np.zeros((480, 640, 3), dtype=np.uint8)

    capture = FakeCapture(True, read)

    def open_capture(source):
        thread_ids["open"] = threading.get_ident()
        return capture

    monkeypatch.setattr(camera_module, "_open_camera_capture", open_capture)
    caller_thread = threading.get_ident()
    camera = camera_module.CameraStream(0)

    assert read_started.wait(timeout=1)
    finish_read.set()
    camera.stop()

    assert camera.error is None
    assert camera.frame_count == 1
    assert thread_ids["open"] == thread_ids["read"]
    assert capture.release_thread == thread_ids["open"]
    assert thread_ids["open"] != caller_thread


def test_camera_stream_prevents_concurrent_pc_webcam_captures(monkeypatch):
    read_started = threading.Event()
    finish_read = threading.Event()

    def read():
        read_started.set()
        finish_read.wait(timeout=2)
        return True, np.zeros((480, 640, 3), dtype=np.uint8)

    monkeypatch.setattr(
        camera_module,
        "_open_camera_capture",
        lambda source: FakeCapture(True, read),
    )
    first_camera = camera_module.CameraStream(0)

    try:
        assert read_started.wait(timeout=1)
        second_camera = camera_module.CameraStream(0)

        assert second_camera.error == (
            "The PC webcam is already in use by another live camera view. "
            "Stop the camera in the other tab or page, then retry."
        )
        assert second_camera.thread is None
    finally:
        finish_read.set()
        first_camera.stop()

    assert camera_module._PC_CAMERA_OWNER is None


def test_camera_stream_reports_open_failure_and_releases_capture(monkeypatch):
    capture = FakeCapture(False)
    monkeypatch.setattr(
        camera_module,
        "_open_camera_capture",
        lambda source: capture,
    )

    camera = camera_module.CameraStream(0)

    assert camera.error is not None
    assert "Could not open the PC webcam" in camera.error
    assert capture.released


def test_prepare_camera_frame_preserves_bgr_and_normalizes_channels():
    bgr_frame = np.array([[[10, 80, 200]]], dtype=np.uint8)
    gray_frame = np.array([[80]], dtype=np.uint8)
    bgra_frame = np.array([[[10, 80, 200, 255]]], dtype=np.uint8)

    assert np.array_equal(
        camera_module._prepare_camera_frame(bgr_frame),
        bgr_frame,
    )
    assert np.array_equal(
        camera_module._prepare_camera_frame(gray_frame),
        np.array([[[80, 80, 80]]], dtype=np.uint8),
    )
    assert np.array_equal(
        camera_module._prepare_camera_frame(bgra_frame),
        bgr_frame,
    )


def test_prepare_camera_frame_rejects_empty_or_unsupported_frames():
    assert camera_module._prepare_camera_frame(None) is None
    assert camera_module._prepare_camera_frame(
        np.empty((0, 0, 3), dtype=np.uint8)
    ) is None
    assert camera_module._prepare_camera_frame(
        np.zeros((2, 2, 2), dtype=np.uint8)
    ) is None


def test_camera_preview_refreshes_at_continuous_update_boundary():
    assert not camera_module.should_refresh_camera_preview(10.0, 10.099)
    assert camera_module.should_refresh_camera_preview(10.0, 10.101)


def test_camera_stream_recovers_from_a_transient_read_failure(monkeypatch):
    now = [10.0]
    reads = [(False, None), (True, np.zeros((4, 4, 3), dtype=np.uint8))]
    camera = None

    def read():
        result = reads.pop(0)
        if result[0]:
            camera.running = False
        return result

    monkeypatch.setattr(camera_module.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(
        camera_module.time,
        "sleep",
        lambda seconds: now.__setitem__(0, now[0] + seconds),
    )
    camera = make_camera_stream(read, monkeypatch)

    camera.update()

    assert camera.error is None
    assert camera.frame_count == 1
    assert camera.first_read_failure_time is None


def test_camera_stream_errors_after_sustained_read_failures(monkeypatch):
    now = [10.0]

    def read():
        return False, None

    monkeypatch.setattr(camera_module.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(
        camera_module.time,
        "sleep",
        lambda seconds: now.__setitem__(0, now[0] + seconds),
    )
    camera = make_camera_stream(read, monkeypatch)

    camera.update()

    assert camera.error == (
        "The camera stopped sending frames. Check the camera and restart live video."
    )
    assert camera.running is False
    assert now[0] >= (
        10.0 + camera_module.CAMERA_READ_FAILURE_TIMEOUT_SECONDS
    )
