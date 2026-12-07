import { aiApi } from '../api'

// 向后端查询当前真实 AI 模式（llm / rule-mock），供各 AI 页面进页面时
// 刷新顶部模式横幅；查询失败返回 null，页面保留默认提示不打扰使用
export async function fetchAiMode() {
  try {
    const r = await aiApi.mode()
    return (r && r.mode) || null
  } catch {
    return null
  }
}
