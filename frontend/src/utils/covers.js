// 工具用途：课程封面图解析。优先用后端返回的 cover_url；为空时按课程标题匹配本地生成的封面图（public/covers/），都没有则返回空串，由页面回退到文字封面
const LOCAL_COVERS = {
  'AI工程师认证冲刺': '/covers/ai-engineer.jpg',
  '大数据分析师认证': '/covers/bigdata-analyst.jpg',
  'Kubernetes云原生部署实训': '/covers/kubernetes.jpg',
  'Spark大数据处理实训': '/covers/spark.jpg',
  '深度学习实战：图像分类': '/covers/deep-learning.jpg',
  '华为云HCIA认证备考': '/covers/huawei-hcia.jpg',
  '机器学习导论': '/covers/ml-intro.jpg',
  '数据库系统原理': '/covers/database.jpg',
  'Python编程基础': '/covers/python-basics.jpg',
  '单片机原理与应用综合设计': '/covers/mcu-practice.jpg'
}

// 返回课程应展示的封面图地址（可能为空串）
export function coverFor(course) {
  if (!course) return ''
  if (course.cover_url) return course.cover_url
  return LOCAL_COVERS[course.title] || ''
}
