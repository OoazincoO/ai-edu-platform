// 文件用途：按业务模块汇总全站后端接口调用，页面只调用这里的方法，不直接拼接接口地址
import http from './http'

// 认证与个人资料接口：注册、登录、当前用户、资料与密码维护
export const authApi = {
  register: (data) => http.post('/auth/register', data),
  login: (username, password) => http.post('/auth/login', { username, password }),
  refresh: () => http.post('/auth/refresh'),
  me: () => http.get('/auth/me'),
  updateProfile: (data) => http.put('/auth/profile', data),
  changePassword: (data) => http.put('/auth/password', data),
  applyTeacher: (reason) => http.post('/auth/teacher-application', { reason }),
  requestPasswordReset: (data) => http.post('/auth/password-reset/request', data),
  confirmPasswordReset: (data) => http.post('/auth/password-reset/confirm', data)
}

// 课程接口：课程列表与筛选、详情、增删改、收藏、开始学习、订单支付、进度、评论及我的课程数据
export const courseApi = {
  list: (params) => http.get('/courses', { params }),
  filters: () => http.get('/courses/filters'),
  detail: (id) => http.get(`/courses/${id}`),
  create: (data) => http.post('/courses', data),
  update: (id, data) => http.put(`/courses/${id}`, data),
  remove: (id) => http.delete(`/courses/${id}`),
  toggleFavorite: (id) => http.post(`/courses/${id}/favorite`),
  start: (id) => http.post(`/courses/${id}/start`),
  payOrder: (orderId) => http.post(`/courses/orders/${orderId}/pay`),
  updateProgress: (id, data) => http.put(`/courses/${id}/progress`, data),
  completeChapter: (id, chapterId) => http.post(`/courses/${id}/chapters/${chapterId}/complete`),
  comment: (id, data) => http.post(`/courses/${id}/comments`, data),
  learners: (id) => http.get(`/courses/${id}/learners`),
  broadcast: (id, data) => http.post(`/courses/${id}/broadcast`, data),
  broadcasts: (id) => http.get(`/courses/${id}/broadcasts`),
  myLearning: () => http.get('/courses/my/learning'),
  myOrders: () => http.get('/courses/my/orders'),
  myFavorites: () => http.get('/courses/my/favorites')
}

// 职位接口：职位列表与分类、详情、增删改、收藏、投递申请及我的申请与收藏
export const jobApi = {
  list: (params) => http.get('/jobs', { params }),
  categories: () => http.get('/jobs/categories'),
  detail: (id) => http.get(`/jobs/${id}`),
  create: (data) => http.post('/jobs', data),
  update: (id, data) => http.put(`/jobs/${id}`, data),
  remove: (id) => http.delete(`/jobs/${id}`),
  toggleFavorite: (id) => http.post(`/jobs/${id}/favorite`),
  apply: (id, data) => http.post(`/jobs/${id}/apply`, data),
  updateResume: (appId, data) => http.put(`/jobs/applications/${appId}/resume`, data),
  myApplications: () => http.get('/jobs/my/applications'),
  myFavorites: () => http.get('/jobs/my/favorites')
}

// AI 助手接口：智能答疑与会话、学习路径、作业批改、学习报告，以及数字人面试的开始、作答、报告与历史
// AI_TIMEOUT（审计#16）：AI 接口单独放宽到 120 秒——真模型慢响应时全局 30 秒会先掐断，
// 而后端其实已调用成功（答疑还会落库，重发即重复）；后端 LLM 超时 60 秒小于此值
const AI_TIMEOUT = 120000
export const aiApi = {
  mode: () => http.get('/ai/mode'),
  runCode: (code, language) => http.post('/ai/run-code', { code, language }, { timeout: AI_TIMEOUT }),
  codeEdit: (data) => http.post('/ai/code-edit', data, { timeout: AI_TIMEOUT }),
  snippets: () => http.get('/ai/snippets'),
  createSnippet: (data) => http.post('/ai/snippets', data),
  updateSnippet: (id, data) => http.put(`/ai/snippets/${id}`, data),
  deleteSnippet: (id) => http.delete(`/ai/snippets/${id}`),
  qa: (data) => http.post('/ai/qa', data, { timeout: AI_TIMEOUT }),
  qaSessions: () => http.get('/ai/qa/sessions'),
  qaSessionDetail: (sessionId) => http.get(`/ai/qa/sessions/${sessionId}`),
  learningPath: (data) => http.post('/ai/learning-path', data, { timeout: AI_TIMEOUT }),
  report: (period) => http.get('/ai/report', { params: { period }, timeout: AI_TIMEOUT }),
  interviewStart: (data) => http.post('/ai/interview/start', data, { timeout: AI_TIMEOUT }),
  interviewAnswer: (data) => http.post('/ai/interview/answer', data, { timeout: AI_TIMEOUT }),
  interviewState: (sessionId) => http.get(`/ai/interview/${sessionId}/state`),
  interviewReport: (sessionId) => http.get(`/ai/interview/${sessionId}/report`),
  interviewHistory: () => http.get('/ai/interview/history'),
  topology: (courseId) => http.get(`/ai/topology/${courseId}`, { timeout: AI_TIMEOUT })
}

// 通知接口：通知列表、手动扫描生成提醒、单条已读与全部已读
export const notificationApi = {
  list: (params) => http.get('/notifications', { params }),
  generate: () => http.post('/notifications/generate'),
  read: (id) => http.put(`/notifications/${id}/read`),
  readAll: () => http.put('/notifications/read-all')
}

// 学习社区接口：帖子列表、发帖、帖子详情、回复与删帖
export const communityApi = {
  listPosts: (params) => http.get('/community/posts', { params }),
  createPost: (data) => http.post('/community/posts', data),
  detail: (id) => http.get(`/community/posts/${id}`),
  reply: (id, content) => http.post(`/community/posts/${id}/reply`, { content }),
  like: (id) => http.post(`/community/posts/${id}/like`),
  edit: (id, data) => http.put(`/community/posts/${id}`, data),
  remove: (id) => http.delete(`/community/posts/${id}`)
}

// 后台管理接口：讲师与用户管理、重置密码、课程与职位上下架、订单状态与职位申请审核
// 作业及考试模块接口（独立模块）：作业布置/提交/批改（含 AI 批改建议）、考试组卷/作答/成绩、课程知识评估
export const teachingApi = {
  listAssignments: (params) => http.get('/teaching/assignments', { params }),
  createAssignment: (data) => http.post('/teaching/assignments', data),
  updateAssignment: (id, data) => http.put(`/teaching/assignments/${id}`, data),
  removeAssignment: (id) => http.delete(`/teaching/assignments/${id}`),
  assignmentDetail: (id) => http.get(`/teaching/assignments/${id}`),
  submitAssignment: (id, data) => http.post(`/teaching/assignments/${id}/submit`, data),
  listSubmissions: (id) => http.get(`/teaching/assignments/${id}/submissions`),
  gradeSubmission: (sid, data) => http.post(`/teaching/submissions/${sid}/grade`, data),
  aiGradeSubmission: (sid) => http.post(`/teaching/submissions/${sid}/ai-grade`, {}, { timeout: AI_TIMEOUT }),
  listExams: (params) => http.get('/teaching/exams', { params }),
  createExam: (data) => http.post('/teaching/exams', data),
  updateExam: (id, data) => http.put(`/teaching/exams/${id}`, data),
  removeExam: (id) => http.delete(`/teaching/exams/${id}`),
  examDetail: (id) => http.get(`/teaching/exams/${id}`),
  submitExam: (id, data) => http.post(`/teaching/exams/${id}/submit`, data),
  myResult: (id) => http.get(`/teaching/exams/${id}/my-result`),
  listAttempts: (id) => http.get(`/teaching/exams/${id}/attempts`),
  generateAssessment: (courseId) => http.post(`/teaching/courses/${courseId}/assessment`, {}, { timeout: AI_TIMEOUT }),
  getAssessment: (courseId) => http.get(`/teaching/courses/${courseId}/assessment`, { silent: true }),
  myTodos: () => http.get('/teaching/my-todos'),
  myWrongQuestions: () => http.get('/teaching/my-wrong-questions'),
  teacherTodos: () => http.get('/teaching/teacher-todos'),
  todoState: (data) => http.post('/teaching/teacher-todos/state', data)
}

// 实训课接口：项目列表与管理、选项目、四阶段提交与 AI 检测（检测走 AI 超时）、老师查看与评分
export const practiceApi = {
  listProjects: (courseId) => http.get(`/courses/${courseId}/practice/projects`),
  createProject: (courseId, data) => http.post(`/courses/${courseId}/practice/projects`, data),
  updateProject: (pid, data) => http.put(`/practice/projects/${pid}`, data),
  removeProject: (pid) => http.delete(`/practice/projects/${pid}`),
  selectProject: (pid) => http.post(`/practice/projects/${pid}/select`),
  myRecord: (courseId) => http.get(`/practice/my/${courseId}`),
  submitDesign: (rid, design_text, design_file_url) => http.post(`/practice/records/${rid}/design`, { design_text, design_file_url: design_file_url || null }),
  reviewDesign: (rid) => http.post(`/practice/records/${rid}/design/review`, {}, { timeout: AI_TIMEOUT }),
  confirmDesign: (rid) => http.post(`/practice/records/${rid}/design/confirm`),
  submitImplement: (rid, data) => http.post(`/practice/records/${rid}/implement`, data),
  reviewImplement: (rid) => http.post(`/practice/records/${rid}/implement/review`, {}, { timeout: AI_TIMEOUT }),
  confirmImplement: (rid) => http.post(`/practice/records/${rid}/implement/confirm`),
  submitFinal: (rid, data) => http.post(`/practice/records/${rid}/final`, data),
  rollback: (rid) => http.post(`/practice/records/${rid}/rollback`),
  courseRecords: (courseId) => http.get(`/practice/courses/${courseId}/records`),
  scoreRecord: (rid, data) => http.post(`/practice/records/${rid}/score`, data),
  // 项目更换申请：选定即锁定，更换须学生提交申请、老师审批（学生看自己的，老师看本课的）
  createChangeRequest: (rid, data) => http.post(`/practice/records/${rid}/change-requests`, data),
  listChangeRequests: (status) => http.get('/practice/change-requests', { params: status ? { status } : {} }),
  reviewChangeRequest: (qid, data) => http.post(`/practice/change-requests/${qid}/review`, data)
}

// 课程兑换码接口：老师生成/查看/停用当前码与兑换名单；学生凭码兑换报名
export const redeemApi = {
  generate: (courseId, data) => http.post(`/courses/${courseId}/redeem-code`, data),
  current: (courseId) => http.get(`/courses/${courseId}/redeem-code`),
  disable: (courseId) => http.post(`/courses/${courseId}/redeem-code/disable`),
  redeem: (code) => http.post('/courses/redeem', { code })
}

export const adminApi = {
  listTeachers: () => http.get('/admin/teachers'),
  createTeacher: (data) => http.post('/admin/teachers', data),
  updateTeacher: (id, data) => http.put(`/admin/teachers/${id}`, data),
  removeTeacher: (id) => http.delete(`/admin/teachers/${id}`),
  listUsers: (params) => http.get('/admin/users', { params }),
  updateUser: (id, data) => http.put(`/admin/users/${id}`, data),
  resetPassword: (id, new_password) => http.post(`/admin/users/${id}/reset-password`, { new_password }),
  shelfCourse: (id, status) => http.put(`/admin/courses/${id}/shelf`, { status }),
  listOrders: (params) => http.get('/admin/orders', { params }),
  updateOrder: (id, status) => http.put(`/admin/orders/${id}`, { status }),
  shelfJob: (id, status) => http.put(`/admin/jobs/${id}/shelf`, { status }),
  listApplications: (params) => http.get('/admin/applications', { params }),
  reviewApplication: (id, data) => http.put(`/admin/applications/${id}/review`, data),
  listTeacherApplications: (params) => http.get('/admin/teacher-applications', { params }),
  reviewTeacherApplication: (userId, data) => http.put(`/admin/teacher-applications/${userId}/review`, data)
}
