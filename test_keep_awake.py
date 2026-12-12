import unittest
from unittest.mock import patch

import keep_awake


class KeepAwakeTests(unittest.TestCase):
    @patch("builtins.input", return_value="")
    @patch("keep_awake.ctypes.windll.kernel32.SetThreadExecutionState", return_value=1)
    def test_restores_normal_behavior_when_stopped(self, set_state, read):
        keep_awake.main()
        self.assertEqual(set_state.call_args_list[0].args, (0x80000003,))
        self.assertEqual(set_state.call_args_list[-1].args, (0x80000000,))

    @patch("builtins.input")
    @patch("keep_awake.ctypes.windll.kernel32.SetThreadExecutionState", return_value=0)
    def test_reports_failure_to_keep_awake(self, set_state, read):
        with self.assertRaises(OSError):
            keep_awake.main()
        read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
