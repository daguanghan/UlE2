#!/bin/bash

# Crawl4AI 快速启动脚本

echo "🎓 学术职位爬虫 - 快速启动"
echo "================================"
echo ""

# 进入项目目录
# Change to project directory
cd "$(dirname "$0")"

# 加载 .env（如果存在）
if [ -f .env ]; then
    set -a
    source .env
    set +a
fi

# 激活虚拟环境
source .venv/bin/activate

cleanup_port() {
    local port="$1"
    local pids
    pids=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null)
    if [ -z "$pids" ]; then
        return 0
    fi
    for pid in $pids; do
        local cmd
        cmd=$(ps -p "$pid" -o command= 2>/dev/null)
        if echo "$cmd" | grep -q "uvicorn app.main:app"; then
            echo "检测到旧的 Web 服务 (PID $pid)，自动清理..."
            kill "$pid"
            sleep 1
        else
            echo "端口 $port 被其他进程占用 (PID $pid): $cmd"
            read -p "是否结束该进程以继续启动? (y/N): " confirm
            if [[ "$confirm" =~ ^[Yy]$ ]]; then
                kill "$pid"
                sleep 1
            else
                echo "已取消启动。"
                exit 1
            fi
        fi
    done
}

# 显示菜单
echo "请选择要运行的脚本:"
echo "1. 运行简单示例 (scripts/examples/simple_example.py)"
echo "2. 运行学术职位爬虫 (scripts/jobs/academic_job_crawler.py)"
echo "3. 测试单个URL"
echo "4. 启动网页版 (FastAPI + 前端)"
echo ""

read -p "请输入选项 (1-4): " choice

case $choice in
    1)
        echo "运行简单示例..."
        python scripts/examples/simple_example.py
        ;;
    2)
        echo "运行学术职位爬虫..."
        python scripts/jobs/academic_job_crawler.py
        ;;
    3)
        read -p "请输入要测试的URL: " url
        python -c "
import asyncio
from crawl4ai import AsyncWebCrawler

async def test():
    async with AsyncWebCrawler(headless=True) as crawler:
        result = await crawler.arun(url='$url')
        if result.success:
            print('✅ 成功!')
            print(result.markdown[:1000])
        else:
            print('❌ 失败:', result.error_message)

asyncio.run(test())
        "
        ;;
    4)
        echo "启动 FastAPI Web 应用 (http://127.0.0.1:8000) ..."
        cleanup_port 8000
        uvicorn app.main:app --reload --port 8000
        ;;
    *)
        echo "无效选项"
        ;;
esac
