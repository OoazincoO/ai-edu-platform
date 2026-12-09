<!-- 页面用途：智课方舟官网主页（对外展示，免登录访问）：Apple 式营销页，含主视觉、平台数据、小艾伴学、课程展示、编程工坊、作业考试评估、作业批改、三角色与实习就业区块，数据取自公开课程接口 -->
<template>
  <div class="site">
    <!-- 官网导航：毛玻璃细栏 -->
    <header class="s-nav">
      <div class="s-nav-in">
        <span class="s-brand" @click="scrollTop">
          <span class="s-badge"><el-icon :size="14"><Reading /></el-icon></span>智课方舟
        </span>
        <nav class="s-links">
          <a @click="go('/courses')">课程</a>
          <a @click="scrollTo('xiaoai')">小艾伴学</a>
          <a @click="scrollTo('courses')">精品课</a>
          <a @click="scrollTo('workshop')">编程工坊</a>
          <a @click="go('/jobs')">实习就业</a>
        </nav>
        <span class="s-actions">
          <a class="s-login" @click="go('/login')">登录</a>
          <button class="s-cta" @click="go('/')">进入平台</button>
        </span>
      </div>
    </header>

    <!-- 主视觉 -->
    <section class="hero">
      <p class="eyebrow">智课方舟 · AI 在线学习平台</p>
      <h1 class="hero-title">让每一次学习，<br />都有 AI 陪着走。</h1>
      <p class="hero-sub">精品课程、随问随答的 AI 伴学小艾、写完就能跑的编程工坊——从学完一章到通过评估，一条路走到底。</p>
      <div class="hero-ctas">
        <button class="btn-blue" @click="go('/courses')">开始学习</button>
        <a class="link-more" @click="scrollTo('xiaoai')">认识小艾 <span class="chev">›</span></a>
      </div>
      <!-- 平台界面示意（纯样式绘制） -->
      <div class="mock-window">
        <div class="mock-bar"><span class="dot r" /><span class="dot y" /><span class="dot g" /><span class="mock-url">智课方舟 · 学习空间</span></div>
        <div class="mock-body">
          <div class="mock-head">
            <div>
              <p class="mock-h-title">智课方舟 · 学习空间</p>
              <p class="mock-h-sub">今日推荐路线：Python 基础 → 机器学习 → AI 工程师冲刺</p>
            </div>
            <span class="mock-online">小艾伴学在线</span>
          </div>
          <div class="mock-grid">
            <div class="mock-card" v-for="c in courses.slice(0, 3)" :key="c.id">
              <div class="mock-cover-wrap">
                <img v-if="coverFor(c)" :src="coverFor(c)" class="mock-cover-img" alt="" />
                <div v-else class="mock-cover" :style="{ background: gradFor(c.id) }">{{ (c.title || '课').slice(0, 2) }}</div>
                <span class="mock-price">{{ c.is_free ? '免费' : '¥' + c.price }}</span>
              </div>
              <p class="mock-c-title">{{ c.title }}</p>
              <p class="mock-c-meta">讲师：{{ c.teacher_name || '平台讲师' }} · {{ c.rating ? '★ ' + c.rating : '暂无评分' }}</p>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 数据带 -->
    <section class="band">
      <div class="stats">
        <div class="stat"><span class="s-num">9</span><span class="s-label">门精品课程</span></div>
        <div class="stat"><span class="s-num">32</span><span class="s-label">章图文讲义</span></div>
        <div class="stat"><span class="s-num">4</span><span class="s-label">项 AI 学习助手</span></div>
        <div class="stat"><span class="s-num">5</span><span class="s-label">种语言在线运行</span></div>
      </div>
    </section>

    <!-- 小艾伴学 -->
    <section id="xiaoai" class="sec">
      <div class="sec-in two-col">
        <div>
          <h2 class="sec-title">有问题，<br />随时问小艾。</h2>
          <p class="sec-copy">她住在每个课程页的右下角，讲题先给思路、再给步骤，还能换个讲法、举个例子。付费课没买之前，她绝不剧透——该守的边界，一条不差。</p>
          <a class="link-more" @click="go('/ai/chat')">去问小艾 <span class="chev">›</span></a>
        </div>
        <div class="chat-mock">
          <div class="bubble me">递归到底怎么理解？</div>
          <div class="bubble ai">先想俄罗斯套娃：大娃里装着小娃，打开方式都一样，直到最小的那个不用再打开——这就是递归的「出口」。</div>
          <div class="bubble ai">写成代码分两步：① 先写最小情况直接返回；② 再让函数调用自己、问题规模变小。要我给你一个阶乘的例子吗？</div>
          <div class="chip-row"><span class="chip">换个讲法</span><span class="chip">给个例子</span><span class="chip">出道题考我</span></div>
        </div>
      </div>
    </section>

    <!-- 精品课程（真实数据，样式按选定稿：大标题 + 筛选胶囊 + 浅灰大卡） -->
    <section id="courses" class="sec oc-sec">
      <div class="sec-in">
        <h2 class="oc-title">好课，不需要找。</h2>
        <p class="oc-sub">{{ courses.length }} 门课程、32 个章节，视频与讲义一章一份、配套齐全。<br />进度与目录实时同步，学到哪儿一目了然。</p>
        <div class="oc-pills">
          <button class="oc-pill" :class="{ on: filter === 'all' }" @click="filter = 'all'">全部</button>
          <button class="oc-pill" :class="{ on: filter === 'free' }" @click="filter = 'free'">免费课</button>
          <button class="oc-pill" :class="{ on: filter === 'paid' }" @click="filter = 'paid'">付费课</button>
        </div>
        <div class="oc-grid">
          <article class="oc-card" v-for="c in shown" :key="c.id" @click="go(`/courses/${c.id}`)">
            <p class="oc-eye">{{ c.direction || c.category || '精品课程' }}</p>
            <h3 class="oc-name">{{ c.title }}</h3>
            <p class="oc-desc">{{ c.intro }}</p>
            <p class="oc-price" :class="{ free: c.is_free }">{{ c.is_free ? '免费' : '¥' + c.price }}</p>
            <div class="oc-meta">
              <span>{{ c.teacher_name || '平台讲师' }}</span>
              <span>{{ c.rating ? '评分 ' + c.rating : '暂无评分' }}</span>
              <span>{{ c.learner_count ?? 0 }} 人在学</span>
            </div>
          </article>
        </div>
        <p v-if="filtered.length > 4" class="oc-fold-row">
          <button class="oc-fold" @click="expanded = !expanded">{{ expanded ? '收起课程' : `展开全部 ${filtered.length} 门课程` }} <span class="oc-chev" :class="{ up: expanded }">›</span></button>
        </p>
        <p class="oc-note">未购买的付费课只展示公开标题与目录，不下发视频与讲义地址；知识拓扑与小艾答疑同样只引用公开内容。</p>
      </div>
    </section>

    <!-- 编程工坊（黑场） -->
    <section id="workshop" class="sec dark">
      <div class="sec-in">
        <h2 class="sec-title light">代码，写完就能跑。</h2>
        <p class="sec-copy light-dim">Python、Java、C、C++、JavaScript 五种语言在线运行；AI 帮你改代码，先预览、你点头才落盘；还有一块真的交互终端，input() 也能现场喂。</p>
        <div class="code-window">
          <div class="mock-bar dark-bar"><span class="dot r" /><span class="dot y" /><span class="dot g" /><span class="mock-url dim">编程工坊 · main.py</span></div>
          <pre class="code"><span class="ck">def</span> <span class="cf">fib</span>(n):
    a, b = 0, 1
    <span class="ck">for</span> _ <span class="ck">in</span> <span class="cf">range</span>(n):
        a, b = b, a + b
    <span class="ck">return</span> a

<span class="cf">print</span>(fib(10))</pre>
          <p class="code-out">▶ 运行结果：55（0.04 秒）</p>
        </div>
        <div class="dark-points">
          <span>静态安全检查先行</span><span>沙箱限时 3 秒</span><span>AI 改码预览确认</span><span>真终端 PTY</span>
        </div>
      </div>
    </section>

    <!-- 作业 · 考试 · 评估 -->
    <section class="sec band-bg">
      <div class="sec-in">
        <h2 class="sec-title center">学完，还要测得明白。</h2>
        <div class="trio">
          <div class="trio-card">
            <h3>作业</h3>
            <p>老师布置时自选批改方式：AI 自动批改即时出分，或人工批改、AI 只给建议。新作业一发布，通知立刻到。</p>
          </div>
          <div class="trio-card">
            <h3>考试</h3>
            <p>每章都有章节测试，课程配期末综合考试；交卷即判分，还能逐题复盘错在哪。</p>
          </div>
          <div class="trio-card">
            <h3>知识评估</h3>
            <p>学完全部章节才能生成：考试、作业、完成度三项加权，给出掌握分数和逐章薄弱点。</p>
          </div>
        </div>
      </div>
    </section>

    <!-- 作业批改（炭灰场） -->
    <section class="sec band-charcoal">
      <div class="sec-in">
        <h2 class="sec-title light center">作业批改，方式你定。</h2>
        <p class="dsub">教师发布作业时可选批改方式：代码自动运行判分、教师人工评阅，或两者结合。新作业与考试安排一发布，学生首页立刻收到通知。</p>
        <div class="dtrio">
          <div class="dcard">
            <h3>提交</h3>
            <ul>
              <li>代码作业直接在内置环境里写与运行</li>
              <li>提交前可自测，不交一跑就错的版本</li>
              <li>截止时间与新通知在首页醒目提醒</li>
            </ul>
          </div>
          <div class="dcard">
            <h3>批改</h3>
            <ul>
              <li>代码先过 AST 安全检查，再进容器隔离运行</li>
              <li>3 秒超时保护，异常运行自动终止</li>
              <li>支持多语言代码运行与自动判分</li>
            </ul>
          </div>
          <div class="dcard">
            <h3>反馈</h3>
            <ul>
              <li>分数与评语回到作业页，随时可查</li>
              <li>课程页设有评估通道，学完能反馈</li>
              <li>学习进度与课程目录保持同步</li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <!-- 三种角色（黑场） -->
    <section class="sec dark">
      <div class="sec-in">
        <h2 class="sec-title light center">三种角色，一个平台。</h2>
        <p class="dsub">学生学、教师教、管理员审——每个人登录后只看到与自己有关的内容。</p>
        <div class="dtrio">
          <div class="dcard on-black">
            <h3>学生</h3>
            <ul>
              <li>登录直达学习首页，接着上次进度学</li>
              <li>视频、讲义、作业、考试通知一处齐全</li>
              <li>小艾答疑只引用已购课程内容</li>
            </ul>
          </div>
          <div class="dcard on-black">
            <h3>教师</h3>
            <ul>
              <li>后台只显示自己名下的课程</li>
              <li>章节、视频、讲义与作业自主维护</li>
              <li>教师身份在线申请，管理员审核开通</li>
            </ul>
          </div>
          <div class="dcard on-black">
            <h3>管理员</h3>
            <ul>
              <li>教师申请审核与账号管理</li>
              <li>课程与平台内容总览</li>
              <li>付费内容权限由系统按购买状态下发</li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <!-- 实习就业 -->
    <section class="sec">
      <div class="sec-in center">
        <h2 class="sec-title">学的，最后要落在工作上。</h2>
        <p class="sec-copy center">岗位实时同步海外远程职位，简历投递全程在平台内跟踪——从第一行代码，到第一份 offer。</p>
        <button class="btn-blue" @click="go('/jobs')">看看在招岗位</button>
      </div>
    </section>

    <!-- 收尾 CTA + 页脚 -->
    <section class="sec band-bg cta-band">
      <div class="sec-in center">
        <h2 class="sec-title">现在，就开始。</h2>
        <button class="btn-blue big" @click="go('/login')">免费注册</button>
      </div>
    </section>
    <footer class="s-footer">
      <p>智课方舟 Edu AI Platform · 精品课程 × AI 伴学 × 编程工坊 × 实习就业</p>
      <p class="f-dim">《基于 Python 的 AI 实践》课程项目 · © 2026 智课方舟</p>
    </footer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { courseApi } from '../api'
import { coverFor } from '../utils/covers'

const router = useRouter()
const courses = ref([])
// 课程区筛选：全部 / 免费课 / 付费课（按 is_free 过滤真实数据）
const filter = ref('all')
const filtered = computed(() => courses.value.filter((c) =>
  filter.value === 'all' ? true : filter.value === 'free' ? c.is_free : !c.is_free))
// 折叠：默认只展示前 4 门，点按钮展开全部；切换筛选时回到折叠态
const expanded = ref(false)
watch(filter, () => { expanded.value = false })
const shown = computed(() => (expanded.value ? filtered.value : filtered.value.slice(0, 4)))

// 示意窗里无封面图课程的渐变兜底（按课程 id 轮换蓝系三色）
const GRADS = ['linear-gradient(120deg,#0071e3,#0090ff 55%,#64d2ff)', 'linear-gradient(120deg,#0a84ff,#30b0c7 60%,#64d2ff)', 'linear-gradient(120deg,#0040dd,#0071e3 55%,#42a5f5)']
function gradFor(id) { return GRADS[(Number(id) || 0) % GRADS.length] }

function go(path) { router.push(path) }
function scrollTop() { window.scrollTo({ top: 0, behavior: 'smooth' }) }
function scrollTo(id) { document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }) }

// 课程展示用公开接口的真实数据（按评分排序、拉全量以便免费/付费筛选）；接口不可用时区块留空不报错
onMounted(async () => {
  try {
    const res = await courseApi.list({ sort_by: 'rating', page: 1, size: 100 })
    courses.value = res.items || []
  } catch { courses.value = [] }
})
</script>

<style scoped>
.site { background: #fff; color: #1d1d1f; font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', 'PingFang SC', 'Helvetica Neue', 'Microsoft YaHei', sans-serif; }
a { cursor: pointer; }

/* 官网导航 */
.s-nav { position: sticky; top: 0; z-index: 200; background: rgba(251, 251, 253, 0.8); backdrop-filter: saturate(180%) blur(20px); -webkit-backdrop-filter: saturate(180%) blur(20px); border-bottom: 1px solid #d2d2d7; }
.s-nav-in { max-width: 1080px; margin: 0 auto; padding: 0 20px; height: 52px; display: flex; align-items: center; gap: 26px; }
.s-brand { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; cursor: pointer; flex: none; }
.s-badge { width: 26px; height: 26px; border-radius: 7px; background: #0071e3; color: #fff; display: inline-flex; align-items: center; justify-content: center; }
.s-links { display: flex; gap: 22px; flex: 1; }
.s-links a { font-size: 13.5px; color: #333336; }
.s-links a:hover { color: #0071e3; }
.s-actions { display: flex; align-items: center; gap: 16px; flex: none; }
.s-login { font-size: 13.5px; color: #333336; }
.s-login:hover { color: #0071e3; }
.s-cta { background: #0071e3; color: #fff; border: none; border-radius: 999px; padding: 6px 14px; font-size: 13.5px; cursor: pointer; }
.s-cta:hover { background: #0077ed; }

/* 主视觉 */
.hero { text-align: center; padding: 84px 20px 0; max-width: 1080px; margin: 0 auto; }
.eyebrow { color: #0071e3; font-weight: 600; font-size: 15px; margin: 0 0 14px; }
.hero-title { font-size: clamp(40px, 6.4vw, 68px); font-weight: 700; letter-spacing: -0.028em; line-height: 1.06; margin: 0 0 20px; }
.hero-sub { font-size: clamp(16px, 2vw, 19.5px); color: #6e6e73; line-height: 1.55; max-width: 660px; margin: 0 auto 30px; }
.hero-ctas { display: flex; gap: 22px; justify-content: center; align-items: center; margin-bottom: 56px; }
.btn-blue { background: #0071e3; color: #fff; border: none; border-radius: 999px; padding: 12px 26px; font-size: 15.5px; font-weight: 500; cursor: pointer; }
.btn-blue:hover { background: #0077ed; }
.btn-blue.big { padding: 14px 34px; font-size: 17px; }
.link-more { color: #0066cc; font-size: 15.5px; }
.link-more:hover { text-decoration: underline; }
.chev { font-weight: 600; }

/* 界面示意窗 */
.mock-window { border: 1px solid #e3e3e6; border-bottom: none; border-radius: 20px 20px 0 0; overflow: hidden; box-shadow: 0 24px 60px rgba(0, 0, 0, 0.10); text-align: left; }
.mock-bar { position: relative; display: flex; align-items: center; gap: 7px; background: #f5f5f7; padding: 11px 14px; border-bottom: 1px solid #e3e3e6; }
.dot { width: 11px; height: 11px; border-radius: 999px; display: inline-block; }
.dot.r { background: #ff5f57; } .dot.y { background: #febc2e; } .dot.g { background: #28c840; }
.mock-url { position: absolute; left: 50%; transform: translateX(-50%); background: #fff; border: 1px solid #e3e3e6; border-radius: 999px; padding: 3px 16px; font-size: 12.5px; color: #86868b; white-space: nowrap; }
.mock-body { padding: 22px; background: #fff; }
.mock-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; margin-bottom: 16px; }
.mock-h-title { margin: 0 0 3px; font-size: 16.5px; font-weight: 700; letter-spacing: -0.01em; }
.mock-h-sub { margin: 0; font-size: 12.5px; color: #86868b; }
.mock-online { flex: none; background: rgba(0, 113, 227, 0.1); color: #0071e3; font-size: 12px; font-weight: 600; border-radius: 999px; padding: 4px 11px; }
.mock-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
.mock-card { border: 1px solid #e3e3e6; border-radius: 16px; padding: 12px; }
.mock-cover-wrap { position: relative; border-radius: 12px; overflow: hidden; height: 92px; margin-bottom: 10px; }
.mock-cover-img { width: 100%; height: 100%; object-fit: cover; display: block; }
.mock-cover { height: 100%; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 26px; font-weight: 700; letter-spacing: 2px; }
.mock-price { position: absolute; left: 8px; top: 8px; background: rgba(255, 255, 255, 0.88); color: #1d1d1f; font-size: 11.5px; font-weight: 600; padding: 3px 9px; border-radius: 999px; }
.mock-c-title { margin: 0 0 3px; font-size: 14.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mock-c-meta { margin: 0; font-size: 12px; color: #86868b; }
.mock-cover { height: 92px; border-radius: 12px; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 26px; font-weight: 700; letter-spacing: 2px; margin-bottom: 12px; }
.mock-line { height: 9px; border-radius: 5px; background: #e8e8ed; margin-bottom: 8px; }
.mock-line.w70 { width: 70%; } .mock-line.w45 { width: 45%; }
.mock-pill { display: inline-block; margin-top: 4px; background: #0071e3; color: #fff; font-size: 12px; padding: 5px 12px; border-radius: 999px; }

/* 数据带与区块 */
.band { background: #f5f5f7; padding: 44px 20px; }
.stats { max-width: 1080px; margin: 0 auto; display: flex; justify-content: space-between; gap: 24px; flex-wrap: wrap; }
.stat { display: flex; flex-direction: column; align-items: center; flex: 1; min-width: 120px; }
.s-num { font-size: 44px; font-weight: 700; letter-spacing: -0.02em; line-height: 1.1; }
.s-label { color: #6e6e73; font-size: 14px; margin-top: 4px; }
.sec { padding: 96px 20px; }
.sec-in { max-width: 1080px; margin: 0 auto; }
.sec-in.center, .center { text-align: center; }
.band-bg { background: #f5f5f7; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 56px; align-items: center; }
.sec-title { font-size: clamp(30px, 4.4vw, 46px); font-weight: 700; letter-spacing: -0.024em; line-height: 1.12; margin: 0 0 18px; }
.sec-copy { font-size: 17px; color: #6e6e73; line-height: 1.6; margin: 0 0 20px; }
.sec-copy.center { max-width: 620px; margin-left: auto; margin-right: auto; }

/* 小艾对话示意 */
.chat-mock { background: #f5f5f7; border-radius: 22px; padding: 22px; display: flex; flex-direction: column; gap: 10px; }
.bubble { max-width: 85%; padding: 11px 15px; border-radius: 18px; font-size: 14.5px; line-height: 1.55; }
.bubble.me { background: #0071e3; color: #fff; align-self: flex-end; border-bottom-right-radius: 5px; }
.bubble.ai { background: #fff; color: #1d1d1f; align-self: flex-start; border-bottom-left-radius: 5px; }
.chip-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
.chip { border: 1px solid #d2d2d7; background: #fff; color: #0071e3; border-radius: 999px; padding: 4px 11px; font-size: 12.5px; }

/* 课程区（选定稿样式）：白底大标题、黑胶囊筛选、浅灰大卡 */
.oc-sec { background: #fff; }
.oc-title { margin: 0 0 14px; text-align: center; font-size: 40px; font-weight: 800; letter-spacing: -0.01em; color: #1d1d1f; }
.oc-sub { margin: 0 auto 26px; text-align: center; color: #6e6e73; font-size: 17px; line-height: 1.6; }
.oc-pills { display: flex; justify-content: center; gap: 10px; margin-bottom: 30px; }
.oc-pill { border: 1px solid #d2d2d7; background: #fff; color: #1d1d1f; border-radius: 999px; padding: 9px 26px; font-size: 15.5px; cursor: pointer; transition: all 0.18s ease; }
.oc-pill.on { background: #1d1d1f; border-color: #1d1d1f; color: #fff; }
.oc-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 18px; text-align: left; }
.oc-card { background: #f5f5f7; border-radius: 24px; padding: 26px 28px 20px; cursor: pointer; transition: transform 0.22s ease; }
.oc-card:hover { transform: translateY(-4px); }
.oc-eye { margin: 0 0 8px; color: #0071e3; font-size: 14px; font-weight: 700; }
.oc-name { margin: 0 0 10px; font-size: 25px; font-weight: 800; letter-spacing: -0.01em; color: #1d1d1f; }
.oc-desc { margin: 0 0 14px; color: #6e6e73; font-size: 15px; line-height: 1.65; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.oc-price { margin: 0 0 14px; font-size: 17px; font-weight: 700; color: #1d1d1f; }
.oc-price.free { color: #0b8a3e; }
.oc-meta { display: flex; gap: 22px; flex-wrap: wrap; border-top: 1px solid #e3e3e6; padding-top: 13px; color: #6e6e73; font-size: 14px; }
.oc-note { margin: 26px 0 0; color: #86868b; font-size: 13.5px; line-height: 1.7; text-align: left; }
.oc-fold-row { text-align: center; margin: 26px 0 0; }
.oc-fold { background: #fff; border: 1px solid #d2d2d7; color: #0066cc; border-radius: 999px; padding: 10px 24px; font-size: 15px; cursor: pointer; transition: all 0.18s ease; }
.oc-fold:hover { border-color: #0066cc; }
.oc-chev { display: inline-block; transform: rotate(90deg); transition: transform 0.25s ease; font-weight: 700; }
.oc-chev.up { transform: rotate(-90deg); }
@media (max-width: 760px) { .oc-grid { grid-template-columns: 1fr; } .oc-title { font-size: 32px; } }

/* 黑场：编程工坊 */
.dark { background: #000; }
.sec-title.light { color: #f5f5f7; }
.sec-copy.light-dim { color: #a1a1a6; max-width: 680px; }
.code-window { background: #1d1d1f; border-radius: 18px; overflow: hidden; margin-top: 30px; }
.dark-bar { background: #2d2d2f; border-bottom: 1px solid #3a3a3c; }
.mock-url.dim { color: #a1a1a6; }
.code { margin: 0; padding: 22px 24px 6px; color: #f5f5f7; font-family: 'SF Mono', Menlo, Consolas, monospace; font-size: 14px; line-height: 1.65; overflow-x: auto; }
.ck { color: #ff7ab6; } .cf { color: #82aaff; }
.code-out { margin: 0; padding: 10px 24px 20px; color: #30d158; font-family: 'SF Mono', Menlo, Consolas, monospace; font-size: 13.5px; }
.dark-points { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 20px; }
.dark-points span { border: 1px solid #3a3a3c; color: #f5f5f7; border-radius: 999px; padding: 6px 14px; font-size: 13.5px; }

/* 三卡 */
.trio { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 36px; text-align: left; }
.trio-card { background: #fff; border-radius: 20px; padding: 26px; }
.trio-card h3 { margin: 0 0 10px; font-size: 20px; font-weight: 700; letter-spacing: -0.01em; }
.trio-card p { margin: 0; color: #6e6e73; font-size: 14.5px; line-height: 1.65; }

/* 深色清单三卡（作业批改 / 三种角色） */
.band-charcoal { background: #161617; }
.dsub { color: #a1a1a6; font-size: 17px; line-height: 1.6; text-align: center; max-width: 720px; margin: 0 auto; }
.dtrio { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 44px; text-align: left; }
.dcard { background: #232326; border-radius: 20px; padding: 28px 26px 14px; }
.dcard.on-black { background: #161617; }
.dcard h3 { margin: 0 0 8px; font-size: 21px; font-weight: 700; letter-spacing: -0.01em; color: #f5f5f7; }
.dcard ul { list-style: none; margin: 0; padding: 0; }
.dcard li { position: relative; color: #d6d6da; font-size: 14.5px; line-height: 1.55; padding: 11px 0 11px 18px; border-bottom: 1px solid rgba(255, 255, 255, 0.09); }
.dcard li:last-child { border-bottom: none; }
.dcard li::before { content: ''; position: absolute; left: 0; top: 19px; width: 6px; height: 6px; border-radius: 999px; background: #2997ff; }

.cta-band { padding: 80px 20px; }
.s-footer { background: #f5f5f7; border-top: 1px solid #d2d2d7; padding: 26px 20px 34px; text-align: center; }
.s-footer p { margin: 0 0 6px; font-size: 12.5px; color: #6e6e73; }
.s-footer .f-dim { color: #86868b; }

@media (max-width: 860px) {
  .s-links { display: none; }
  .hero { padding-top: 56px; }
  .mock-grid { grid-template-columns: 1fr; }
  .mock-card:nth-child(n+2) { display: none; }
  .mock-head { flex-direction: column; }
  .two-col { grid-template-columns: 1fr; gap: 30px; }
  .trio { grid-template-columns: 1fr; }
  .dtrio { grid-template-columns: 1fr; }
  .sec { padding: 64px 16px; }
}
</style>
