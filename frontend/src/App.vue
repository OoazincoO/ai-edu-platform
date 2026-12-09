<!-- 页面用途：应用根组件，仅承载路由出口，并定义全站通用与移动端适配的全局样式 -->
<template>
  <!-- 路由出口：根据当前路由渲染对应页面或主布局 -->
  <router-view />
</template>

<style>
/* 全站主题（Apple 设计语言版，2026-12-07）：SF/苹方字体栈、白与 #f5f5f7 分区、
   Apple 蓝 #0071e3、胶囊按钮、细线分隔、去阴影、大圆角 */
:root {
  --el-color-primary: #0071e3;
  --el-color-primary-light-3: #4d9fff;
  --el-color-primary-light-5: #80bdff;
  --el-color-primary-light-7: #b3d7ff;
  --el-color-primary-light-8: #cce6ff;
  --el-color-primary-light-9: #e8f3fe;
  --el-color-primary-dark-2: #005bb5;
  --el-border-radius-base: 12px;
  --el-table-header-bg-color: #f5f5f7;
  --el-text-color-primary: #1d1d1f;
  --el-text-color-regular: #333336;
  --el-text-color-secondary: #6e6e73;
  --el-text-color-placeholder: #86868b;
  --el-border-color: #d2d2d7;
  --el-border-color-light: #e3e3e6;
  --el-border-color-lighter: #ececf0;
  --app-grad: linear-gradient(135deg, #0071e3 0%, #0090ff 100%);
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', 'PingFang SC', 'Helvetica Neue', 'Microsoft YaHei', sans-serif;
  color: var(--app-text);
  background: var(--app-bg);
  -webkit-font-smoothing: antialiased;
}
::selection { background: rgba(0, 113, 227, 0.16); }
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-thumb { background: #c1c1c6; border-radius: 8px; border: 2px solid var(--app-bg); }
html.dark ::-webkit-scrollbar-thumb { background: #484a54; }
::-webkit-scrollbar-track { background: transparent; }
.page { padding: 30px 20px 60px; max-width: 1200px; margin: 0 auto; width: 100%; }
.page h1, .page h2 { letter-spacing: -0.02em; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
/* 卡片：白底、发丝线边框、无阴影、18px 圆角 */
.el-card { border-radius: 18px; border: 1px solid var(--app-border-light); box-shadow: none; }
.el-card.is-hover-shadow:hover { box-shadow: 0 10px 28px rgba(0, 0, 0, 0.07); }
/* 按钮一律胶囊形，主按钮纯 Apple 蓝无阴影 */
.el-button { font-weight: 500; border-radius: 999px; }
.el-button--primary { box-shadow: none; }
.el-tag { border-radius: 999px; }
.el-dialog { border-radius: 20px; }
.el-pagination.is-background .el-pager li.is-active { background: #0071e3; }
@media (max-width: 640px) {
  .page { padding: 10px; }
  .card-grid { grid-template-columns: 1fr; }
  .el-select, .el-input, .el-textarea { max-width: 100%; }
  .el-dialog { width: min(92vw, 560px) !important; }
  .el-form-item { margin-bottom: 14px; }
  .el-pagination { flex-wrap: wrap; justify-content: center; }
  img, video, canvas { max-width: 100%; }
  /* 表格小屏适配（审计#31）：表格保持可读最小宽度，由容器横向滚动承接溢出 */
  .el-card__body, .el-tab-pane { overflow-x: auto; -webkit-overflow-scrolling: touch; }
  .el-table { min-width: 600px; font-size: 13px; }
  .el-table .cell { padding-left: 6px; padding-right: 6px; }
}
.chart, .echarts { width: 100%; max-width: 100%; }
</style>
