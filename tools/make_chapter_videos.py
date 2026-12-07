# -*- coding: utf-8 -*-
"""课程8《AI工程师认证冲刺》章节配套视频生成（纯代码绘制 + 配音 + 字幕）。

方法与「阿铭用代码讲AI」系列一致：每一帧由 Python + Pillow 绘制，
配音用 TTS 分场景合成，字幕按句在底部黑条切换，最后 ffmpeg 合成。
画面 1280x720 / 12fps（幻灯讲解风格），深紫底与站内标题卡同系。

用法：
    python3 make_chapter_videos.py tts     # 只合成配音到 /tmp/c8vid/audio
    python3 make_chapter_videos.py render  # 渲染并覆盖 frontend/public/videos/c8-ch*.mp4
配音文本注意：每段开头不要放英文单词（TTS 对段首拉丁词会异常拖长）。
"""
import json
import math
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
VIDEOS = os.path.join(ROOT, "frontend", "public", "videos")
WORK = os.path.expanduser("~/workspace/tmp/c8vid")  # /tmp 只有 512M，帧文件会爆
AUD = os.path.join(WORK, "audio")
FR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
W, H, FPS = 1280, 720, 12
VOICE = "avocado_v2:MAI_03"  # 与 AI 科普系列同一把讲解嗓

COURSE = "AI工程师认证冲刺"
CN = ["一", "二", "三", "四", "五", "六", "七", "八"]

# 每章：(话题, [(场景标题, [要点...], 配音稿), ...])；首景为标题场（要点即本章导览）
CHAPTERS = [
    ("人工智能概览", [
        ("本章导览", ["人工智能的定义与三大学派", "AI 三要素：数据、算法、算力", "技术领域与产业动态"],
         "欢迎来到第一章，人工智能概览。这一章是全课的地图：先弄清人工智能是什么，再记住三大学派和三要素，最后看看这个行业正在发生什么。"),
        ("定义与三大学派", ["人工智能：让机器模拟人类智能的学科", "符号主义：靠知识与规则做推理", "连接主义：靠神经网络从数据中学习", "行为主义：靠感知与行动、强化学习"],
         "人工智能，就是让机器模拟人类智能的学科。它有三个学派：符号主义靠知识和规则推理；连接主义靠神经网络从数据里学习，这是今天深度学习的老祖宗；行为主义强调感知和行动，代表就是强化学习。考试最爱考三者的对应关系。"),
        ("三要素", ["数据：学习的原材料", "算法：从数据中找规律的方法", "算力：把算法跑起来的硬件能力"],
         "支撑人工智能的三要素是数据、算法和算力。数据是原材料，算法是找规律的方法，算力决定跑得动多大的模型。三者缺一不可，这是本章的送分题。"),
        ("技术领域与产业", ["计算机视觉、自然语言处理", "语音识别与合成、知识图谱、推荐系统", "国产大模型推动开源与低成本推理"],
         "人工智能的主要技术领域包括计算机视觉、自然语言处理、语音、知识图谱和推荐系统。产业方面，以深度求索为代表的国产大模型，正在推动开源和低成本推理；华为则提出全栈全场景人工智能，盘古大模型采用基础大模型加行业大模型的分层架构。"),
        ("考点提示", ["三大学派对应关系必考", "三要素构成必考", "学完去做第1章章节测试"],
         "本章考点提示：三大学派的对应关系、三要素的构成，是最高频的送分题。学完这一章，别忘了去做第一章的章节测试，三道题自测一下。"),
    ]),
    ("机器学习基础", [
        ("本章导览", ["监督、无监督与强化学习", "机器学习项目的标准流程", "特征工程的三大类方法"],
         "欢迎来到第二章，机器学习基础。这一章讲三件事：机器学习的几种学习范式、一个项目的标准流程、以及特征工程的三大类方法。"),
        ("学习范式", ["监督学习：有标签，分分类与回归", "无监督学习：无标签，做聚类与降维", "集成学习：随机森林与梯度提升树"],
         "按有没有标签，机器学习分成几类。监督学习有标签，输出是类别的叫分类，比如逻辑回归、决策树；输出是连续数值的叫回归。无监督学习没有标签，典型任务是聚类和降维，比如 K 均值聚类。把多个模型组合起来，就是集成学习，随机森林和梯度提升树是代表。"),
        ("标准流程", ["数据收集与划分：训练、验证、测试", "数据清洗与特征工程", "模型训练、评估调优、部署监控"],
         "一个完整的机器学习项目，流程是固定的：先收集数据并划分成训练集、验证集和测试集；再做数据清洗和特征工程；然后训练模型、评估调优；最后部署上线并持续监控。流程类多选题，就按这个顺序记。"),
        ("特征工程", ["过滤法：按统计指标先筛选", "包装法：按模型效果做搜索", "嵌入法：训练过程中自动选择"],
         "特征选择有三大类方法：过滤法按统计指标先筛一遍；包装法拿模型效果当标准来搜索组合；嵌入法在训练过程中自动完成选择。名字和思路要一一对应，别混。"),
        ("考点提示", ["任务归类：分类、回归、聚类", "特征工程三类方法辨析", "学完去做第2章章节测试"],
         "本章考点：给一个任务，能判断它属于分类、回归还是聚类；特征工程三类方法要能辨析。学完去做第二章章节测试。"),
    ]),
    ("模型评估与优化", [
        ("本章导览", ["过拟合、欠拟合与泛化", "分类与回归的评估指标", "交叉验证的作用"],
         "欢迎来到第三章，模型评估与优化。模型训练完，怎么知道它好不好、会不会只是背下了训练数据？这一章给你答案。"),
        ("过拟合与泛化", ["过拟合：训练好、新数据差", "欠拟合：训练本身就差", "K 折交叉验证：轮换验证、估计更可靠"],
         "过拟合，是指模型在训练集上表现很好，遇到新数据就不行，本质是方差太高；欠拟合则是训练本身就没学好。判断泛化能力有个常用办法：K 折交叉验证，把数据轮换着当验证集，估计更可靠。"),
        ("分类指标", ["精确率：报出的正例里有多少是真的", "召回率：真正的正例里找回多少", "F1：精确率与召回率的调和平均"],
         "分类指标都来自混淆矩阵。精确率，是预测为正例的样本里、真正例的比例；召回率，是全部真正例里、被找回来的比例；F1 值是两者的调和平均。受试者工作特征曲线，横轴是假正例率，纵轴是真正例率，别记反。"),
        ("回归指标", ["平均绝对误差、均方误差、均方根误差", "决定系数：越接近 1 拟合越好", "问指标先分清：分类还是回归"],
         "回归任务用另一套指标：平均绝对误差、均方误差和均方根误差，其中均方根误差对大误差更敏感；决定系数越接近一，拟合越好。答题前先分清题目问的是分类指标还是回归指标，F1 值混进回归指标里就是陷阱。"),
        ("考点提示", ["精确率与召回率的定义辨析", "受试者工作特征曲线横纵轴", "学完去做第3章章节测试"],
         "本章考点提示：精确率和召回率的定义辨析、曲线横纵轴，是必考题；计算题先写混淆矩阵再套公式。学完去做第三章章节测试。"),
    ]),
    ("深度学习基础", [
        ("本章导览", ["从感知机到多层网络", "训练闭环：前向、损失、反向、更新", "激活、优化器与正则化"],
         "欢迎来到第四章，深度学习基础。深度学习是大纲里权重最高的模块，这一章先打地基：神经网络怎么训练、激活函数怎么选、过拟合怎么治。"),
        ("从感知机到全连接网络", ["感知机只能解决线性可分问题", "异或问题需要多层网络加非线性激活", "层数加深带来梯度消失与爆炸风险"],
         "感知机是最简单的神经网络，但它只能画一条直线，只能解决线性可分问题，连异或都做不到。解决办法是叠加多层网络并加入非线性激活函数。不过层数太深，又会带来梯度消失和梯度爆炸，需要靠合适的激活、归一化和残差结构来缓解。"),
        ("训练闭环", ["前向计算得到预测", "损失函数衡量差距", "反向传播求梯度，优化器更新参数"],
         "神经网络的训练是一个闭环：先前向计算得到预测值；再用损失函数衡量和真实答案的差距；然后反向传播求出每个参数的梯度；最后优化器按梯度更新参数。这个闭环转很多轮，模型就慢慢学好了。"),
        ("激活、优化器与正则化", ["隐藏层常用 ReLU，输出层看任务选", "优化器常用 Adam", "正则化：L1、L2、Dropout、早停"],
         "激活函数怎么选：隐藏层最常用的是 ReLU；二分类输出层用 Sigmoid，多分类用 Softmax。优化器工程上常用 Adam。对抗过拟合有四件套：L1 和 L2 正则、随机丢弃神经元的 Dropout、早停，再加上数据增强。"),
        ("考点提示", ["激活函数的范围与用途", "Dropout 的作用机制", "学完去做第4章章节测试"],
         "本章考点：激活函数的取值范围和用途、优化器的辨识、Dropout 的作用机制。学完去做第四章章节测试。"),
    ]),
    ("经典网络：CNN与RNN", [
        ("本章导览", ["卷积网络：为图像而生", "循环网络：为序列而生", "LSTM 的门控机制"],
         "欢迎来到第五章，经典网络。这一章看两大经典骨架：处理图像的卷积神经网络，和处理序列的循环神经网络。"),
        ("卷积神经网络", ["卷积层提取局部特征", "池化层降维、增强平移不变性", "全连接层完成分类"],
         "卷积神经网络的结构分三段：卷积层用小窗口在图像上滑动，提取局部特征；池化层负责降维，保留主要特征，还能增强平移不变性；最后全连接层完成分类。"),
        ("输出尺寸计算", ["公式：（输入减核加两倍填充）除以步长再加一", "例：32 输入、5 核、无填充、步长 1 得 28", "填充为 1 时得 30"],
         "输出尺寸有个必考公式：输入边长减去卷积核，加上两倍填充，除以步长，再加一。举个例子：输入三十二、卷积核五、步长一、无填充，输出就是二十八乘二十八；填充为一时，输出是三十乘三十。套公式，别硬猜。"),
        ("循环网络与 LSTM", ["普通循环网络记不住长程依赖", "LSTM 用遗忘门、输入门、输出门", "GRU 是 LSTM 的简化版"],
         "循环神经网络处理序列数据，但它记性不好，长程依赖差，还容易梯度消失。长短期记忆网络靠三个门来解决：遗忘门决定忘什么，输入门决定记什么，输出门决定输出什么。门控循环单元是它的简化版，结构更少，效果接近。"),
        ("考点提示", ["输出尺寸公式必练", "LSTM 三个门的名称与作用", "学完去做第5章章节测试"],
         "本章考点提示：卷积输出尺寸是必考计算题，LSTM 三个门的名称和作用要能默写。学完去做第五章章节测试。"),
    ]),
    ("Transformer与大模型", [
        ("本章导览", ["自注意力机制怎么工作", "Transformer 的结构要点", "预训练加微调的新范式"],
         "欢迎来到第六章，Transformer 与大模型。这是新版大纲的新增重点：今天的大模型，骨架几乎都来自 Transformer。"),
        ("自注意力机制", ["Q、K、V 来自同一输入的不同变换", "多头注意力并行捕捉多种关系", "位置编码注入顺序信息"],
         "自注意力的核心是三组向量：查询、键和值，它们由同一份输入经过不同的线性变换得到。注意力做的事，就是拿查询去和每个键算相关程度，再按权重汇总对应的值。多头注意力相当于并行开几组这样的计算，捕捉不同种类的关系；顺序信息则靠位置编码补进来。"),
        ("Transformer 结构", ["编码器与解码器是经典形态", "支撑翻译与文本生成", "是大模型的通用骨架"],
         "Transformer 的经典形态是编码器加解码器：编码器负责理解输入，解码器负责生成输出，机器翻译就是典型场景。后来的大模型大多只取其中一半：只用解码器的 GPT 系列，和只用编码器的 BERT，是两个代表。"),
        ("大模型基础", ["大规模预训练加下游微调", "规模扩大出现涌现能力", "使用：上下文学习、思维链；微调：LoRA"],
         "大模型的范式是先在大规模数据上预训练，再针对任务微调；微调可以全量做，也可以用 LoRA 这类参数高效方法，只训练一小部分新增参数。规模大到一定程度，会出现小模型没有的涌现能力。用好大模型还有两个技巧：给少量示例的上下文学习，和引导分步推理的思维链。"),
        ("考点提示", ["Q、K、V 的来源", "思维链的含义、LoRA 的类别", "学完去做第6章章节测试"],
         "本章考点：注意力里三组向量的来源、思维链的含义、LoRA 属于哪类微调方法。学完去做第六章章节测试。"),
    ]),
    ("AI开发框架", [
        ("本章导览", ["张量与计算图", "PyTorch 的训练闭环", "MindSpore 的两种模式"],
         "欢迎来到第七章，AI 开发框架。大纲明确点名两个框架，PyTorch 和 MindSpore，权重占到两成，这一章双线都要过。"),
        ("张量与计算图", ["张量：框架的基本数据结构", "静态图：先定义后执行、便于优化部署", "动态图：即时执行、调试友好"],
         "框架的基本数据结构是张量，也就是多维数组。计算图有两种玩法：静态图先把图定义好再执行，便于优化和部署；动态图写一行跑一行，调试友好。搞清这组概念，后面两个框架的差异就好理解了。"),
        ("PyTorch 要点", ["模型继承 nn.Module，实现 forward", "训练：前向、损失、反向、更新、清零梯度", "LeNet 是经典入门实战网络"],
         "PyTorch 里，自定义模型一般继承 nn 点 Module 类，并实现 forward 方法。训练一步的顺序是固定的：前向传播、计算损失、反向传播、优化器更新参数、梯度清零。经典入门实战网络是 LeNet。这套闭环的顺序，是本章的必背点。"),
        ("MindSpore 要点", ["华为自研框架，原生适配昇腾", "网络继承 Cell，在 construct 中定义计算", "两种模式：图模式与动态图模式"],
         "MindSpore 是华为自研的框架，原生适配昇腾芯片，还支持自动并行。它的网络继承 Cell 类，在 construct 方法里定义计算。它有两种运行模式：图模式和动态图模式，英文名也要眼熟，考试会直接给英文选项。"),
        ("考点提示", ["PyTorch 训练闭环五步顺序", "MindSpore 两模式的名称", "学完去做第7章章节测试"],
         "本章考点提示：PyTorch 训练闭环的步骤顺序、MindSpore 两种模式的名称，记牢。学完去做第七章章节测试。"),
    ]),
    ("华为平台与综合冲刺", [
        ("本章导览", ["达芬奇架构与昇腾芯片", "CANN 与 ModelArts 的定位", "业务流程、提示词工程与考前自查"],
         "欢迎来到第八章，华为平台与综合冲刺。最后一章把华为的专有知识点收齐，再做一轮全课自查，然后去挑战期末综合考试。"),
        ("华为人工智能平台", ["达芬奇：Cube、Vector、Scalar 三单元", "昇腾 910 做训练、310 做推理", "CANN 向上支撑框架、向下调度硬件"],
         "华为平台先记达芬奇架构：它是昇腾芯片的计算架构，包含立方体、向量和标量三类计算单元。昇腾系列里，九幺零面向训练，三幺零面向推理。软件栈方面，CANN 是异构计算架构，向上支撑 PyTorch 和 MindSpore，向下调度昇腾硬件；ModelArts 则是华为云的一站式人工智能开发平台。"),
        ("业务流程与提示词工程", ["流程：业务理解、数据工程、模型工程、上线运营", "提示词：定角色、给示例、分步推理、约束格式", "前沿应用：语音助手、智能汽车、AI for Science 等"],
         "英文大纲还考人工智能业务流程：业务理解、数据工程、模型工程、上线运营。提示词工程的要点是：明确角色与任务、给少量示例、要求分步推理、约束输出格式。前沿应用方面，语音助手、智能家居、智能汽车、智能推荐，还有 AI for Science，都是大纲列举的方向。"),
        ("考前自查", ["三大学派、三要素、指标公式过一遍", "尺寸公式、三门、QKV 能说清", "八份章节测试做完，错题回看讲义"],
         "最后做个考前自查：三大学派和三要素能默写；分类指标公式能手算；卷积尺寸公式能套用；长短期记忆的三个门和注意力的三组向量能说清；华为专有定位能一一对应。八份章节测试都做完、错题回看对应讲义小节，就可以进期末综合考试了。"),
        ("期末综合考试", ["10 题、满分 100 分，覆盖六大模块", "按真实节奏：90 分钟、1000 分制、600 分及格", "祝你冲刺成功"],
         "期末综合考试共有十道题，满分一百分，覆盖全课六大模块。请按真实考试的节奏要求自己：九十分钟、一千分制、六百分及格。祝你冲刺成功，一次通过。"),
    ]),
]


def F(size, bold=False):
    return ImageFont.truetype(FB if bold else FR, int(size), index=2)


_BG_CACHE = None


def bg():
    """背景（渐变+圆点阵）全片不变，只算一次后每帧复制。"""
    global _BG_CACHE
    if _BG_CACHE is None:
        import numpy as np
        xs = np.linspace(0, 1, W)[None, :]
        ys = np.linspace(0, 1, H)[:, None]
        t = xs * 0.6 + ys * 0.4
        arr = np.stack([52 + 26 * t, 24 + 8 * t, 128 - 34 * t], axis=-1).astype("uint8")
        img = Image.fromarray(arr, "RGB")
        d0 = ImageDraw.Draw(img, "RGBA")
        for gx in range(40, W, 56):
            for gy in range(40, H, 56):
                d0.ellipse([gx - 1, gy - 1, gx + 1, gy + 1], fill=(255, 255, 255, 26))
        _BG_CACHE = img
    img = _BG_CACHE.copy()
    return img, ImageDraw.Draw(img, "RGBA")


def wrap(text, font, max_w, draw):
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def draw_scene(ch_no, topic, scene_title, bullets, shown, subtitle, is_title=False):
    img, d = bg()
    d.text((46, 30), COURSE, font=F(24), fill=(203, 213, 255))
    tag = f"第{CN[ch_no - 1]}章"
    d.text((W - 46 - d.textlength(tag, font=F(24, True)), 30), tag, font=F(24, True), fill=(167, 243, 208))
    d.line([46, 76, W - 46, 76], fill=(255, 255, 255, 70), width=2)
    if is_title:
        big = f"第{CN[ch_no - 1]}章"
        d.text(((W - d.textlength(big, font=F(76, True))) / 2, 150), big, font=F(76, True), fill=(255, 255, 255))
        tp = topic
        d.text(((W - d.textlength(tp, font=F(54, True))) / 2, 250), tp, font=F(54, True), fill=(255, 255, 255))
        y = 380
        for b in bullets[:shown]:
            tw = d.textlength(b, font=F(30))
            d.rounded_rectangle([(W - tw) / 2 - 26, y - 8, (W + tw) / 2 + 26, y + 46], radius=24, fill=(255, 255, 255, 28))
            d.text(((W - tw) / 2, y), b, font=F(30), fill=(224, 231, 255))
            y += 66
    else:
        d.text((64, 104), scene_title, font=F(42, True), fill=(255, 255, 255))
        y = 190
        for i, b in enumerate(bullets):
            if i >= shown:
                break
            d.ellipse([70, y + 10, 94, y + 34], fill=(52, 211, 153))
            num = str(i + 1)
            d.text((82 - d.textlength(num, font=F(20, True)) / 2, y + 11), num, font=F(20, True), fill=(6, 40, 30))
            for j, line in enumerate(wrap(b, F(32), W - 240, d)):
                d.text((118, y + j * 44), line, font=F(32), fill=(226, 232, 240))
            y += 44 * max(1, len(wrap(b, F(32), W - 240, d))) + 30
    # 字幕黑条
    d.rectangle([0, H - 108, W, H], fill=(0, 0, 0, 168))
    lines = wrap(subtitle, F(30), W - 120, d)[:2]
    sy = H - 100 if len(lines) > 1 else H - 82
    for line in lines:
        d.text(((W - d.textlength(line, font=F(30))) / 2, sy), line, font=F(30), fill=(255, 255, 255))
        sy += 42
    return img


def sentences(text):
    out, cur = [], ""
    for ch in text:
        cur += ch
        if ch in "。；！？":
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return [s for s in out if s.strip()]


def dur_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "json", path], capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def tts_all():
    os.makedirs(AUD, exist_ok=True)
    for ci, (topic, scenes) in enumerate(CHAPTERS, 1):
        for si, (_, _, script) in enumerate(scenes, 1):
            out = os.path.join(AUD, f"ch{ci}_s{si}.mp3")
            if os.path.exists(out) and os.path.getsize(out) > 1000:
                continue
            r = subprocess.run(["/opt/hatch/bin/tts", "speak", "--output", out,
                                "--voice", VOICE, "--language", "zh", "--text-stdin"],
                               input=script, capture_output=True, text=True, timeout=180)
            print(ci, si, "ok" if os.path.exists(out) else ("FAIL " + (r.stderr or r.stdout)[-200:]))


def render_all():
    for ci, (topic, scenes) in enumerate(CHAPTERS, 1):
        seg_files = []
        for si, (stitle, bullets, script) in enumerate(scenes, 1):
            mp3 = os.path.join(AUD, f"ch{ci}_s{si}.mp3")
            total = dur_of(mp3) + 0.5
            sents = sentences(script)
            # 每句的时间窗（按字数比例），决定字幕与要点出现的时刻
            weights = [len(s) for s in sents]
            wsum = sum(weights) or 1
            bounds, acc = [], 0.0
            for w_ in weights:
                acc += total * w_ / wsum
                bounds.append(acc)
            frames = int(total * FPS)
            sdir = os.path.join(WORK, f"frames_ch{ci}_s{si}")
            os.makedirs(sdir, exist_ok=True)
            for f in range(frames):
                t = f / FPS
                sent_idx = next((k for k, b in enumerate(bounds) if t < b), len(bounds) - 1)
                if si == 1:
                    shown = len(bullets)  # 导览要点一次全出
                else:
                    shown = min(len(bullets), 1 + int(t / max(total, 0.1) * len(bullets)))
                img = draw_scene(ci, topic, stitle, bullets, shown,
                                 sents[sent_idx] if sents else "", is_title=(si == 1))
                img.save(os.path.join(sdir, f"f{f:04d}.png"))
            seg = os.path.join(WORK, f"seg_ch{ci}_s{si}.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS),
                            "-i", os.path.join(sdir, "f%04d.png"), "-i", mp3,
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                            "-c:a", "aac", "-shortest", seg], check=True)
            seg_files.append(seg)
            import shutil
            shutil.rmtree(sdir, ignore_errors=True)  # 帧只留到本段编码完成，省磁盘
            print("seg", ci, si, f"{total:.1f}s")
        lst = os.path.join(WORK, f"list_ch{ci}.txt")
        with open(lst, "w") as fh:
            for sfile in seg_files:
                fh.write(f"file '{sfile}'\n")
        out = os.path.join(VIDEOS, f"c8-ch{ci}.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                        "-i", lst, "-c", "copy", out], check=True)
        print("chapter done", ci, out, os.path.getsize(out), f"{dur_of(out):.0f}s")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("tts", "all"):
        tts_all()
    if mode in ("render", "all"):
        render_all()
