// 工具用途：小艾伴学全局事件总线。小艾已提升到布局层全局挂载，业务页面
// （如课程详情页的「让小艾给建议」）通过 emit('ask', text) 请全局小艾打开
// 面板并提问，无需再持有组件 ref。实现为极简发布订阅，不引第三方库。

const handlers = new Set()

// 订阅事件，返回取消订阅函数
export function onCompanionAsk(fn) {
  handlers.add(fn)
  return () => handlers.delete(fn)
}

// 发布「请小艾提问」事件，text 为要替用户问出的问题
export function askCompanion(text) {
  handlers.forEach((fn) => { try { fn(text) } catch { /* 单个订阅者异常不阻断其余订阅者 */ } })
}
