import unittest
from contextlib import redirect_stdout
from io import StringIO

from src.main import main


class MainTest(unittest.TestCase):
    def test_main_prints_project_name(self):
        output = StringIO()
        with redirect_stdout(output):
            main()
        self.assertEqual(output.getvalue(), "Банковская система\n")
