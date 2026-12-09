# -*- coding: utf-8 -*-
"""实训课种子：建《单片机原理与应用综合设计》并挂到讲师陈志远名下。

- 课程为兑换码课程（enroll_mode='redeem'，is_free=False，price=0），
  不预生成兑换码——老师上线后在课程管理里自行生成（单码+时效）。
- 建 1 个章节并生成配套讲义 HTML 到 frontend/public/docs/c{course_id}-ch1.html。
- 建 10 个实训项目（项目表数据来自课程方提供的项目清单，已剔除
  「工业智能炒菜设备」一项）。
幂等：按课程标题判重，已存在则跳过整单。可直接用 app 的 SessionLocal 运行：
  .venv/bin/python seed_practice_course.py
"""
import sys
from pathlib import Path

from app.database import Base, SessionLocal, engine
from app.migrate import ensure_schema
from app.models import (Course, CourseChapter, PracticeProject, Teacher, User)

COURSE_TITLE = "单片机原理与应用综合设计"
TEACHER_USERNAME = "chenzhiyuan"

# (title, level, source_type, year, description, deliverables)
PROJECTS = [
    ("热敏打印相机（A级）", "A级", "工程/产业", 2026,
     "低成本即时成像须在有限算力与内存下完成 JPEG 解码、抖动处理与串口打印，网页拍照到出纸须控制在秒级。",
     "设计方案、硬件电路图、程序、报告、作品"),
    ("智能物流搬运系统设计（A级）", "A级", "其他（全国大学生电子设计竞赛）", 2025,
     "整机保留工业原版电气架构、传感采集链路、电机驱动回路与 RS485/Modbus 通信，温度场、翻炒节拍与调料投放强耦合，寄存器映射与状态机跳转须与真机一致，故障定位缺少依据。",
     "设计方案、硬件电路图、报告、作品"),
    ("炎盾火灾消防多模态检测头盔（A级）", "A级", "工程/产业", 2026,
     "火场浓烟、高温与信号屏蔽并存，单兵装备存在感知盲区与遇险定位困难；多传感器高频采样与总线冲突、血氧与姿态误报、4G 弱网断连、整机功耗与佩戴重量必须同时压住。",
     "设计方案、硬件电路图、软件设计、报告、作品"),
    ("智能导盲杖（B级）", "B级", "社会问题", 2024,
     "视障人群独立出行依赖单一触觉反馈，超声波避障易受地面与摆幅干扰，GPS 在城市峡谷失准，摔倒与异常移动须在无手机操作条件下自动报警。",
     "设计方案、硬件电路图、报告、作品"),
    ("药片缺陷质检系统：采集处理与轻量化精检（B级）", "B级", "社会问题", 2024,
     "中小药企质检依赖人工，嵌入式平台算力有限而细微缺陷精度要求高，误检与漏检难以同时压低。",
     "设计方案、硬件电路图、报告、作品"),
    ("智能输液卫士：滴速余量监测与阀控报警（B级）", "B级", "社会问题", 2026,
     "人工巡视难以及时发现滴速异常、药液耗尽与血液回流，激光流量信号受气泡与姿态干扰，报警须声光与远程双通道可验证。",
     "设计方案、硬件电路图、报告、作品"),
    ("心率血压检测系统设计（C级）", "C级", "社会问题", 2024,
     "脉搏波与袖带压力两路信号同机采集，脉搏信号微弱且含基线漂移，前置放大、滤波与充放气时序须同步标定；单一测量方案在静息判定与体动伪迹下读数不稳，实时性与稳定性难以兼顾。",
     "设计方案、硬件电路图、程序、报告、作品"),
    ("基于 STM32 的四轴飞行器设计（C级）", "C级", "其他", 2025,
     "四电机欠驱动系统仅以转速为控制量实现六自由度姿态，机体振动与陀螺零漂使姿态解算易发散；串级 PID 参数、电调时序与失控保护须在同一主控上收敛，轻量化机架还须兼顾抗摔与可换件。",
     "设计方案、硬件电路图、程序、报告、作品"),
    ("多功能智能手表设计（C级）", "C级", "其他", 2024,
     "血氧与心率共用光学通道，受佩戴姿态与体动干扰，计步与距离推算须与显示共用同一时基；远程修改限值与健康数据上传要求断线可恢复，整机体积与续航同时受限。",
     "设计方案、硬件电路图、程序、报告、作品"),
    ("智能血压仪（C级）", "C级", "其他", 2024,
     "示波法血压依赖袖带压力曲线中的微弱差分信号，三运放仪放后基线漂移与工频干扰须在测量窗口内抑制；加压速率与放气节拍须与心率血氧采样协同，蓝牙回传不得拖慢实时测量。",
     "设计方案、硬件电路图、程序、报告、作品"),
]

LECTURE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>单片机原理与应用综合设计 · 课程主要内容 · 本章讲义</title>
<style>
  body { font-family: "Noto Sans CJK SC", "Microsoft YaHei", sans-serif; margin: 0; background: #f5f7fa; color: #1f2937; }
  .wrap { max-width: 820px; margin: 0 auto; padding: 32px 20px 60px; }
  header { background: linear-gradient(120deg, #3730a3, #0ea5e9); color: #fff; border-radius: 14px; padding: 28px 30px; }
  header h1 { margin: 0 0 8px; font-size: 26px; }
  header .meta { opacity: .92; font-size: 14px; line-height: 1.7; }
  section { background: #fff; border-radius: 14px; padding: 22px 28px; margin-top: 18px; box-shadow: 0 1px 4px rgba(15,23,42,.06); }
  h2 { font-size: 20px; margin: 0 0 6px; color: #1e3a8a; }
  h3 { font-size: 15px; margin: 16px 0 6px; color: #374151; }
  .meta { color: #6b7280; font-size: 13px; }
  li { line-height: 1.9; }
  p { line-height: 1.85; }
  .intro { background: #fff; border-radius: 14px; padding: 20px 28px; margin-top: 18px; box-shadow: 0 1px 4px rgba(15,23,42,.06); }
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>单片机原理与应用综合设计 · 课程主要内容</h1>
  <div class="meta">课程：单片机原理与应用综合设计（实训课） · 本讲义汇总本课主要内容与实训流程，选项目前请通读</div>
</header>
<section>
<h2>一、单片机结构与最小系统</h2>
<p>单片机（MCU）将 CPU、存储器与常用外设集成在一颗芯片上。本课以主流单片机为对象，掌握其内部结构：运算器与控制器、程序/数据存储器、时钟与复位、总线与引脚复用。最小系统是单片机能跑起来的底线配置——电源与滤波、时钟电路、复位电路、下载调试接口四部分缺一不可，综合设计的第一步永远是先让最小系统稳定运行，再逐个挂载外设模块。</p>
<ul>
<li>电源：稳压、去耦电容的取值与布局要点；</li>
<li>时钟：晶振与负载电容匹配，时钟频率与功耗/速度的取舍；</li>
<li>复位与下载：上电复位、手动复位、SWD/JTAG/串口下载的接法。</li>
</ul>
</section>
<section>
<h2>二、GPIO、定时器与中断</h2>
<p>GPIO 是单片机与外界打交道的基本通道：推挽/开漏输出、上拉/下拉输入、按键消抖与 LED/蜂鸣器驱动都从这里开始。定时器提供时基、定长定时、输入捕获与输出比较；中断机制让 CPU 从「轮询等待」中解放出来，按优先级响应外部事件。本部分强调三件事：中断服务程序要短、共享变量要加 volatile、定时器参数（预分频/重装载）要会手算。</p>
</section>
<section>
<h2>三、串口、ADC 与 PWM</h2>
<p>串口（UART）是最常用的调试与通信接口，波特率误差、帧格式与收发缓冲是高频坑点；ADC 把传感器模拟量变为数字量，采样率、参考电压与滤波直接决定测量精度；PWM 则用于电机调速、灯光调光与舵机控制，占空比与频率的计算须与定时器配置对得上。综合设计中，这三类外设几乎必然组合出现：传感器经 ADC 采集、数据经串口上报、执行器由 PWM 驱动。</p>
</section>
<section>
<h2>四、常用传感器与执行器接口</h2>
<ul>
<li>数字传感器：I2C/SPI 总线时序、地址与寄存器读写（如温湿度、气压、姿态传感器）；</li>
<li>模拟传感器：信号调理（放大、滤波、分压）后再进 ADC，弱信号场景要先做前端处理；</li>
<li>执行器：继电器、电机驱动（H 桥/驱动芯片）、舵机与步进电机的驱动方式与隔离；</li>
<li>人机接口：按键、数码管/OLED 显示、蜂鸣器与声光报警。</li>
</ul>
<p>接口设计的核心习惯：先查数据手册再写代码，先单模块联调再整机联调。</p>
</section>
<section>
<h2>五、综合设计流程（本课四阶段）</h2>
<p>本课是实训课，按项目制四阶段推进，每阶段由同学自己确认无误后进入下一阶段，AI 检测只给增修意见、全程留痕：</p>
<ul>
<li><b>阶段一 · 选项目与设计方案</b>：从 10 个实训项目中选定一个，提交系统设计方案（主控选型、模块划分、接口与供电、预期指标）；</li>
<li><b>阶段二 · 电路与程序</b>：提交电路三件套（预览图、EDA 源文件、网表文件）+ 电路说明 + C 语言程序；</li>
<li><b>阶段三 · 提交作品</b>：上传作品文件与说明，教师评分评语后结课。</li>
</ul>
</section>
<section>
<h2>六、本课实训项目简介（10 个）</h2>
__PROJECT_LIST__
</section>
</div>
</body>
</html>
"""


def _lecture_html() -> str:
    items = "\n".join(
        f"<h3>{i}. {t}</h3>\n<p>{d}</p>\n<p class=\"meta\">来源：{s} · {y} 年 · 产出形式：{dl}</p>"
        for i, (t, _lv, s, y, d, dl) in enumerate(PROJECTS, 1))
    return LECTURE_HTML.replace("__PROJECT_LIST__", items)


def main():
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    db = SessionLocal()
    try:
        teacher_user = db.query(User).filter(User.username == TEACHER_USERNAME).first()
        if not teacher_user:
            print(f"error: teacher account '{TEACHER_USERNAME}' not found, abort")
            sys.exit(1)
        profile = db.query(Teacher).filter(Teacher.user_id == teacher_user.id).first()
        if not profile:
            print(f"error: no teacher profile bound to '{TEACHER_USERNAME}', abort")
            sys.exit(1)
        if db.query(Course).filter(Course.title == COURSE_TITLE).first():
            print(f"skip: course 《{COURSE_TITLE}》 already exists")
            return
        course = Course(
            title=COURSE_TITLE, category="实训", tech_system="软件工程",
            direction="编程基础", level="进阶", kind="practice",
            enroll_mode="redeem", is_free=False, price=0,
            intro=("单片机原理与应用综合设计：以真实工程项目为牵引的实训课，"
                   "从系统设计方案、硬件电路与 C 语言程序到最终作品，"
                   "四阶段完成一个完整的单片机应用系统。凭老师提供的兑换码报名。"),
            teacher_id=profile.id, status=1)
        db.add(course)
        db.flush()
        doc_rel = f"/docs/c{course.id}-ch1.html"
        db.add(CourseChapter(course_id=course.id,
                             title="单片机原理与应用综合设计 · 课程主要内容",
                             sort=1, duration_minutes=60,
                             video_url=None, doc_url=doc_rel))
        docs_dir = (Path(__file__).resolve().parent.parent
                    / "frontend" / "public" / "docs")
        docs_dir.mkdir(parents=True, exist_ok=True)
        (docs_dir / f"c{course.id}-ch1.html").write_text(
            _lecture_html(), encoding="utf-8")
        for i, (title, level, source_type, year, desc, deliverables) in enumerate(PROJECTS, 1):
            db.add(PracticeProject(course_id=course.id, title=title, level=level,
                                   source_type=source_type, year=year,
                                   description=desc, deliverables=deliverables,
                                   sort=i))
        db.commit()
        print(f"done: course id={course.id} 《{COURSE_TITLE}》 created under "
              f"{profile.name}, 1 chapter ({doc_rel}), {len(PROJECTS)} projects")
    finally:
        db.close()


if __name__ == "__main__":
    main()
