"""An image whose array is written in place reaches the video.

Run it directly (`python tests/test_texture_cache.py`) or with pytest.

The renderer keeps one texture per pixel ARRAY (`TextureCache`, keyed by
`id(pixels)`). It used to stop there: an array written in place, or handed
again to `set_pixels` (an RGBA uint8 array is kept as the same object), was
never uploaded again. The video showed the first picture, `render_frame` (a
fresh process, a fresh cache) showed the current one, and the video jumped to
the current one whenever the cache flushed (every 64 new textures). Every
lookup now compares a CRC-32 of the bytes with the uploaded one and writes
changed bytes into the SAME texture, so the bind group, the recorded commands
and the bundles stay valid.

The cache tests drive `TextureCache` with a stand-in device (no GPU); the last
test renders a scene's video frames (GPU).
"""
import os
import sys
import tempfile

import numpy as np

from janim import Group, ImageMobject, Scene, ValueTracker
from janim.backend.wgpu.records import TextureCache
from janim.backend.wgpu.uniforms import RenderStats


class _Texture:
    def create_view(self):
        return object()


class _Device:
    def __init__(self, log):
        self.log = log

    def create_texture(self, **_):
        texture = _Texture()
        self.log["textures"].append(texture)
        return texture

    def create_bind_group(self, **_):
        return object()


class _Queue:
    def __init__(self, log):
        self.log = log

    def write_texture(self, destination, data, layout, size):
        self.log["writes"].append((destination["texture"], bytes(memoryview(data).cast("B")), layout, size))


class _GPU:
    def __init__(self):
        self.log = {"textures": [], "writes": []}
        self.device = _Device(self.log)
        self.queue = _Queue(self.log)


def _cache():
    gpu = _GPU()
    return TextureCache(gpu, RenderStats(), layout=None, sampler=None), gpu.log


def _rgba(value, size=(4, 6)):
    pixels = np.zeros((*size, 4), dtype=np.uint8)
    pixels[..., :3] = value
    pixels[..., 3] = 255
    return pixels


def test_unchanged_array_is_uploaded_once():
    cache, log = _cache()
    pixels = _rgba(10)
    first = cache.get(pixels)
    for _ in range(3):
        assert cache.get(pixels) is first
    assert len(log["textures"]) == 1 and len(log["writes"]) == 1, (len(log["textures"]), len(log["writes"]))


def test_in_place_write_is_uploaded_into_the_same_texture():
    cache, log = _cache()
    pixels = _rgba(10)
    group = cache.get(pixels)
    pixels[1, 2, :3] = (200, 100, 50)
    assert cache.get(pixels) is group, "a new bind group would retire the recorded commands"
    assert len(log["writes"]) == 2, f"an array written in place was not uploaded again ({len(log['writes'])} writes)"
    assert len(log["textures"]) == 1, "the same texture is rewritten, not a new one made"
    texture, data, layout, size = log["writes"][-1]
    assert texture is log["textures"][0]
    assert data == pixels.tobytes()
    assert layout["bytes_per_row"] == 6 * 4 and size == (6, 4, 1), (layout, size)
    assert cache.get(pixels) is group and len(log["writes"]) == 2, "uploaded again although nothing changed"


def test_set_pixels_with_the_same_array_is_uploaded():
    cache, log = _cache()
    buffer = _rgba(0)
    image = ImageMobject(buffer, height=1.0)
    assert image.pixels is buffer, "an RGBA uint8 array is kept as the same object"
    cache.get(image.pixels)
    buffer[..., :3] = 90
    image.set_pixels(buffer)
    cache.get(image.pixels)
    assert len(log["writes"]) == 2 and log["writes"][-1][1] == buffer.tobytes()


def test_copies_share_one_texture_and_see_the_write():
    cache, log = _cache()
    image = ImageMobject(_rgba(30), height=1.0)
    twin = image.copy()
    assert twin.pixels is image.pixels, "copy() shares the pixels"
    group = cache.get(image.pixels)
    image.pixels[..., 0] = 77
    assert cache.get(twin.pixels) is group and cache.get(image.pixels) is group
    assert len(log["writes"]) == 2, len(log["writes"])


def test_gradient_ramp_written_in_place_is_uploaded():
    cache, log = _cache()
    ramp = np.zeros((1024, 4), dtype=np.float32)
    cache.get(ramp, ramp=True)
    ramp[:, 0] = np.linspace(0, 1, 1024, dtype=np.float32)
    cache.get(ramp, ramp=True)
    assert len(log["writes"]) == 2
    _, data, layout, size = log["writes"][-1]
    assert data == ramp.tobytes() and layout["bytes_per_row"] == 1024 * 16 and size == (1024, 1, 1), (layout, size)


def test_array_resized_in_place_gets_a_new_texture():
    cache, log = _cache()
    pixels = _rgba(5, (2, 2))
    old = cache.get(pixels)
    pixels.resize((3, 5, 4), refcheck=False)
    assert cache.get(pixels) is not old
    assert len(log["textures"]) == 2 and log["writes"][-1][3] == (5, 3, 1)
    assert any(entry[3] is old for entry in cache.pending), "the old texture waits for the frame to end"


class _InPlace(Scene):
    """Two 8×8 images brightened by 20 every frame: one written in place, one also re-set."""

    def construct(self):
        quiet, announced = _rgba(0, (8, 8)), _rgba(0, (8, 8))
        left = ImageMobject(quiet, height=3).move_to((-3, 0, 0))
        right = ImageMobject(announced, height=3).move_to((3, 0, 0))
        clock = ValueTracker(0)
        state = {"value": 0}

        def brighten(_, dt):
            if dt > 0:
                state["value"] += 20
            quiet[..., :3] = state["value"]
            announced[..., :3] = state["value"]
            right.set_pixels(announced)

        clock.add_updater(brighten)
        self.add(clock, Group(left, right))
        self.wait(0.5)


def test_video_frames_follow_an_array_written_in_place():
    frames = []
    with tempfile.TemporaryDirectory() as folder:
        _InPlace(
            output=os.path.join(folder, "in_place.mp4"),
            fps=10,
            resolution=(320, 180),
            frame_tap=lambda index, pixels: frames.append(np.frombuffer(pixels, np.uint8).reshape(180, 320, 3).copy()),
        ).render()
    left = [int(frame[90, 80, 0]) for frame in frames]
    right = [int(frame[90, 240, 0]) for frame in frames]
    assert left == [20, 40, 60, 80, 100], f"written in place: {left}"
    assert right == left, f"written in place and set_pixels(same array): {right}"


def main():
    failures = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print(f"OK  {name}")
            except AssertionError as error:
                failures += 1
                print(f"BAD {name}: {error}")
    print("all tests passed" if not failures else f"{failures} test(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
