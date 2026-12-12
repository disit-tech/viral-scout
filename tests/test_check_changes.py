import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from viral_scout import check


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class VisualChanges(unittest.TestCase):
    def test_a_dissolve_counts_as_a_change(self):
        with tempfile.TemporaryDirectory() as d:
            mp4 = Path(d) / "dissolve.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y",
                            "-f", "lavfi", "-i", "color=c=0x202020:s=108x192:r=30:d=3",
                            "-f", "lavfi", "-i", "color=c=0xe0e0e0:s=108x192:r=30:d=3",
                            "-filter_complex", "[0][1]xfade=transition=fade:duration=0.5:offset=2.5",
                            "-pix_fmt", "yuv420p", str(mp4)], check=True)
            found = check.visual_changes(mp4)
            self.assertEqual(len(found), 1, found)
            self.assertAlmostEqual(found[0], 2.75, delta=0.3)

    def test_a_still_shot_has_no_change(self):
        with tempfile.TemporaryDirectory() as d:
            mp4 = Path(d) / "still.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x406080:s=108x192:r=30:d=3",
                            "-pix_fmt", "yuv420p", str(mp4)], check=True)
            self.assertEqual(check.visual_changes(mp4), [])


if __name__ == "__main__":
    unittest.main()
