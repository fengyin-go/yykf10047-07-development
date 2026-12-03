import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import SchemeSwitchView from '@/views/SchemeSwitchView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/scheme-switch', name: 'scheme-switch', component: SchemeSwitchView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
