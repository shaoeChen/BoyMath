"""跑前端 eslint（規則 21、22、23、29），有違規就以非 0 結束。

先在 repo 根目錄 `npm ci` 安裝 eslint；設定在 `eslint.config.js`。
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    npx = shutil.which("npx")
    if npx is None:
        print("找不到 npx：先安裝 Node.js，再在 repo 根目錄跑 npm ci")
        return 1
    result = subprocess.run([npx, "--no-install", "eslint", "--max-warnings=0", "app/static"], cwd=ROOT, check=False)
    print("frontend lint OK" if result.returncode == 0 else "frontend lint FAILED")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
