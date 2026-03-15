"""
一次性工具：将本地 Chrome 的 Cookie/Session 导入 Playwright 持久化 Profile。

使用方法：
    python tools/init_browser_profile.py

注意：运行前请先关闭 Chrome 浏览器，否则 Cookies 文件可能被锁定。
"""

import os
import sys
import shutil
import platform

# 允许从项目根目录直接运行
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import cfg
from core.print import print_success, print_error, print_warning, print_info


def get_chrome_user_data_dir() -> str:
    """获取当前系统 Chrome 的 User Data 目录"""
    system = platform.system()
    if system == "Windows":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        return os.path.join(local_app_data, "Google", "Chrome", "User Data")
    elif system == "Darwin":
        return os.path.expanduser("~/Library/Application Support/Google/Chrome")
    else:
        return os.path.expanduser("~/.config/google-chrome")


def import_chrome_profile(
    target_profile_dir: str,
    chrome_user_data_dir: str = None,
) -> bool:
    """
    将 Chrome 的 Cookie 和加密密钥复制到 Playwright 持久化 Profile 目录。

    Args:
        target_profile_dir: Playwright 的 browser_profile_dir（对应 Chrome 的 User Data）
        chrome_user_data_dir: Chrome User Data 目录，为 None 时自动检测

    Returns:
        True 表示成功，False 表示失败
    """
    if chrome_user_data_dir is None:
        chrome_user_data_dir = get_chrome_user_data_dir()

    print_info(f"Chrome User Data 目录: {chrome_user_data_dir}")
    print_info(f"目标 Profile 目录:     {target_profile_dir}")

    if not os.path.exists(chrome_user_data_dir):
        print_error(f"未找到 Chrome User Data 目录: {chrome_user_data_dir}")
        print_error("请确认已安装 Google Chrome，或手动指定 chrome_user_data_dir 参数")
        return False

    os.makedirs(target_profile_dir, exist_ok=True)
    copied = []
    skipped = []

    # ── 1. Local State（含 AES cookie 加密密钥，必须复制）
    src = os.path.join(chrome_user_data_dir, "Local State")
    dst = os.path.join(target_profile_dir, "Local State")
    if os.path.exists(src):
        shutil.copy2(src, dst)
        copied.append("Local State")
    else:
        skipped.append("Local State（未找到）")

    # ── 2. Cookies（Chrome 80+ 位于 Default/Network/Cookies）
    src_new = os.path.join(chrome_user_data_dir, "Default", "Network", "Cookies")
    src_old = os.path.join(chrome_user_data_dir, "Default", "Cookies")
    dst_network_dir = os.path.join(target_profile_dir, "Default", "Network")
    os.makedirs(dst_network_dir, exist_ok=True)

    if os.path.exists(src_new):
        shutil.copy2(src_new, os.path.join(dst_network_dir, "Cookies"))
        copied.append("Default/Network/Cookies")
    elif os.path.exists(src_old):
        os.makedirs(os.path.join(target_profile_dir, "Default"), exist_ok=True)
        shutil.copy2(src_old, os.path.join(target_profile_dir, "Default", "Cookies"))
        copied.append("Default/Cookies（旧版路径）")
    else:
        skipped.append("Cookies（未找到，Chrome 是否已关闭？）")

    # ── 3. Local Storage（WeChat 的 localStorage，可选但有助于保持登录态）
    src_ls = os.path.join(chrome_user_data_dir, "Default", "Local Storage")
    dst_ls = os.path.join(target_profile_dir, "Default", "Local Storage")
    if os.path.exists(src_ls):
        try:
            shutil.copytree(src_ls, dst_ls, dirs_exist_ok=True)
            copied.append("Default/Local Storage")
        except Exception as e:
            skipped.append(f"Local Storage（复制失败: {e}）")
    else:
        skipped.append("Local Storage（未找到，跳过）")

    # ── 结果汇报
    print_success(f"已复制 {len(copied)} 项：")
    for item in copied:
        print_success(f"  ✓ {item}")

    if skipped:
        print_warning(f"跳过 {len(skipped)} 项：")
        for item in skipped:
            print_warning(f"  - {item}")

    if not copied:
        print_error("没有任何文件被复制，导入失败")
        return False

    print_success("Chrome Cookie 导入完成，重启程序后 Playwright 将自动加载这些 Cookie")
    return True


if __name__ == "__main__":
    profile_dir = os.path.abspath(
        cfg.get("gather.browser_profile_dir", "./data/browser_profile")
    )

    # 如果 profile 已存在内容，询问是否覆盖
    if os.path.exists(os.path.join(profile_dir, "Local State")):
        print_warning(f"Profile 目录已存在数据：{profile_dir}")
        answer = input("是否覆盖已有 Profile？(y/N): ").strip().lower()
        if answer != "y":
            print_info("已取消")
            sys.exit(0)

    success = import_chrome_profile(profile_dir)
    sys.exit(0 if success else 1)
