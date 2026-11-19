#!/bin/bash
# ============================================================
# [已弃用] 请用 run_personalities_comparison.py（全参数化 + 强一致性 + 自动恢复）
# ============================================================
# UserSim 实验批量运行 CLI 入口
#
# 用法:
#   ./scripts/run_experiment.sh [选项]
#
# 选项:
#   --models LIST        逗号分隔的 provider:model 列表
#                        (如 claude-opus-48:claude-opus-4.8,deepseek-pro:deepseek-v4-pro)
#   --seeds LIST          逗号分隔的 seed 列表 (如 42,43,44)
#   --personalities LIST  逗号分隔的性格列表 (如 anxious,outgoing,steady)
#   --days N              模拟天数 (默认 30)
#   --archetype NAME      用户原型 (默认 programmer)
#   --harness NAME        测试框架 (默认 reference)
#   --user-model PROVIDER 用户模型 provider (默认 deepseek-pro)
#   --no-keepalive        禁用防休眠
#   --clean               删除未完成的 run (无 report.json) 后重跑
#   --dry-run             只打印计划，不执行
#   --help, -h            显示帮助
#
# 示例:
#   # 默认: 全部模型 × 3性格 × seed 42,43,44
#   ./scripts/run_experiment.sh
#
#   # 指定模型和 seed
#   ./scripts/run_experiment.sh --models claude-opus-48:claude-opus-4.8 --seeds 42,43
#
#   # 清理未完成 run 并重跑
#   ./scripts/run_experiment.sh --clean
#
#   # 预览计划
#   ./scripts/run_experiment.sh --dry-run
# ============================================================

set -euo pipefail
cd "$(dirname "$0")/.."

# ── 默认值 ──────────────────────────────────────────────────
DEFAULT_MODELS=(
    "claude-opus-48:claude-opus-4.8"
    "deepseek-pro:deepseek-v4-pro"
    "deepseek-flash:deepseek-v4-flash"
    "qwen3-8-max:qwen3.8-max"
    "kimi-k3:volc/kimi-k3"
    "glm-51:GLM-5.1"
    "glm-52:GLM-5.2"
    "glm-53:glm-5.3"
)
DEFAULT_SEEDS=("42" "43" "44")
DEFAULT_PERSONALITIES=("anxious" "outgoing" "steady")
DEFAULT_DAYS=30
DEFAULT_ARCHETYPE="programmer"
DEFAULT_HARNESS="reference"
DEFAULT_USER_MODEL="deepseek-pro"

# ── 解析参数 ──────────────────────────────────────────────────
MODELS=()
SEEDS=()
PERSONALITIES=()
DAYS="$DEFAULT_DAYS"
ARCHETYPE="$DEFAULT_ARCHETYPE"
HARNESS="$DEFAULT_HARNESS"
USER_MODEL="$DEFAULT_USER_MODEL"
KEEPALIVE=true
CLEAN=false
DRY_RUN=false

show_help() {
    sed -n '2,/^# =\+$/p' "$0" | sed 's/^# \?//' | sed 's/^# =\+//' | head -n -1
    exit 0
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --models)
            IFS=',' read -ra MODELS <<< "$2"; shift 2 ;;
        --seeds)
            IFS=',' read -ra SEEDS <<< "$2"; shift 2 ;;
        --personalities)
            IFS=',' read -ra PERSONALITIES <<< "$2"; shift 2 ;;
        --days)
            DAYS="$2"; shift 2 ;;
        --archetype)
            ARCHETYPE="$2"; shift 2 ;;
        --harness)
            HARNESS="$2"; shift 2 ;;
        --user-model)
            USER_MODEL="$2"; shift 2 ;;
        --no-keepalive)
            KEEPALIVE=false; shift ;;
        --clean)
            CLEAN=true; shift ;;
        --dry-run)
            DRY_RUN=true; shift ;;
        --help|-h)
            show_help ;;
        *)
            echo "未知选项: $1" >&2; echo "使用 --help 查看帮助" >&2; exit 1 ;;
    esac
done

# 应用默认值（仅在未指定时）
[[ ${#MODELS[@]} -eq 0 ]] && MODELS=("${DEFAULT_MODELS[@]}")
[[ ${#SEEDS[@]} -eq 0 ]] && SEEDS=("${DEFAULT_SEEDS[@]}")
[[ ${#PERSONALITIES[@]} -eq 0 ]] && PERSONALITIES=("${DEFAULT_PERSONALITIES[@]}")

# ── 防休眠守护进程 ────────────────────────────────────────────
KEEPALIVE_PID=""

start_keepalive() {
    if [[ "$KEEPALIVE" == "false" ]]; then
        echo "[KEEPALIVE] 已禁用 (--no-keepalive)"
        return
    fi

    # 检测可用工具
    local has_xset=false has_xdotool=false has_xdg=false has_dbus=false
    command -v xset &>/dev/null && has_xset=true
    command -v xdotool &>/dev/null && has_xdotool=true
    command -v xdg-screensaver &>/dev/null && has_xdg=true
    command -v dbus-send &>/dev/null && has_dbus=true

    # 确保环境变量传递给子进程
    export DISPLAY="${DISPLAY:-:0}"
    export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}"

    echo "[KEEPALIVE] 防休眠工具: xset=$has_xset xdotool=$has_xdotool xdg=$has_xdg dbus=$has_dbus"
    echo "[KEEPALIVE] DISPLAY=$DISPLAY DBUS=$DBUS_SESSION_BUS_ADDRESS"

    # 每 30 秒模拟一次用户活动，防止系统休眠/屏保
    (
        export DISPLAY="${DISPLAY:-:0}"
        export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/$(id -u)/bus}"

        while true; do
            # 方法1: xset 重置屏保计时器 + 强制显示器开启
            if $has_xset; then
                xset s reset 2>/dev/null
                xset dpms force on 2>/dev/null
            fi

            # 方法2: xdotool 模拟鼠标微移
            if $has_xdotool; then
                xdotool mousemove_relative 1 0 2>/dev/null
                xdotool mousemove_relative -- -1 0 2>/dev/null
            fi

            # 方法3: xdg-screensaver 重置
            if $has_xdg; then
                xdg-screensaver reset 2>/dev/null
            fi

            # 方法4: D-Bus 发送 SimulateUserActivity 信号
            if $has_dbus; then
                dbus-send --session --dest=org.freedesktop.ScreenSaver \
                    --type=method_call /ScreenSaver \
                    org.freedesktop.ScreenSaver.SimulateUserActivity 2>/dev/null
                dbus-send --session --dest=org.gnome.ScreenSaver \
                    --type=method_call /org/gnome/ScreenSaver \
                    org.gnome.ScreenSaver.SimulateUserActivity 2>/dev/null
            fi

            sleep 30
        done
    ) &
    KEEPALIVE_PID=$!
    echo "[KEEPALIVE] 防休眠守护进程已启动 (PID: $KEEPALIVE_PID, 间隔 30s)"
}

stop_keepalive() {
    if [[ -n "$KEEPALIVE_PID" ]]; then
        kill "$KEEPALIVE_PID" 2>/dev/null || true
        wait "$KEEPALIVE_PID" 2>/dev/null || true
        echo "[KEEPALIVE] 防休眠守护进程已停止"
    fi
}

trap stop_keepalive EXIT INT TERM

# ── 清理未完成 run ───────────────────────────────────────────
clean_incomplete_runs() {
    echo "============================================================"
    echo "清理未完成的 run（无 report.json）"
    echo "============================================================"
    local cleaned=0
    for entry in "${MODELS[@]}"; do
        IFS=':' read -r provider model_name <<< "$entry"
        for seed in "${SEEDS[@]}"; do
            for personality in "${PERSONALITIES[@]}"; do
                local run_id="${model_name}_reference_${personality}_${ARCHETYPE}_pro_s${seed}_d${DAYS}_v3"
                local run_dir="runs/${run_id}"
                if [[ -d "$run_dir" && ! -f "$run_dir/report.json" ]]; then
                    echo "[CLEAN] 删除未完成: $run_id"
                    if [[ "$DRY_RUN" == "false" ]]; then
                        rm -rf "$run_dir"
                    fi
                    cleaned=$((cleaned + 1))
                fi
            done
        done
    done
    echo "清理完成: ${cleaned} 个未完成 run"
    echo ""
}

# ── 运行单个 episode ─────────────────────────────────────────
run_episode() {
    local provider=$1
    local model_name=$2
    local personality=$3
    local seed=$4
    local run_id="${model_name}_reference_${personality}_${ARCHETYPE}_pro_s${seed}_d${DAYS}_v3"

    # 跳过已存在的 run
    if [[ -d "runs/${run_id}" && -f "runs/${run_id}/report.json" ]]; then
        echo "[SKIP] ${run_id} 已存在"
        return 0
    fi

    echo "[RUN] ${run_id}"

    if [[ "$DRY_RUN" == "true" ]]; then
        echo "  → (dry-run) python -m usersim run --seed ${seed} --days ${DAYS} --harness ${HARNESS} --personality ${personality} --archetype ${ARCHETYPE} --assistant-model ${provider} --user-model ${USER_MODEL} --run-id ${run_id}"
        return 0
    fi

    python -m usersim run \
        --seed "${seed}" \
        --days "${DAYS}" \
        --harness "${HARNESS}" \
        --personality "${personality}" \
        --archetype "${ARCHETYPE}" \
        --assistant-model "${provider}" \
        --user-model "${USER_MODEL}" \
        --run-id "${run_id}" \
        2>&1 | tail -5

    echo "[DONE] ${run_id}"
    echo "---"
}

# ── 主流程 ────────────────────────────────────────────────────
main() {
    echo "============================================================"
    echo "UserSim 实验批量运行"
    echo "============================================================"
    echo "时间: $(date '+%Y-%m-%d %H:%M:%S')"
    echo "模型数: ${#MODELS[@]}"
    echo "Seed数: ${#SEEDS[@]}"
    echo "性格数: ${#PERSONALITIES[@]}"
    echo "天数: ${DAYS}"
    echo "总 run 数: $(( ${#MODELS[@]} * ${#SEEDS[@]} * ${#PERSONALITIES[@]} ))"
    echo ""

    # 打印计划
    echo "模型列表:"
    for entry in "${MODELS[@]}"; do
        IFS=':' read -r provider model_name <<< "$entry"
        echo "  - ${model_name} (provider: ${provider})"
    done
    echo "Seed列表: ${SEEDS[*]}"
    echo "性格列表: ${PERSONALITIES[*]}"
    echo ""

    # 清理未完成 run
    if [[ "$CLEAN" == "true" ]]; then
        clean_incomplete_runs
    fi

    if [[ "$DRY_RUN" == "true" ]]; then
        echo "[DRY-RUN] 仅预览，不执行"
    fi

    # 启动防休眠
    start_keepalive
    echo ""

    # 计数器
    local total=$(( ${#MODELS[@]} * ${#SEEDS[@]} * ${#PERSONALITIES[@]} ))
    local current=0
    local completed=0
    local skipped=0

    # 执行实验
    for entry in "${MODELS[@]}"; do
        IFS=':' read -r provider model_name <<< "$entry"
        for seed in "${SEEDS[@]}"; do
            for personality in "${PERSONALITIES[@]}"; do
                current=$((current + 1))
                echo "[$(date '+%H:%M:%S')] 进度: ${current}/${total}"

                local run_id="${model_name}_reference_${personality}_${ARCHETYPE}_pro_s${seed}_d${DAYS}_v3"
                if [[ -d "runs/${run_id}" && -f "runs/${run_id}/report.json" ]]; then
                    echo "[SKIP] ${run_id} 已存在"
                    skipped=$((skipped + 1))
                    continue
                fi

                run_episode "${provider}" "${model_name}" "${personality}" "${seed}"
                completed=$((completed + 1))
            done
        done
    done

    # 汇总
    echo ""
    echo "============================================================"
    echo "全部完成！"
    echo "============================================================"
    echo "时间: $(date '+%Y-%m-%d %H:%M:%S')"
    echo "总计: ${total} | 新执行: ${completed} | 跳过: ${skipped}"
    echo ""
    echo "运行结果汇总："
    for entry in "${MODELS[@]}"; do
        IFS=':' read -r provider model_name <<< "$entry"
        count=$(ls -d runs/${model_name}_reference_*_pro_s*_d${DAYS}_v3/report.json 2>/dev/null | wc -l)
        echo "  ${model_name}: ${count} runs"
    done
}

main "$@"