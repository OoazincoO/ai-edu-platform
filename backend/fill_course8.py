"""补齐《AI工程师认证冲刺》课程内容 v2（幂等，可重复运行）。

内容依据华为 HCIA-AI（考试代码 H13-311）V4.0 官方考试大纲（中英文
大纲取并集）。v2 按用户要求把课程细分为 8 章（便于进度计算与学习
推荐），每章配一份章节测试（3 题），另有期末综合考试（10 题）：
1. 更新课程简介；章节补齐为 8 章并写入标题/时长/视频/讲义地址
   （与 frontend/public 的 c8-ch1..8 视频讲义配套）；
2. 创建 8 份章节测试 + 期末综合考试，出题人记为本课讲师绑定的
   教师账号；同名已存在则跳过；
3. 清理 v1 的三份旧章节测试（仅当无人作答时删除，有作答则保留并提示）。

用法（服务器 backend 目录、用服务 venv 的 python 运行）：
    /root/pythonAIpractice-edu-agent/backend/.venv/bin/python fill_course8.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import SessionLocal  # noqa: E402
from app.migrate import ensure_schema  # noqa: E402
from app.models import (Course, CourseChapter, Exam, ExamAttempt,  # noqa: E402
                        ExamQuestion, Teacher, User)

COURSE_TITLE = "AI工程师认证冲刺"
INTRO = ("面向华为 HCIA-AI（考试代码 H13-311，V4.0）认证的冲刺课程，按官方大纲权重编排："
         "人工智能概览（10%）、机器学习（20%）、深度学习与大模型基础（25%–30%）、"
         "AI 开发框架 PyTorch 与 MindSpore（20%）、华为人工智能平台——昇腾、达芬奇架构、"
         "CANN、ModelArts（20%），并融入 AI 业务流程与提示词工程、前沿应用。"
         "全课细分为 8 章，每章配套章节测试，全课以期末综合考试收官；真实考试 90 分钟、"
         "满分 1000 分、600 分及格，本课题目按真题题型（单选/多选/判断）与高频考点设计。")
# (章标题, 时长分钟)
CHAPTERS = [
    ("第一章 人工智能概览", 30),
    ("第二章 机器学习基础", 45),
    ("第三章 模型评估与优化", 45),
    ("第四章 深度学习基础", 45),
    ("第五章 经典网络：CNN与RNN", 60),
    ("第六章 Transformer与大模型", 60),
    ("第七章 AI开发框架", 45),
    ("第八章 华为平台与综合冲刺", 60),
]

JUDGE = ["正确", "错误"]

# 每章测试：(主题, [(题型, 题干, 选项, 正确下标), ...])，每题 10 分
CHAPTER_QUIZZES = [
    ("人工智能概览", [
        ("single", "人工智能三大学派中，以人工神经网络为代表、强调通过数据训练连接权重的是？",
         ["符号主义", "连接主义", "行为主义", "逻辑主义"], [1]),
        ("single", "下列哪一项不属于人工智能的「三要素」？",
         ["数据", "算法", "算力", "情感"], [3]),
        ("judge", "DeepSeek 是国产大模型的代表之一，推动了大模型的开源与低成本推理。",
         JUDGE, [0]),
    ]),
    ("机器学习基础", [
        ("single", "下列任务中属于无监督学习的是？",
         ["线性回归预测房价", "逻辑回归垃圾邮件分类", "K-means 客户分群", "决策树信用评级"], [2]),
        ("multiple", "一个完整的机器学习项目流程通常包括哪些环节？",
         ["数据收集与清洗", "特征工程", "模型训练与评估", "模型部署与监控"], [0, 1, 2, 3]),
        ("single", "下列哪一项不是特征选择（特征工程）的常用方法类别？",
         ["Filter 过滤法", "Wrapper 包装法", "Embedded 嵌入法", "数据标注法"], [3]),
    ]),
    ("模型评估与优化", [
        ("single", "分类评估指标中，精确率（Precision）的定义是？",
         ["预测为正例的样本中真正例的比例 TP/(TP+FP)", "真正例中被预测为正例的比例 TP/(TP+FN)",
          "全部样本预测正确的比例", "预测为负例的样本中真负例的比例"], [0]),
        ("judge", "过拟合是指模型在训练集上表现很好、但在新数据上泛化能力差。",
         JUDGE, [0]),
        ("single", "K 折交叉验证的主要作用是？",
         ["让训练速度变快 K 倍", "更可靠地估计模型的泛化性能", "自动完成特征工程", "替代测试集做最终验收"], [1]),
    ]),
    ("深度学习基础", [
        ("single", "单层感知机的典型局限是？",
         ["不能做回归任务", "不能解决线性不可分问题（如异或 XOR）", "不能使用梯度下降", "不能叠加多层"], [1]),
        ("single", "深度神经网络隐藏层最常用的激活函数是？",
         ["Sigmoid", "Tanh", "ReLU", "Softmax"], [2]),
        ("judge", "Dropout 在训练时随机丢弃一部分神经元，可以起到缓解过拟合的作用。",
         JUDGE, [0]),
    ]),
    ("经典网络：CNN与RNN", [
        ("single", "输入特征图 32×32，使用 5×5 卷积核、步长 1、无填充，输出特征图尺寸为？",
         ["28×28", "27×27", "32×32", "30×30"], [0]),
        ("single", "在 CNN 中，池化（Pooling）层的主要作用是？",
         ["增加参数数量", "降维并保留主要特征、增强平移不变性", "把特征图展开成向量", "计算损失函数"], [1]),
        ("judge", "GRU 是 LSTM 的简化变体，同样使用门控机制处理长序列依赖。",
         JUDGE, [0]),
    ]),
    ("Transformer与大模型", [
        ("judge", "Transformer 的自注意力机制中，Q、K、V 由同一输入经不同的线性变换得到。",
         JUDGE, [0]),
        ("single", "「思维链（CoT）」提示方法指的是？",
         ["把多个模型串联起来", "引导模型分步推理再给出结论", "把提示词加密传输", "让模型自动生成训练数据"], [1]),
        ("multiple", "下列哪些是大模型常见的使用/增强方式？",
         ["上下文学习（ICL）", "Few-shot 示例提示", "思维链（CoT）提示", "每次问答前都重新预训练一遍"], [0, 1, 2]),
    ]),
    ("AI开发框架", [
        ("judge", "在 PyTorch 中，自定义神经网络模型一般继承 nn.Module 并实现 forward 方法。",
         JUDGE, [0]),
        ("single", "下列哪一项不是 MindSpore 的运行模式？",
         ["GRAPH_MODE 图模式", "PYNATIVE_MODE 动态图模式", "KERAS_MODE 模式", "以上都是其模式"], [2]),
        ("single", "PyTorch 中一个标准训练步的正确顺序是？",
         ["前向传播 → 计算损失 → 反向传播 → 优化器更新参数", "反向传播 → 前向传播 → 更新参数 → 计算损失",
          "更新参数 → 前向传播 → 计算损失 → 反向传播", "计算损失 → 更新参数 → 前向传播 → 反向传播"], [0]),
    ]),
    ("华为平台与综合冲刺", [
        ("single", "关于昇腾 AI 处理器的定位，正确的是？",
         ["910 主要用于推理、310 主要用于训练", "910 主要用于训练、310 主要用于推理",
          "910 与 310 都是手机芯片", "910 与 310 定位完全相同"], [1]),
        ("single", "达芬奇架构的计算单元不包括下列哪一项？",
         ["Cube 立方体运算单元", "Vector 向量运算单元", "Scalar 标量运算单元", "GPU 图形渲染单元"], [3]),
        ("single", "CANN 在昇腾 AI 软件栈中的定位是？",
         ["异构计算架构，向上支撑 AI 框架、向下调度昇腾硬件", "一个数据集管理工具",
          "一个前端可视化框架", "一种数据标注规范"], [0]),
    ]),
]

FINAL_EXAM = ("期末综合考试：HCIA-AI 全真模拟",
              "覆盖全课六大模块，按真实考试题型结构组卷。共 10 题，满分 100 分，建议 60 分钟内完成。", 60, [
    ("single", "HCIA-AI 认证考试的基本信息，正确的是？",
     ["考试代码 H13-311，满分 1000 分，600 分及格", "考试代码 H12-311，满分 100 分，60 分及格",
      "考试代码 H13-111，满分 1000 分，800 分及格", "考试代码 H13-311，满分 100 分，90 分及格"], [0]),
    ("multiple", "人工智能的主要技术领域包括？",
     ["计算机视觉（CV）", "自然语言处理（NLP）", "语音识别与合成", "知识图谱"], [0, 1, 2, 3]),
    ("single", "逻辑回归中，把线性输出映射为 0–1 概率的激活函数是？",
     ["ReLU", "Sigmoid", "Tanh", "Softmax"], [1]),
    ("single", "下列哪一项不是回归任务的评估指标？",
     ["MAE", "MSE", "RMSE", "F1 值"], [3]),
    ("judge", "LSTM 通过遗忘门、输入门、输出门三个门控结构缓解了普通 RNN 的梯度消失问题。",
     JUDGE, [0]),
    ("single", "LoRA 在大模型微调中属于哪一类方法？",
     ["全量参数微调", "参数高效微调（只训练低秩适配参数）", "提示词工程", "数据增强"], [1]),
    ("multiple", "下列哪些属于有效的提示词工程技巧？",
     ["在提示中给出少量示例（Few-shot）", "明确指定角色与任务要求", "要求模型分步推理再给结论",
      "把温度参数调到最高就必然更准确"], [0, 1, 2]),
    ("single", "华为云提供的一站式 AI 开发平台是？",
     ["ModelArts", "CodeArts", "DataArts Studio", "DevCloud"], [0]),
    ("judge", "盘古大模型采用分层架构，包含基础大模型与面向行业的行业大模型。",
     JUDGE, [0]),
    ("single", "ROC 曲线的横轴与纵轴分别是？",
     ["横轴假正例率 FPR、纵轴真正例率 TPR", "横轴真正例率 TPR、纵轴假正例率 FPR",
      "横轴精确率、纵轴召回率", "横轴阈值、纵轴准确率"], [0]),
])

OLD_QUIZ_TITLES = ["章节测试一：人工智能概览与机器学习", "章节测试二：深度学习与大模型基础",
                   "章节测试三：开发框架与华为平台"]


def _add_exam(db, course_id, creator_id, title, desc, minutes, questions):
    exam = Exam(course_id=course_id, created_by=creator_id, title=title,
                description=desc, duration_minutes=minutes, status=1)
    db.add(exam)
    db.flush()
    for i, (qtype, content, options, answer) in enumerate(questions, 1):
        db.add(ExamQuestion(exam_id=exam.id, qtype=qtype, content=content,
                            options=json.dumps(options, ensure_ascii=False),
                            answer=json.dumps(answer), score=10, sort=i))
    return exam


def main() -> int:
    ensure_schema()
    db = SessionLocal()
    try:
        course = db.query(Course).filter(Course.title == COURSE_TITLE).first()
        if course is None:
            print(f"未找到课程《{COURSE_TITLE}》")
            return 1
        course.intro = INTRO

        # 章节补齐为 8 章：已有章改标题/时长，新章按编号补建并挂视频讲义
        existing = {ch.sort: ch for ch in db.query(CourseChapter)
                    .filter(CourseChapter.course_id == course.id).all()}
        for i, (title, minutes) in enumerate(CHAPTERS, 1):
            ch = existing.get(i)
            if ch is None:
                ch = CourseChapter(course_id=course.id, sort=i)
                db.add(ch)
                print(f"新增章节：{title}")
            ch.title = title
            ch.duration_minutes = minutes
            ch.video_url = f"/videos/c8-ch{i}.mp4"
            ch.doc_url = f"/docs/c8-ch{i}.html"
        db.flush()
        print(f"课程简介与 8 章已就绪")

        teacher = db.query(Teacher).filter(Teacher.id == course.teacher_id).first()
        creator_id = teacher.user_id if teacher and teacher.user_id else None
        if creator_id is None:
            admin = db.query(User).filter(User.role == "admin").first()
            creator_id = admin.id if admin else None
        if creator_id is None:
            print("找不到可用的出题账号，跳过建考试")
            db.commit()
            return 1

        # 清理 v1 旧章节测试（无作答才删）
        for old_title in OLD_QUIZ_TITLES:
            old = (db.query(Exam).filter(Exam.course_id == course.id, Exam.title == old_title)
                   .first())
            if old is None:
                continue
            attempts = db.query(ExamAttempt).filter(ExamAttempt.exam_id == old.id).count()
            if attempts:
                print(f"旧测试已有 {attempts} 人作答，保留：{old_title}")
            else:
                db.delete(old)
                print(f"已删除 v1 旧测试：{old_title}")
        db.flush()

        for i, (topic, questions) in enumerate(CHAPTER_QUIZZES, 1):
            title = f"第{i}章章节测试：{topic}"
            if db.query(Exam).filter(Exam.course_id == course.id, Exam.title == title).first():
                print(f"已存在，跳过：{title}")
                continue
            _add_exam(db, course.id, creator_id, title,
                      f"对应第{i}章「{CHAPTERS[i - 1][0]}」。共 {len(questions)} 题，满分 {len(questions) * 10} 分。",
                      10, questions)
            print(f"已创建：{title}（{len(questions)} 题）")

        title, desc, minutes, questions = FINAL_EXAM
        if db.query(Exam).filter(Exam.course_id == course.id, Exam.title == title).first():
            print(f"已存在，跳过：{title}")
        else:
            _add_exam(db, course.id, creator_id, title, desc, minutes, questions)
            print(f"已创建：{title}（{len(questions)} 题）")
        db.commit()
        print("完成。")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
