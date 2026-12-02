<!-- 页面用途：应用根组件，仅承载路由出口，并定义全站通用与移动端适配的全局样式 -->
<template>
  <!-- 路由出口：根据当前路由渲染对应页面或主布局 -->
  <router-view />
</template>

<style>
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: -apple-system, 'Segoe UI', 'Microsoft YaHei', sans-serif; background: #f5f7fa; color: #303133; }
.page { padding: 16px; max-width: 1200px; margin: 0 auto; width: 100%; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
@media (max-width: 640px) {
  .page { padding: 10px; }
  .card-grid { grid-template-columns: 1fr; }
  /* 移动端细化（阶段 E，375px 基准）：
     - 表格：Element Plus 表格在列宽超出容器时自带横向滚动，这里保证表格不撑破页面，
       并允许整页表格外层横向滚动兜底
     - 图表容器：宽度跟随容器、高度收敛
     - 弹窗/表单：宽度收敛到视口内 */
  .el-table { max-width: 100%; font-size: 13px; }
  .el-select, .el-input, .el-textarea { max-width: 100%; }
  .el-dialog { width: min(92vw, 560px) !important; }
  .el-form-item { margin-bottom: 14px; }
  .el-pagination { flex-wrap: wrap; justify-content: center; }
  img, video, canvas { max-width: 100%; }
}
.chart, .echarts { width: 100%; max-width: 100%; }
</style>
