<!-- 组件用途：CodeMirror 6 代码编辑器封装（轻量选型，替代原纯文本框）：
     语法高亮/行号/缩进，五种语言可切换，支持只读模式（AI 改码预览用） -->
<template>
  <div ref="host" class="cm-host"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Compartment, EditorState } from '@codemirror/state'
import { EditorView, highlightActiveLine, keymap, lineNumbers, placeholder } from '@codemirror/view'
import { defaultKeymap, indentWithTab } from '@codemirror/commands'
import { python } from '@codemirror/lang-python'
import { java } from '@codemirror/lang-java'
import { cpp } from '@codemirror/lang-cpp'
import { javascript } from '@codemirror/lang-javascript'
import { oneDark } from '@codemirror/theme-one-dark'

const props = defineProps({
  modelValue: { type: String, default: '' },
  language: { type: String, default: 'Python' },
  readonly: { type: Boolean, default: false },
  height: { type: String, default: '430px' }
})
const emit = defineEmits(['update:modelValue'])

const host = ref(null)
let view = null
const langComp = new Compartment()

// 语言到高亮扩展的映射：C 与 C++ 共用 cpp 扩展
function langExt(lang) {
  return { Python: python(), Java: java(), C: cpp(), 'C++': cpp(), JavaScript: javascript() }[lang] || python()
}

onMounted(() => {
  view = new EditorView({
    parent: host.value,
    state: EditorState.create({
      doc: props.modelValue,
      extensions: [
        lineNumbers(),
        highlightActiveLine(),
        placeholder('在这里写代码…'),
        oneDark,
        keymap.of([...defaultKeymap, indentWithTab]),
        langComp.of(langExt(props.language)),
        EditorState.readOnly.of(props.readonly),
        EditorView.updateListener.of((u) => {
          if (u.docChanged) emit('update:modelValue', u.state.doc.toString())
        }),
        EditorView.theme({
          '&': { height: props.height, fontSize: '13.5px' },
          '.cm-scroller': { overflow: 'auto', fontFamily: 'Consolas, Menlo, monospace' }
        })
      ]
    })
  })
})

// 语言切换时只换高亮，不重建编辑器（保留撤销历史与光标）
watch(() => props.language, (l) => {
  view?.dispatch({ effects: langComp.reconfigure(langExt(l)) })
})

// 外部改值（如应用 AI 修改、切换示例）时同步进编辑器；与当前内容一致则跳过，防输入回环
watch(() => props.modelValue, (v) => {
  if (view && v !== view.state.doc.toString()) {
    view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: v } })
  }
})

onBeforeUnmount(() => view?.destroy())
</script>

<style scoped>
.cm-host { border: 1px solid #d1d5db; border-radius: 10px; overflow: hidden; }
.cm-host :deep(.cm-editor) { outline: none; }
</style>
