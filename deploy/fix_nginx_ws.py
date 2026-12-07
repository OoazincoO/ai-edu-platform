# -*- coding: utf-8 -*-
"""一次性脚本：给 nginx 的 /api 代理补上 WebSocket 升级头（交互终端需要）。

用法（服务器上、项目根目录执行一次）：python3 deploy/fix_nginx_ws.py
做完按提示再执行：nginx -t && systemctl reload nginx

脚本做的事：
- 自动在 /etc/nginx 下找到包含 edu-ai 的站点配置；
- 已包含 Upgrade 头则跳过；否则在 location /api 块的 proxy_pass 行后
  插入三行（proxy_http_version 与两个 Upgrade 头，已存在的自动跳过）；
- 修改前备份原文件为 <原文件>.bak-ws；找不到目标时不做任何修改，
  只打印提示（把 nginx -T 输出发回给开发者人工处理）。
"""
import glob
import shutil
import sys

CANDIDATES = ("/etc/nginx/sites-enabled/*", "/etc/nginx/conf.d/*.conf",
              "/etc/nginx/nginx.conf")


def find_config():
    for pattern in CANDIDATES:
        for path in glob.glob(pattern):
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    if "edu-ai" in f.read():
                        return path
            except OSError:
                pass
    return None


def main():
    path = find_config()
    if not path:
        print("没找到包含 edu-ai 的 nginx 配置，未做修改。")
        print("请执行 nginx -T 并把输出发给开发者人工处理。")
        return 1
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if "Upgrade" in text:
        print(f"{path} 已包含 WebSocket 升级头，无需修改。")
        return 0
    insert = []
    if "proxy_http_version" not in text:
        insert.append("proxy_http_version 1.1;")
    insert.append('proxy_set_header Upgrade $http_upgrade;')
    insert.append('proxy_set_header Connection "upgrade";')
    lines = text.splitlines(keepends=True)
    in_api = False
    done = False
    for i, line in enumerate(lines):
        if "location" in line and "/api" in line:
            in_api = True
        if in_api and "proxy_pass" in line:
            indent = line[:len(line) - len(line.lstrip())]
            lines[i + 1:i + 1] = [indent + s + "\n" for s in insert]
            done = True
            break
    if not done:
        print("没在 location /api 里找到 proxy_pass，未做修改。")
        print("请执行 nginx -T 并把输出发给开发者人工处理。")
        return 1
    shutil.copy(path, path + ".bak-ws")
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    print(f"已修改 {path}（原文件备份在 {path}.bak-ws）")
    print("接下来执行：nginx -t && systemctl reload nginx")
    return 0


if __name__ == "__main__":
    sys.exit(main())
