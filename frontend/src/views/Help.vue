<template>
  <div class="help-page">
    <div class="page-head">
      <h2>{{ doc.title }}</h2>
      <span class="muted small">{{ doc.subtitle }}</span>
    </div>

    <!-- 目录 -->
    <el-card shadow="never" class="toc-card">
      <div class="toc">
        <el-button v-for="s in doc.sections" :key="s.id" text size="small" @click="scrollTo(s.id)">
          {{ s.nav }}
        </el-button>
      </div>
    </el-card>

    <!-- 章节：正文全部来自 i18n/help/*.js，块类型 html / steps / table / alert / faq -->
    <el-card v-for="s in doc.sections" :id="s.id" :key="s.id" shadow="never" class="sec">
      <template #header>{{ s.title }}</template>
      <template v-for="(b, i) in s.blocks" :key="i">
        <el-steps
          v-if="b.type === 'steps'"
          :active="b.steps.length"
          align-center
          finish-status="success"
          class="flow-steps"
        >
          <el-step v-for="st in b.steps" :key="st.title" :title="st.title" :description="st.desc" />
        </el-steps>
        <el-table
          v-else-if="b.type === 'table'"
          :data="b.rows"
          border
          size="small"
          :style="b.maxWidth ? { maxWidth: b.maxWidth } : undefined"
        >
          <el-table-column
            v-for="c in b.columns"
            :key="c.prop"
            :prop="c.prop"
            :label="c.label"
            :width="c.width"
            :min-width="c.minWidth"
          >
            <template #default="{ row }">
              <span v-html="row[c.prop]"></span>
            </template>
          </el-table-column>
        </el-table>
        <el-alert
          v-else-if="b.type === 'alert'"
          :type="b.alertType"
          :closable="false"
          class="sec-alert"
          :title="b.text"
        />
        <el-collapse v-else-if="b.type === 'faq'">
          <el-collapse-item v-for="f in b.items" :key="f.q" :title="f.q">
            <div v-html="f.a"></div>
          </el-collapse-item>
        </el-collapse>
        <!-- v-html 内容均为仓库内静态文本，不含任何运行时/用户数据 -->
        <div v-else class="rich" v-html="b.html"></div>
      </template>
    </el-card>
  </div>
</template>

<script setup>
import { getLocale } from '../i18n'
import zhCN from '../i18n/help/zh-CN.js'
import en from '../i18n/help/en.js'

// ja 暂无帮助手册译文，按 dict→en→zh 回退链走英文
const docs = { 'zh-CN': zhCN, en, ja: en }
const doc = docs[getLocale()] || zhCN

function scrollTo(id) {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<style scoped>
.help-page {
  max-width: 960px;
}
.toc-card {
  margin-bottom: 12px;
}
.toc {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
}
.sec {
  margin-bottom: 12px;
  scroll-margin-top: 12px;
}
/* v-html 注入的节点不带 scoped 属性，样式需用 :deep 命中 */
.sec :deep(h4) {
  margin: 16px 0 8px;
}
.sec :deep(h4:first-of-type) {
  margin-top: 4px;
}
.sec :deep(ul),
.sec :deep(.steps-list) {
  padding-left: 22px;
  line-height: 1.9;
}
.sec :deep(.kbd) {
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
  padding: 1px 6px;
  font-family: Consolas, monospace;
  white-space: nowrap;
}
/* 复刻 el-tag 外观（v-html 内无法用组件） */
.sec :deep(.tag) {
  display: inline-block;
  padding: 0 7px;
  font-size: 12px;
  line-height: 22px;
  border-radius: 4px;
  border: 1px solid var(--el-color-primary-light-8);
  background-color: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  white-space: nowrap;
}
.sec :deep(.tag.warning) {
  border-color: var(--el-color-warning-light-8);
  background-color: var(--el-color-warning-light-9);
  color: var(--el-color-warning);
}
.sec :deep(.tag.success) {
  border-color: var(--el-color-success-light-8);
  background-color: var(--el-color-success-light-9);
  color: var(--el-color-success);
}
.sec :deep(.tag.info) {
  border-color: var(--el-color-info-light-8);
  background-color: var(--el-color-info-light-9);
  color: var(--el-color-info);
}
.flow-steps {
  margin-top: 8px;
}
.sec-alert {
  margin-top: 8px;
}
</style>
