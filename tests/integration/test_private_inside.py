"""What git has encrypted in one of memfor's own folders does not go out without its filter.

The table, and what each cell asks, stands in `test_private_stays`. It is a module of its
own so that both run side by side.
"""

import unittest

import tests.integration.test_private_stays as table


class PrivateInsideTest(table.Cells):
    """In `work/`, which memfor makes."""


table.fill(PrivateInsideTest, table.INSIDE)

if __name__ == "__main__":
    unittest.main()
