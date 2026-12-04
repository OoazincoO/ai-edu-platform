<!-- 页面用途：应用根组件，仅承载路由出口，并定义全站通用与移动端适配的全局样式 -->
<template>
  <!-- 路由出口：根据当前路由渲染对应页面或主布局 -->
  <router-view />
</template>

<style>
/* 全站主题（2026-12-04 美化）：靛蓝主色系 + 统一圆角/阴影，Element Plus 组件随变量整体换色 */
:root {
  --el-color-primary: #4f46e5;
  --el-color-primary-light-3: #7a74f0;
  --el-color-primary-light-5: #a5a1f7;
  --el-color-primary-light-7: #c7c4fb;
  --el-color-primary-light-8: #dbd9fd;
  --el-color-primary-light-9: #efeefe;
  --el-color-primary-dark-2: #3d36b8;
  --el-border-radius-base: 10px;
  --app-grad: linear-gradient(135deg, #4f46e5 0%, #06b6d4 100%);
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  font-family: -apple-system, 'Segoe UI', 'Microsoft YaHei', sans-serif;
  color: #303133;
  background:
    radial-gradient(900px 480px at 85% -10%, rgba(79, 70, 229, 0.07), transparent 60%),
    radial-gradient(700px 420px at -10% 0%, rgba(6, 182, 212, 0.06), transparent 55%),
    #f5f6fa;
  background-attachment: fixed;
}
::selection { background: rgba(79, 70, 229, 0.22); }
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-thumb { background: #c9cde0; border-radius: 8px; border: 2px solid #f5f6fa; }
::-webkit-scrollbar-track { background: transparent; }
.page { padding: 20px; max-width: 1200px; margin: 0 auto; width: 100%; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
/* 卡片统一质感：大圆角、浅边、柔和阴影 */
.el-card { border-radius: 14px; border-color: #e8eaf3; box-shadow: 0 1px 3px rgba(31, 38, 135, 0.05); }
.el-card.is-hover-shadow:hover { box-shadow: 0 14px 30px rgba(31, 38, 135, 0.13); }
.el-button { font-weight: 500; }
.el-button--primary { box-shadow: 0 4px 12px rgba(79, 70, 229, 0.25); }
.el-tag { border-radius: 999px; }
.el-dialog { border-radius: 16px; }
.el-pagination.is-background .el-pager li.is-active { background: linear-gradient(135deg, #4f46e5, #6366f1); }
@media (max-width: 640px) {
  .page { padding: 10px; }
  .card-grid { grid-template-columns: 1fr; }
  /* 移动端细化（阶段 E，375px 基准）：
     - 图表容器：宽度跟随容器、高度收敛
     - 弹窗/表单：宽度收敛到视口内 */
  .el-select, .el-input, .el-textarea { max-width: 100%; }
  .el-dialog { width: min(92vw, 560px) !important; }
  .el-form-item { margin-bottom: 14px; }
  .el-pagination { flex-wrap: wrap; justify-content: center; }
  img, video, canvas { max-width: 100%; }
  /* 表格小屏适配（审计#31）：此前只适配了导航，Admin/MyLearning 的宽表格在手机上
     被压到字都挤在一起。现在让表格保持可读的最小宽度，由卡片/页签容器横向滚动
     承接溢出——滑动看全列，而不是挤压列宽。 */
  .el-card__body, .el-tab-pane { overflow-x: auto; -webkit-overflow-scrolling: touch; }
  .el-table { min-width: 600px; font-size: 13px; }
  .el-table .cell { padding-left: 6px; padding-right: 6px; }
}
.chart, .echarts { width: 100%; max-width: 100%; }
</style>
