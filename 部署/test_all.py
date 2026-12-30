# -*- coding: utf-8 -*-
"""一键跑全部单元测试。

用法：
    python 部署/test_all.py            # 跑 测试/ 下所有 test_*.py
    python 部署/test_all.py -v         # 详细输出
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DIR = os.path.join(ROOT, "测试")
SRC = os.path.join(ROOT, "源代码")


def main():
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    os.chdir(ROOT)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TEST_DIR, pattern="test_*.py")
    verbosity = 2 if "-v" in sys.argv else 1
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    print("\n合计 %d 项，失败 %d 项，错误 %d 项" % (total, len(result.failures), len(result.errors)))
    if failed:
        print("测试未全部通过，禁止发布。")
        return 1
    print("全部测试通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
