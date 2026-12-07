import unittest
from timeline import map_cues


class TimelineTests(unittest.TestCase):
    def test_trim_reorder_and_repeat(self):
        cues = [[2, 5, 'a'], [10, 14, 'removed'], [31, 34, 'b']]
        self.assertEqual(map_cues([[30,35],[0,6],[30,35]],cues),
                         [[1,4,'b'],[7,10,'a'],[12,15,'b']])

    def test_crossing_cut_needs_editor(self):
        with self.assertRaises(ValueError):
            map_cues([[0,4]],[[2,5,'partially cut']])

    def test_exclusive_boundary(self):
        self.assertEqual(map_cues([[5,10]],[[3,5,'gone'],[5,10,'kept']]),[[0,5,'kept']])
