"""补齐《AI工程师认证冲刺》课程内容（幂等，可重复运行）。

内容依据华为 HCIA-AI（考试代码 H13-311）V4.0 官方考试大纲（中英文
大纲取并集）：AI 概览 10%、机器学习 20%、深度学习与大模型 25–30%、
AI 开发框架 20%、华为人工智能平台（中文大纲 20%）、AI 业务流程与
提示词工程（英文大纲 15%）、前沿应用 5%。本脚本：
1. 更新课程简介与三章标题（与 frontend/public/docs 的 c8 三份讲义配套）；
2. 为本课创建 3 份章节测试（每章一份，5 题）+ 1 份期末综合考试
   （10 题），出题人记为本课讲师绑定的教师账号；同名考试已存在则跳过。

用法（服务器 backend 目录、用服务 venv 的 python 运行）：
    /root/pythonAIpractice-edu-agent/backend/.venv/bin/python fill_course8.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import SessionLocal  # noqa: E402
from app.migrate import ensure_schema  # noqa: E402
from app.models import Course, CourseChapter, Exam, ExamQuestion, Teacher, User  # noqa: E402

COURSE_TITLE = "AI工程师认证冲刺"
INTRO = ("面向华为 HCIA-AI（考试代码 H13-311，V4.0）认证的冲刺课程，按官方大纲权重编排："
         "人工智能概览（10%）、机器学习（20%）、深度学习与大模型基础（25%–30%）、"
         "AI 开发框架 PyTorch 与 MindSpore（20%）、华为人工智能平台——昇腾、达芬奇架构、"
         "CANN、ModelArts（20%），并融入 AI 业务流程与提示词工程、前沿应用。"
         "每章配套章节测试，全课以期末综合考试收官；真实考试 90 分钟、满分 1000 分、"
         "600 分及格，本课题目按真题题型（单选/多选/判断）与高频考点设计。")
CHAPTER_TITLES = [
    "第一章 人工智能概览与机器学习基础",
    "第二章 深度学习与大模型基础",
    "第三章 AI开发框架与华为平台综合冲刺",
]

JUDGE = ["正确", "错误"]

# (标题, 说明, 建议时长分钟, [(题型, 题干, 选项, 正确下标, 分值), ...])
EXAMS = [
    ("章节测试一：人工智能概览与机器学习", "对应第一章：AI 概览与机器学习基础。共 5 题，满分 50 分。", 15, [
        ("single", "人工智能三大学派中，以人工神经网络为代表、强调通过数据训练连接权重的是？",
         ["符号主义", "连接主义", "行为主义", "逻辑主义"], [1], 10),
        ("single", "下列任务中属于无监督学习的是？",
         ["线性回归预测房价", "逻辑回归垃圾邮件分类", "K-means 客户分群", "决策树信用评级"], [2], 10),
        ("multiple", "一个完整的机器学习项目流程通常包括哪些环节？",
         ["数据收集与清洗", "特征工程", "模型训练与评估", "模型部署与监控"], [0, 1, 2, 3], 10),
        ("judge", "过拟合是指模型在训练集上表现很好、但在新数据上泛化能力差。",
         JUDGE, [0], 10),
        ("single", "分类评估指标中，精确率（Precision）的定义是？",
         ["预测为正例的样本中真正例的比例 TP/(TP+FP)", "真正例中被预测为正例的比例 TP/(TP+FN)",
          "全部样本预测正确的比例", "预测为负例的样本中真负例的比例"], [0], 10),
    ]),
    ("章节测试二：深度学习与大模型基础", "对应第二章：深度学习与大模型基础。共 5 题，满分 50 分。", 15, [
        ("single", "在 CNN 中，池化（Pooling）层的主要作用是？",
         ["增加参数数量", "降维并保留主要特征、增强平移不变性", "把特征图展开成向量", "计算损失函数"], [1], 10),
        ("single", "输入特征图 32×32，使用 5×5 卷积核、步长 1、无填充，输出特征图尺寸为？",
         ["28×28", "27×27", "32×32", "30×30"], [0], 10),
        ("multiple", "下列哪些是深度学习中常用的优化器？",
         ["SGD", "Adam", "K-means", "RMSprop"], [0, 1, 3], 10),
        ("judge", "Transformer 的自注意力机制中，Q、K、V 由同一输入经不同的线性变换得到。",
         JUDGE, [0], 10),
        ("single", "下列做法中不能缓解过拟合的是？",
         ["使用 Dropout", "加入 L2 正则化", "数据增强", "一味增大模型复杂度"], [3], 10),
    ]),
    ("章节测试三：开发框架与华为平台", "对应第三章：AI 开发框架与华为平台。共 5 题，满分 50 分。", 15, [
        ("single", "关于昇腾 AI 处理器的定位，正确的是？",
         ["910 主要用于推理、310 主要用于训练", "910 主要用于训练、310 主要用于推理",
          "910 与 310 都是手机芯片", "910 与 310 定位完全相同"], [1], 10),
        ("single", "达芬奇架构的计算单元不包括下列哪一项？",
         ["Cube 立方体运算单元", "Vector 向量运算单元", "Scalar 标量运算单元", "GPU 图形渲染单元"], [3], 10),
        ("multiple", "MindSpore 支持的两种运行模式是？",
         ["GRAPH_MODE 图模式", "PYNATIVE_MODE 动态图模式", "KERAS_MODE 模式", "EAGER_TF 模式"], [0, 1], 10),
        ("judge", "在 PyTorch 中，自定义神经网络模型一般继承 nn.Module 并实现 forward 方法。",
         JUDGE, [0], 10),
        ("single", "CANN 在昇腾 AI 软件栈中的定位是？",
         ["异构计算架构，向上支撑 AI 框架、向下调度昇腾硬件", "一个数据集管理工具",
          "一个前端可视化框架", "一种数据标注规范"], [0], 10),
    ]),
    ("期末综合考试：HCIA-AI 全真模拟", "覆盖全课六大模块，按真实考试题型结构组卷。共 10 题，满分 100 分，建议 60 分钟内完成。", 60, [
        ("single", "HCIA-AI 认证考试的基本信息，正确的是？",
         ["考试代码 H13-311，满分 1000 分，600 分及格", "考试代码 H12-311，满分 100 分，60 分及格",
          "考试代码 H13-111，满分 1000 分，800 分及格", "考试代码 H13-311，满分 100 分，90 分及格"], [0], 10),
        ("multiple", "人工智能的主要技术领域包括？",
         ["计算机视觉（CV）", "自然语言处理（NLP）", "语音识别与合成", "知识图谱"], [0, 1, 2, 3], 10),
        ("single", "逻辑回归中，把线性输出映射为 0–1 概率的激活函数是？",
         ["ReLU", "Sigmoid", "Tanh", "Softmax"], [1], 10),
        ("single", "下列哪一项不是回归任务的评估指标？",
         ["MAE", "MSE", "RMSE", "F1 值"], [3], 10),
        ("judge", "LSTM 通过遗忘门、输入门、输出门三个门控结构缓解了普通 RNN 的梯度消失问题。",
         JUDGE, [0], 10),
        ("single", "LoRA 在大模型微调中属于哪一类方法？",
         ["全量参数微调", "参数高效微调（只训练低秩适配参数）", "提示词工程", "数据增强"], [1], 10),
        ("multiple", "下列哪些属于有效的提示词工程技巧？",
         ["在提示中给出少量示例（Few-shot）", "明确指定角色与任务要求", "要求模型分步推理再给结论",
          "把温度参数调到最高就必然更准确"], [0, 1, 2], 10),
        ("single", "华为云提供的一站式 AI 开发平台是？",
         ["ModelArts", "CodeArts", "DataArts Studio", "DevCloud"], [0], 10),
        ("judge", "盘古大模型采用分层架构，包含基础大模型与面向行业的行业大模型。",
         JUDGE, [0], 10),
        ("single", "ROC 曲线的横轴与纵轴分别是？",
         ["横轴假正例率 FPR、纵轴真正例率 TPR", "横轴真正例率 TPR、纵轴假正例率 FPR",
          "横轴精确率、纵轴召回率", "横轴阈值、纵轴准确率"], [0], 10),
    ]),
]


def main() -> int:
    ensure_schema()
    db = SessionLocal()
    try:
        course = db.query(Course).filter(Course.title == COURSE_TITLE).first()
        if course is None:
            print(f"未找到课程《{COURSE_TITLE}》")
            return 1
        course.intro = INTRO
        chapters = (db.query(CourseChapter).filter(CourseChapter.course_id == course.id)
                    .order_by(CourseChapter.sort).all())
        for ch, title in zip(chapters, CHAPTER_TITLES):
            ch.title = title
        print(f"课程简介与 {len(chapters)} 章标题已更新")

        teacher = db.query(Teacher).filter(Teacher.id == course.teacher_id).first()
        creator_id = teacher.user_id if teacher and teacher.user_id else None
        if creator_id is None:
            admin = db.query(User).filter(User.role == "admin").first()
            creator_id = admin.id if admin else None
        if creator_id is None:
            print("找不到可用的出题账号（讲师未绑定且无管理员），跳过建考试")
            db.commit()
            return 1

        for title, desc, minutes, questions in EXAMS:
            exists = (db.query(Exam).filter(Exam.course_id == course.id, Exam.title == title)
                      .first())
            if exists:
                print(f"已存在，跳过：{title}")
                continue
            exam = Exam(course_id=course.id, created_by=creator_id, title=title,
                        description=desc, duration_minutes=minutes, status=1)
            db.add(exam)
            db.flush()
            for i, (qtype, content, options, answer, score) in enumerate(questions, 1):
                db.add(ExamQuestion(exam_id=exam.id, qtype=qtype, content=content,
                                    options=json.dumps(options, ensure_ascii=False),
                                    answer=json.dumps(answer), score=score, sort=i))
            print(f"已创建：{title}（{len(questions)} 题）")
        db.commit()
        print("完成。")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
