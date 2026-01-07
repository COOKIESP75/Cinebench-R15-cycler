import os
import time
import subprocess
import ctypes
import sys
import re
import webbrowser
import datetime

# ================= 配置区域 =================
POSSIBLE_EXE_NAMES = [
    "CINEBENCH Windows 64 Bit.exe",
    "CINEBENCH Windows 64 Bit.exe.exe",
    "CINEBENCH Windows 64 Bit",
    "Cinebench.exe"
]

LOG_FILENAME = "pyR15_Log.txt"
HTML_FILENAME = "R15_Report.html"
TEMP_FILENAME = "temp_run.txt"
ECHARTS_FILENAME = "echarts.min.js" 
# ===========================================

def get_script_dir():
    """获取外部工作目录（EXE所在位置）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))

def resource_path(relative_path):
    """获取资源文件的绝对路径 (支持打包后的内部查找)"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

def is_admin():
    try: return ctypes.windll.shell32.IsUserAnAdmin()
    except: return False

def set_above_normal_priority(target_exe_name):
    """设置目标进程优先级为高于标准"""
    try:
        name_only = os.path.basename(target_exe_name)
        # 使用 WMIC 设置优先级 (32768 = Above Normal, 128 = High)
        # 这里保留你原本的 Above Normal 设置
        cmd = f'wmic process where name="{name_only}" CALL setpriority 32768'
        subprocess.run(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # print(f"      [系统] 优先级已提升: {name_only}") # 调试用，默认注释
    except: pass

def extract_score(text):
    if not text: return 0.0
    pattern = r"Rendering.*?\:\s*([\d\.]+)\s*(?:pts|cb)"
    matches = re.findall(pattern, text, re.IGNORECASE | re.DOTALL)
    if matches:
        try: return float(matches[-1])
        except: pass
    matches = re.findall(r"CB\s+(\d+)", text, re.IGNORECASE)
    if matches: return float(matches[-1])
    return 0.0

def generate_tno_report(scores, file_path):
    x_data = [f"第{i+1}轮" for i in range(len(scores))]
    valid_scores = [s for s in scores if s > 0]
    
    if valid_scores:
        max_s = max(valid_scores)
        min_s = min(valid_scores)
        avg_s = sum(valid_scores) / len(valid_scores)
        stability = (min_s / max_s * 100) if max_s > 0 else 0
    else:
        max_s = min_s = avg_s = stability = 0

    now_str = datetime.datetime.now().strftime("%Y.%m.%d // %H:%M:%S")

    # === 读取内部资源文件 ===
    js_content = ""
    internal_js_path = resource_path(ECHARTS_FILENAME)
    
    if os.path.exists(internal_js_path):
        try:
            with open(internal_js_path, "r", encoding="utf-8") as f:
                js_code = f.read()
            js_content = f"<script>\n{js_code}\n</script>"
        except Exception as e:
            js_content = f"<!-- JS读取失败: {e} -->"
    else:
        js_content = "<script>alert('Internal Error: echarts.min.js missing in bundle.');</script>"

    html_content = f"""
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <title>TNO 系统报告</title>
        {js_content}
        <style>
            :root {{ 
                --bg-color: #0b0d10; --main-color: #00ffea; --dim-color: #005f57; 
                --warn-color: #ffcc00; --text-color: #e0e0e0; --border-style: 2px solid var(--main-color);
                --font-stack: 'Consolas', 'Monaco', 'Courier New', monospace, 'Microsoft YaHei';
            }}
            body {{ background-color: var(--bg-color); color: var(--text-color); font-family: var(--font-stack); margin: 0; padding: 0; overflow-x: hidden; height: 100vh; display: flex; justify-content: center; align-items: center; }}
            .scanlines {{ position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; background: linear-gradient(to bottom, rgba(255,255,255,0), rgba(255,255,255,0) 50%, rgba(0,0,0,0.2) 50%, rgba(0,0,0,0.2)); background-size: 100% 4px; z-index: 10; pointer-events: none; }}
            .glow-overlay {{ position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; box-shadow: inset 0 0 100px rgba(0,0,0,0.9); z-index: 11; pointer-events: none; }}
            .container {{ width: 90%; max-width: 1200px; height: 90vh; border: var(--border-style); background: rgba(10, 15, 20, 0.95); box-shadow: 0 0 20px rgba(0, 255, 234, 0.2); display: flex; flex-direction: column; position: relative; z-index: 5; }}
            .header {{ background: var(--dim-color); color: var(--main-color); padding: 10px 20px; font-size: 24px; font-weight: bold; border-bottom: var(--border-style); display: flex; justify-content: space-between; align-items: center; text-shadow: 0 0 5px var(--main-color); letter-spacing: 2px; }}
            .header .status {{ font-size: 18px; color: var(--warn-color); animation: blink 2s infinite; }}
            .content {{ flex: 1; display: flex; padding: 20px; gap: 20px; }}
            .left-panel {{ width: 320px; display: flex; flex-direction: column; gap: 15px; }}
            .info-box {{ border: 1px solid #444; background: #111; }}
            .box-header {{ background: #222; color: #aaa; padding: 5px 10px; font-size: 18px; font-weight: bold; border-bottom: 1px solid #444; }}
            .box-content {{ padding: 15px; }}
            .stat-row {{ display: flex; justify-content: space-between; margin-bottom: 8px; font-size: 20px; }}
            .stat-label {{ color: #888; }}
            .stat-val {{ color: var(--main-color); text-shadow: 0 0 2px var(--main-color); font-family: var(--font-stack); font-size: 24px; font-weight: bold; }}
            .stat-val.warn {{ color: var(--warn-color); }}
            .bar-container {{ width: 100%; height: 8px; background: #333; margin-top: 5px; }}
            .bar-fill {{ height: 100%; background: var(--main-color); width: 0%; }}
            .right-panel {{ flex: 1; border: 1px solid #444; background: #0f1216; position: relative; padding: 10px; display: flex; flex-direction: column; }}
            .chart-title {{ position: absolute; top: 10px; left: 15px; color: #555; font-size: 16px; font-weight: bold; }}
            #chart {{ width: 100%; flex: 1; }}
            .footer {{ border-top: var(--border-style); padding: 5px 20px; font-size: 16px; color: #555; display: flex; justify-content: space-between; }}
            @keyframes blink {{ 0% {{ opacity: 1; }} 50% {{ opacity: 0.3; }} 100% {{ opacity: 1; }} }}
        </style>
    </head>
    <body>
        <div class="scanlines"></div><div class="glow-overlay"></div>
        <div class="container">
            <div class="header"><div>CINEBENCH R15 // 自动化测试协议</div><div class="status">● 系统运行中</div></div>
            <div class="content">
                <div class="left-panel">
                    <div class="info-box">
                        <div class="box-header">性能指标 (PERFORMANCE)</div>
                        <div class="box-content">
                            <div class="stat-row"><span class="stat-label">最高分:</span><span class="stat-val">{max_s} pts</span></div><div class="bar-container"><div class="bar-fill" style="width: 100%"></div></div><br>
                            <div class="stat-row"><span class="stat-label">平均分:</span><span class="stat-val">{avg_s:.1f} pts</span></div><div class="bar-container"><div class="bar-fill" style="width: 80%; opacity: 0.7;"></div></div><br>
                            <div class="stat-row"><span class="stat-label">最低分:</span><span class="stat-val warn">{min_s} pts</span></div><div class="bar-container"><div class="bar-fill" style="background: var(--warn-color); width: 60%"></div></div>
                        </div>
                    </div>
                    <div class="info-box" style="flex:1">
                        <div class="box-header">稳定性分析 (STABILITY)</div>
                        <div class="box-content" style="text-align: center;">
                            <div style="font-size: 48px; font-family: var(--font-stack); color: { 'var(--main-color)' if stability > 98 else 'var(--warn-color)' }; margin-top: 20px;">{stability:.1f}%</div>
                            <div style="font-size: 16px; color: #666;">综合评分</div><br><br>
                            <div style="border: 1px dashed #444; padding: 10px; font-size: 14px; color: #888; text-align: left;">> 测试轮数: {len(scores)}<br>> 数据来源: 本地测试<br>> 状态: 已完成</div>
                        </div>
                    </div>
                </div>
                <div class="right-panel"><div class="chart-title">实时遥测可视化 (TELEMETRY)</div><div id="chart"></div></div>
            </div>
            <div class="footer"><div>终端ID: ADMIN_01</div><div>{now_str}</div></div>
        </div>
        <script>
            setTimeout(function() {{
                if (typeof echarts === 'undefined') {{
                    document.getElementById('chart').innerHTML = '<div style="color:red; padding:20px;">[错误] 内部图表库加载失败</div>';
                    return;
                }}
                var chartDom = document.getElementById('chart'); var myChart = echarts.init(chartDom);
                var option = {{ backgroundColor: 'rgba(0,0,0,0)', grid: {{ top: '15%', left: '3%', right: '4%', bottom: '3%', containLabel: true }}, tooltip: {{ trigger: 'axis', backgroundColor: 'rgba(0, 20, 30, 0.9)', borderColor: '#00ffea', textStyle: {{ color: '#00ffea', fontFamily: 'Microsoft YaHei', fontSize: 14 }}, formatter: function(params) {{ return params[0].name + '<br/>分数: ' + params[0].value + ' pts'; }} }}, xAxis: {{ type: 'category', boundaryGap: false, data: {x_data}, axisLine: {{ lineStyle: {{ color: '#005f57' }} }}, axisLabel: {{ color: '#888', fontFamily: 'Microsoft YaHei', fontSize: 12 }} }}, yAxis: {{ type: 'value', scale: true, splitLine: {{ lineStyle: {{ color: '#1a2b29', type: 'dashed' }} }}, axisLabel: {{ color: '#888', fontFamily: 'Consolas', fontSize: 16 }} }}, series: [{{ name: 'Score', type: 'line', data: {scores}, symbol: 'rect', symbolSize: 8, lineStyle: {{ width: 2, color: '#00ffea', type: 'solid' }}, itemStyle: {{ color: '#00ffea', borderColor: '#fff' }}, areaStyle: {{ color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [ {{ offset: 0, color: 'rgba(0, 255, 234, 0.3)' }}, {{ offset: 1, color: 'rgba(0, 255, 234, 0.0)' }} ]) }} }}] }};
                myChart.setOption(option); window.onresize = myChart.resize;
            }}, 200);
        </script>
    </body>
    </html>
    """
    try:
        with open(file_path, "w", encoding="utf-8") as f: f.write(html_content)
        return True
    except: return False

if __name__ == "__main__":
    CURRENT_DIR = get_script_dir()
    os.chdir(CURRENT_DIR)

    # 路径构造
    LOG_PATH = os.path.join(CURRENT_DIR, LOG_FILENAME)
    HTML_PATH = os.path.join(CURRENT_DIR, HTML_FILENAME)
    TEMP_PATH = os.path.join(CURRENT_DIR, TEMP_FILENAME)

    if not is_admin():
        script_path = os.path.abspath(__file__)
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, f'"{script_path}"', CURRENT_DIR, 1)
        sys.exit()

    os.chdir(CURRENT_DIR)

    print("\n" + "="*50)
    print("      CINEBENCH R15 自动化测试 // TNO 风格版")
    print("      [性能模式] 进程优先级增强已启用")
    print(f"      当前工作目录: {CURRENT_DIR}")
    
    if os.path.exists(resource_path(ECHARTS_FILENAME)):
        print(f"      [系统] 图表引擎: 内置 (单文件模式)")
    else:
        print(f"      [警告] 开发模式: 未检测到内置资源，请确保同级目录下有 js 文件")

    FOUND_EXE = None
    for name in POSSIBLE_EXE_NAMES:
        if os.path.exists(os.path.join(CURRENT_DIR, name)):
            FOUND_EXE = name
            print(f"      已定位程序: {name}")
            break
    
    if not FOUND_EXE:
        print(f"\n[错误] 目录中未找到 Cinebench 主程序！")
        os.system("pause")
        sys.exit()
    
    EXE_FULL_PATH = os.path.join(CURRENT_DIR, FOUND_EXE)
    print("="*50 + "\n")

    try:
        times = int(input("请输入循环次数: "))
    except:
        sys.exit()

    scores = []
    with open(LOG_PATH, 'w', encoding='utf-8') as f:
        f.write(f"测试开始: {datetime.datetime.now()}\n程序版本: {FOUND_EXE}\n{'-'*30}\n")

    for i in range(times):
        print(f"\n[系统] 启动测试 {i+1} / {times} ...")
        
        # 清理旧的临时文件
        if os.path.exists(TEMP_PATH):
            try: os.remove(TEMP_PATH)
            except: pass

        # === 核心逻辑修改区域 ===
        try:
            with open(TEMP_PATH, "w") as outfile:
                # 1. 启动进程 (不等待，非阻塞)
                # 使用 stdout=outfile 替代原本的 > 重定向，更稳定
                proc = subprocess.Popen([EXE_FULL_PATH, "-cb_cpux"], stdout=outfile, stderr=subprocess.STDOUT)
                
                # 2. 等待进程初始化 (2秒足够大部分机器启动 R15 进程)
                # 这个等待是必须的，否则进程还没在系统中注册，wmic 就找不到它
                try:
                    proc.wait(timeout=2)
                    # 如果代码运行到这里，说明程序在2秒内就跑完了(大概率是出错了)，直接跳过优先级设置
                except subprocess.TimeoutExpired:
                    # 捕捉到超时异常，说明程序正常运行中(耗时超过2秒)
                    # 3. 此时修改优先级
                    set_above_normal_priority(FOUND_EXE)
                    
                    # 4. 继续等待直到程序真正结束
                    proc.wait()

        except Exception as e:
            print(f"[异常] 无法运行: {e}")
            break

        # === 读取结果 ===
        captured_score = 0.0
        if os.path.exists(TEMP_PATH):
            content = ""
            try:
                with open(TEMP_PATH, "r", encoding="utf-8", errors="ignore") as f: content = f.read()
            except:
                try:
                    with open(TEMP_PATH, "r", encoding="gbk", errors="ignore") as f: content = f.read()
                except: pass
            captured_score = extract_score(content)
        
        if captured_score > 0:
            print(f"  > [自动获取] {captured_score} pts")
            scores.append(captured_score)
            with open(LOG_PATH, "a", encoding="utf-8") as log: log.write(f"第 {i+1} 轮: {captured_score}\n")
        else:
            print(f"  > [警告] 自动获取失败。")
            while True:
                u_in = input(f"  > [?] 请输入屏幕上的分数: ")
                try:
                    manual_score = float(u_in)
                    scores.append(manual_score)
                    with open(LOG_PATH, "a", encoding="utf-8") as log: log.write(f"第 {i+1} 轮: {manual_score} (手动)\n")
                    break
                except: pass
        
        # === 优化休眠 ===
        # 轮次结束后只休息 0.5 秒，相比之前的 2 秒大幅缩短，提升连贯性
        time.sleep(0.5)

    if os.path.exists(TEMP_PATH):
        try: os.remove(TEMP_PATH)
        except: pass

    if generate_tno_report(scores, HTML_PATH):
        print(f"\n[系统] 离线报告已生成，正在打开...")
        webbrowser.open(f"file://{HTML_PATH}")

    os.system("pause")