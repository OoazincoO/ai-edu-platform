// 文件用途：实训页专用的两个渲染小组件——三件套上传控件（UploadField）与 AI 检测意见展示（FeedbackView），用渲染函数实现以便单文件导出
import { defineComponent, h } from 'vue'
import { ElAlert, ElButton, ElInput, ElTag, ElUpload } from 'element-plus'

// 上传控件：按钮上传 + 地址输入框并排，上传成功把后端返回地址回填到 v-model
export const UploadField = defineComponent({
  props: { modelValue: String, accept: String, tip: String },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    const headers = { Authorization: `Bearer ${localStorage.getItem('edu_token') || ''}` }
    return () => h('div', { style: 'display:flex;gap:10px;align-items:center;width:100%' }, [
      h(ElUpload, {
        action: '/api/uploads/practice', headers, name: 'file', 'show-file-list': false,
        accept: props.accept,
        'on-success': (res) => { if (res?.url) emit('update:modelValue', res.url) }
      }, { default: () => h(ElButton, { size: 'small', type: 'primary', plain: true }, () => '上传文件') }),
      h(ElInput, {
        modelValue: props.modelValue, size: 'small', placeholder: props.tip,
        'onUpdate:modelValue': (v) => emit('update:modelValue', v),
        style: 'flex:1'
      })
    ])
  }
})

// AI 意见展示：方案（design）与实现（impl）两种结构共用，末尾固定提示意见仅供参考
export const FeedbackView = defineComponent({
  props: { feedback: Object, source: String, kind: String },
  setup(props) {
    return () => {
      const fb = props.feedback || {}
      const nodes = []
      nodes.push(h('div', { style: 'display:flex;gap:8px;margin-bottom:8px' }, [
        h(ElTag, { size: 'small', type: props.source === 'llm' ? 'success' : 'info' },
          () => (props.source === 'llm' ? 'AI 检测 · 真实大模型' : 'AI 检测 · 规则模式')),
        fb.verdict ? h(ElTag, { size: 'small', type: 'warning' }, () => fb.verdict) : null
      ]))
      if (fb.summary) nodes.push(h('p', { style: 'line-height:1.8' }, fb.summary))
      if (fb.design_file) {
        nodes.push(h('p', { style: 'color:var(--el-text-color-secondary);font-size:13px' },
          `方案文件：${fb.design_file.note || ''}`))
      }
      if (Array.isArray(fb.checks)) {
        nodes.push(h('ul', { style: 'margin:6px 0;padding-left:18px;line-height:1.9' }, fb.checks.map((c) =>
          h('li', {}, [
            h(ElTag, { size: 'small', type: c.ok ? 'success' : 'danger' }, () => (c.ok ? '已包含' : '待增修')),
            h('span', {}, ` ${c.item}${c.tip ? '：' + c.tip : ''}`)
          ]))))
      }
      if (fb.netlist) {
        const n = fb.netlist
        nodes.push(h('p', { style: 'color:var(--el-text-color-secondary);font-size:13px' }, n.readable
          ? `网表解析：元件 ${n.component_count} 个 · GND ${n.has_gnd ? '已检出' : '未检出'} · 电源网络 ${(n.power_nets || []).join('、') || '未检出'}`
          : `网表解析：${n.note || '无法读取'}`))
      }
      if (fb.consistency) {
        const c = fb.consistency
        nodes.push(h('p', { style: 'color:var(--el-text-color-secondary);font-size:13px' },
          `方案器件一致性：对上 ${(c.found || []).join('、') || '无'}；未对上 ${(c.missing || []).join('、') || '无'}`))
      }
      if (fb.code_archive) {
        const a = fb.code_archive
        nodes.push(h('p', { style: 'color:var(--el-text-color-secondary);font-size:13px' }, a.parsed
          ? `程序压缩包（${a.format}）：${a.note || '已解析'}${(a.files || []).length ? '；源码文件：' + a.files.join('、') : ''}`
          : `程序压缩包（${a.format}）：${a.note || '已存档，未在线解析'}`))
      }
      if (fb.code_check) {
        const cc = fb.code_check
        nodes.push(h('p', { style: 'color:var(--el-text-color-secondary);font-size:13px' },
          `C 代码：静态检查 ${(cc.issues || []).length} 个问题 · 编译验证 ${cc.compile?.status || ''}（${cc.compile?.detail || ''}）`))
      }
      if (Array.isArray(fb.suggestions) && fb.suggestions.length) {
        nodes.push(h('div', {}, [
          h('b', {}, '增修建议：'),
          h('ul', { style: 'margin:6px 0;padding-left:18px;line-height:1.9' },
            fb.suggestions.map((s) => h('li', {}, String(s))))
        ]))
      }
      nodes.push(h(ElAlert, { type: 'info', closable: false, title: '以上意见仅供参考，是否确认无误由你自己决定。' }))
      return h('div', { style: 'margin-top:16px;border-top:1px dashed var(--el-border-color);padding-top:12px' }, nodes)
    }
  }
})
