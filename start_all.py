"""
医院信息系统（HIS）一键启动脚本（跨平台：Windows / macOS / Linux）
功能：自动创建/修复后端独立环境 -> 安装前端依赖（含国内镜像兜底） -> 检查端口 -> 启动前后端 -> 自动打开浏览器。
"""
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
FRONTEND_DIST = FRONTEND_DIR / "dist"
VENV_DIR = BACKEND_DIR / ".venv"
PYDEPS_DIR = BACKEND_DIR / ".pydeps"


def get_venv_python() -> str:
    if os.name == "nt":
        return str(VENV_DIR / "Scripts" / "python.exe")
    return str(VENV_DIR / "bin" / "python")


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.6)
        return s.connect_ex((host, port)) == 0


def ensure_backend_env() -> tuple[str, dict]:
    env = os.environ.copy()

    sys_check = subprocess.run(
        [sys.executable, "-c", "import fastapi, uvicorn"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if sys_check.returncode == 0:
        return sys.executable, env

    if PYDEPS_DIR.exists():
        pydeps_env = env.copy()
        pydeps_env["PYTHONPATH"] = str(PYDEPS_DIR) + os.pathsep + env.get("PYTHONPATH", "")
        dep_check = subprocess.run(
            [sys.executable, "-c", "import fastapi, uvicorn"],
            env=pydeps_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if dep_check.returncode == 0:
            return sys.executable, pydeps_env

    venv_py = get_venv_python()
    if Path(venv_py).exists():
        has_deps = subprocess.run(
            [venv_py, "-c", "import fastapi, uvicorn"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if has_deps.returncode == 0:
            return venv_py, env

        pip_ok = subprocess.run(
            [venv_py, "-m", "pip", "--version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if pip_ok.returncode != 0:
            print("[修复] 检测到 backend/.venv 内的 pip 已损坏，正在自动清理并重建虚拟环境 ...")
            shutil.rmtree(VENV_DIR, ignore_errors=True)

    if not Path(venv_py).exists():
        print("[1/4] 正在创建后端独立虚拟环境 backend/.venv ...")
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV_DIR)])
        subprocess.run([venv_py, "-m", "ensurepip", "--upgrade"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print("[2/4] 正在安装后端依赖 ...")
    pip_res = subprocess.run([venv_py, "-m", "pip", "install", "-r", str(BACKEND_DIR / "requirements.txt")])
    if pip_res.returncode == 0:
        return venv_py, env

    print("[兜底] 虚拟环境 pip 安装失败，改用系统 pip 安装到 backend/.pydeps ...")
    PYDEPS_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([
        sys.executable, "-m", "pip", "install",
        "--target", str(PYDEPS_DIR),
        "-r", str(BACKEND_DIR / "requirements.txt"),
    ])
    env["PYTHONPATH"] = str(PYDEPS_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    return sys.executable, env


def ensure_frontend_deps(npm_cmd: str) -> None:
    if not (FRONTEND_DIR / "node_modules").exists():
        print("[3/4] 检测到前端首次运行，正在执行 npm install ...")
        res = subprocess.run([npm_cmd, "install"], cwd=str(FRONTEND_DIR))
        if res.returncode != 0:
            print("[加速] 默认源安装失败，正在切换国内 npmmirror 镜像重试 ...")
            subprocess.check_call(
                [npm_cmd, "install", "--registry=https://registry.npmmirror.com"],
                cwd=str(FRONTEND_DIR),
            )


def wait_for_url(url: str, timeout_sec: int = 20) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status < 500:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> None:
    npm_cmd = shutil.which("npm.cmd") if os.name == "nt" else shutil.which("npm")
    if not npm_cmd:
        npm_cmd = shutil.which("npm")

    has_dist = (FRONTEND_DIST / "index.html").exists()
    if not npm_cmd and not has_dist:
        print("错误：当前电脑未安装 Node.js / npm（且项目内未包含已构建的 frontend/dist）。")
        print("请先安装 Node.js 18+，或让开发者先执行 npm run build 后再打包。")
        input("按回车键退出...")
        sys.exit(1)

    py_exe, py_env = ensure_backend_env()
    if npm_cmd:
        ensure_frontend_deps(npm_cmd)

    print("[4/4] 正在启动服务 ...")
    backend_proc = None
    if is_port_in_use(8000):
        print("[提示] 8000 端口已被占用（可能后端已在运行），将直接复用现有后端服务。")
    else:
        backend_proc = subprocess.Popen(
            [py_exe, "-m", "uvicorn", "app.main:app", "--reload", "--port", "8000"],
            cwd=str(BACKEND_DIR),
            env=py_env,
        )

    frontend_proc = None
    if npm_cmd:
        if is_port_in_use(5173):
            print("[提示] 5173 端口已被占用（可能前端已在运行），将直接打开浏览器。")
        else:
            frontend_proc = subprocess.Popen([npm_cmd, "run", "dev"], cwd=str(FRONTEND_DIR))

    if wait_for_url("http://127.0.0.1:8000/health", timeout_sec=15):
        print("后端已就绪：http://127.0.0.1:8000")
    else:
        print("[警告] 后端 8000 端口未在 15 秒内就绪，请检查上方后端报错。")

    if (frontend_proc or is_port_in_use(5173)) and wait_for_url("http://localhost:5173", timeout_sec=15):
        print("前端已就绪：http://localhost:5173，正在自动打开浏览器 ...")
        webbrowser.open("http://localhost:5173")
    elif has_dist:
        print("未启动 Vite，已启用后端托管前端：http://127.0.0.1:8000")
        webbrowser.open("http://127.0.0.1:8000")

    if backend_proc is None and frontend_proc is None:
        print("服务已在运行中，可直接在浏览器访问 http://localhost:5173")
        input("按回车键退出...")
        return

    def shutdown(*_):
        print("\n正在停止服务 ...")
        procs = [p for p in (frontend_proc, backend_proc) if p is not None]
        for p in procs:
            if p.poll() is None:
                p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, shutdown)

    try:
        while True:
            if backend_proc is not None and backend_proc.poll() is not None:
                print(f"\n[错误] 后端进程意外退出（退出码: {backend_proc.returncode}）。")
                break
            if frontend_proc is not None and frontend_proc.poll() is not None:
                print(f"\n[错误] 前端进程意外退出（退出码: {frontend_proc.returncode}）。")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("\n[启动异常] 详细错误信息如下：")
        traceback.print_exc()
        input("\n按回车键退出...")
        sys.exit(1)
