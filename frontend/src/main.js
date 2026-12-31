import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as Icons from '@element-plus/icons-vue'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'
import { t } from './i18n'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: () => import('./views/Projects.vue') },
    { path: '/library', component: () => import('./views/Library.vue') },
    { path: '/project/:id', component: () => import('./views/Workbench.vue'), props: true },
    { path: '/glossary', component: () => import('./views/Glossary.vue') },
    { path: '/settings', component: () => import('./views/Settings.vue') },
    { path: '/help', component: () => import('./views/Help.vue') },
  ],
})

const app = createApp(App)
app.config.globalProperties.$t = t
for (const [name, comp] of Object.entries(Icons)) {
  app.component(name, comp)
}
app.use(router).use(ElementPlus, { locale: zhCn }).mount('#app')
