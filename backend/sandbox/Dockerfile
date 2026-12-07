# 智课方舟代码运行沙箱镜像：五种语言运行时打一个镜像，学生代码在
# 一次性容器里运行（断网/限额/只读根文件系统，参数见 app/code_runner.py）。
#
# 构建（服务器上，backend 目录）：
#   docker build -t edu-sandbox:latest sandbox/
# 基础镜像与全部 apt 包都走华为云源，避开 Docker Hub 在国内拉不动的坑：
# 基础镜像若 docker.io 官方源拉不到，先配 /etc/docker/daemon.json 的
# registry-mirrors 为华为云 SWR 镜像加速地址再 pull。
FROM ubuntu:24.04

# apt 换华为云源（24.04 是 deb822 格式的 ubuntu.sources，老格式兜底一并处理）
RUN sed -i 's|http://archive.ubuntu.com|http://repo.huaweicloud.com|g; s|http://security.ubuntu.com|http://repo.huaweicloud.com|g' /etc/apt/sources.list.d/ubuntu.sources 2>/dev/null; \
    sed -i 's|http://archive.ubuntu.com|http://repo.huaweicloud.com|g; s|http://security.ubuntu.com|http://repo.huaweicloud.com|g' /etc/apt/sources.list 2>/dev/null; \
    apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 gcc g++ openjdk-21-jdk-headless nodejs && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /work
# 默认以 nobody 运行（docker run 还会再显式 --user 65534:65534）
USER 65534:65534
CMD ["python3", "--version"]
