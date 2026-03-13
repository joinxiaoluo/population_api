# startup.sh
#!/bin/bash

# 人口数据生成API启动脚本
set -e

echo "======================================"
echo "  人口数据生成API服务启动脚本"
echo "======================================"

# 检查环境
check_environment() {
    echo "检查环境..."

    # 检查Python
    if ! command -v python3 &> /dev/null; then
        echo "❌ Python3未安装"
        exit 1
    fi
    echo "✅ Python3版本: $(python3 --version)"

    # 检查pip
    if ! command -v pip3 &> /dev/null; then
        echo "❌ pip3未安装"
        exit 1
    fi
    echo "✅ pip3版本: $(pip3 --version | awk '{print $2}')"

    # 检查端口是否被占用
    if lsof -Pi :8000 -sTCP:LISTEN -t >/dev/null ; then
        echo "⚠️  端口8000已被占用"
    fi
}

# 安装依赖
install_dependencies() {
    echo "安装Python依赖..."
    pip3 install -r requirements.txt --upgrade
    echo "✅ 依赖安装完成"
}

# 创建目录
create_directories() {
    echo "创建必要的目录..."
    mkdir -p ./data
    mkdir -p ./logs
    mkdir -p ./static
    mkdir -p ./ssl
    echo "✅ 目录创建完成"
}

# 设置环境变量
setup_environment() {
    echo "设置环境变量..."

    if [ ! -f .env ]; then
        echo "创建.env文件..."
        cat > .env << EOF
# API配置
API_HOST=0.0.0.0
API_PORT=8000
API_WORKERS=4
API_DEBUG=false

# Neo4j配置
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password_here

# 生成配置
MIN_CONNECTIONS=3
MAX_CONNECTIONS=12
DEFAULT_SEED=42

# 数据存储
DATA_STORAGE_PATH=./data

# 限流配置
RATE_LIMIT_PER_MINUTE=60
EOF
        echo "⚠️  请编辑.env文件，配置您的数据库密码"
    else
        echo "✅ .env文件已存在"
    fi
}

# 检查Neo4j连接
check_neo4j() {
    echo "检查Neo4j连接..."

    # 从.env文件读取配置
    if [ -f .env ]; then
        source .env
    fi

    # 提取主机和端口
    NEO4J_HOST=$(echo $NEO4J_URI | sed 's/bolt:\/\///' | cut -d: -f1)
    NEO4J_PORT=$(echo $NEO4J_URI | sed 's/bolt:\/\///' | cut -d: -f2)

    if [ -z "$NEO4J_HOST" ] || [ -z "$NEO4J_PORT" ]; then
        echo "⚠️  无法解析Neo4j连接信息"
        return
    fi

    # 测试连接
    if nc -z $NEO4J_HOST $NEO4J_PORT 2>/dev/null; then
        echo "✅ Neo4j可访问: $NEO4J_HOST:$NEO4J_PORT"
    else
        echo "❌ Neo4j不可访问: $NEO4J_HOST:$NEO4J_PORT"
        echo "请确保Neo4j服务正在运行"
    fi
}

# 启动服务
start_service() {
    echo "启动API服务..."

    # 检查服务是否已在运行
    if pgrep -f "python.*api_server" > /dev/null; then
        echo "服务已在运行，重启服务..."
        pkill -f "python.*api_server"
        sleep 2
    fi

    # 启动服务
    if [ "$API_DEBUG" = "true" ]; then
        echo "🔧 调试模式启动"
        python3 api_server.py &
    else
        echo "🚀 生产模式启动"
        gunicorn api_server:app \
            -k uvicorn.workers.UvicornWorker \
            -w $API_WORKERS \
            -b $API_HOST:$API_PORT \
            --access-logfile ./logs/access.log \
            --error-logfile ./logs/error.log \
            --log-level info \
            --daemon
    fi

    # 等待服务启动
    sleep 5

    # 检查服务是否启动成功
    if curl -s http://localhost:$API_PORT/health > /dev/null; then
        echo "✅ API服务启动成功"
        echo "🌐 访问地址: http://localhost:$API_PORT"
        echo "📚 API文档: http://localhost:$API_PORT/docs"
    else
        echo "❌ API服务启动失败"
        echo "查看日志: tail -f ./logs/error.log"
    fi
}

# 停止服务
stop_service() {
    echo "停止API服务..."

    if pgrep -f "python.*api_server" > /dev/null; then
        pkill -f "python.*api_server"
        echo "✅ 服务已停止"
    else
        echo "⚠️  服务未在运行"
    fi
}

# 重启服务
restart_service() {
    stop_service
    sleep 2
    start_service
}

# 查看状态
status_service() {
    echo "服务状态检查..."

    if pgrep -f "python.*api_server" > /dev/null; then
        echo "✅ 服务正在运行"
        PID=$(pgrep -f "python.*api_server")
        echo "进程ID: $PID"

        # 检查端口
        if lsof -Pi :$API_PORT -sTCP:LISTEN -t >/dev/null ; then
            echo "端口: $API_PORT (监听中)"
        fi

        # 健康检查
        if curl -s http://localhost:$API_PORT/health > /dev/null; then
            echo "健康状态: ✅ 正常"
        else
            echo "健康状态: ❌ 异常"
        fi
    else
        echo "❌ 服务未运行"
    fi
}

# 查看日志
view_logs() {
    echo "查看日志..."

    if [ -f "./logs/error.log" ]; then
        tail -f ./logs/error.log
    else
        echo "日志文件不存在"
    fi
}

# 主菜单
main_menu() {
    echo ""
    echo "请选择操作:"
    echo "1. 安装并启动服务"
    echo "2. 启动服务"
    echo "3. 停止服务"
    echo "4. 重启服务"
    echo "5. 查看状态"
    echo "6. 查看日志"
    echo "7. 生成测试数据"
    echo "8. 退出"
    echo ""
    read -p "请输入选项 (1-8): " choice

    case $choice in
        1)
            check_environment
            install_dependencies
            create_directories
            setup_environment
            check_neo4j
            start_service
            ;;
        2)
            start_service
            ;;
        3)
            stop_service
            ;;
        4)
            restart_service
            ;;
        5)
            status_service
            ;;
        6)
            view_logs
            ;;
        7)
            generate_test_data
            ;;
        8)
            echo "退出"
            exit 0
            ;;
        *)
            echo "无效选项"
            ;;
    esac

    # 返回主菜单
    main_menu
}

# 生成测试数据
generate_test_data() {
    echo "生成测试数据..."

    # 检查服务是否运行
    if ! curl -s http://localhost:$API_PORT/health > /dev/null; then
        echo "请先启动服务"
        return
    fi

    # 生成测试数据
    echo "发送生成请求..."

    response=$(curl -s -X POST "http://localhost:$API_PORT/generate" \
        -H "Content-Type: application/json" \
        -d '{
            "name": "测试数据",
            "agentCount": 100,
            "city": "北京"
        }')

    if [ $? -eq 0 ]; then
        task_id=$(echo $response | python3 -c "import sys, json; print(json.load(sys.stdin)['task_id'])")
        echo "✅ 生成任务已创建"
        echo "任务ID: $task_id"
        echo "查看状态: curl http://localhost:$API_PORT/task/$task_id"
        echo "获取数据: curl http://localhost:$API_PORT/data/$task_id"
    else
        echo "❌ 生成请求失败"
    fi
}

# 主函数
main() {
    # 检查参数
    if [ $# -gt 0 ]; then
        case $1 in
            "start")
                start_service
                ;;
            "stop")
                stop_service
                ;;
            "restart")
                restart_service
                ;;
            "status")
                status_service
                ;;
            "install")
                check_environment
                install_dependencies
                create_directories
                setup_environment
                check_neo4j
                ;;
            "test")
                generate_test_data
                ;;
            *)
                echo "用法: $0 {start|stop|restart|status|install|test}"
                exit 1
                ;;
        esac
    else
        # 显示banner
        echo "======================================"
        echo "  人口数据生成API服务"
        echo "======================================"
        echo ""
        main_menu
    fi
}

# 执行主函数
main "$@"