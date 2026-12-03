<template>
  <section class="page ss-page" data-testid="scheme-switch-page">
    <header class="page-head">
      <div>
        <h2>方案换版启用</h2>
        <p class="page-desc">
          P4 项目方案 V2→V3/V4 换版切换、项目启用回执、版本化登记表与实际缺件核对；
          每次办理只绑定一个可执行版本，历史回执永久按原版本核对。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" type="button" :disabled="loading" data-testid="ss-reload" @click="reload">
          {{ loading ? '刷新中…' : '刷新方案清单' }}
        </button>
      </div>
    </header>

    <div v-if="error" class="error-banner" data-testid="ss-error">{{ error }}</div>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">实验项目</span>
        <strong class="stat-value">{{ listing?.project.project_code ?? 'P4' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">当前有效版本</span>
        <strong class="stat-value" data-testid="ss-active-version">{{ listing?.active_version ?? '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">获批版本</span>
        <strong class="stat-value">{{ listing?.schemes.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">回执台账</span>
        <strong class="stat-value">{{ listing?.receipts.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">下一笔办理</span>
        <strong class="stat-value">第 {{ listing?.next_handling_no ?? 1 }} 笔</strong>
      </article>
    </div>

    <!-- 项目方案清单（启用状态同步） -->
    <section class="panel" data-testid="ss-scheme-list">
      <h3>实验项目 P4 的方案清单（启用状态已同步）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>方案版本</th>
              <th>启用状态</th>
              <th>批准依据</th>
              <th>必备附件</th>
              <th>启用回执</th>
              <th>起始办理</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in listing?.schemes ?? []" :key="s.version" :data-version="s.version">
              <td>
                <strong>{{ s.version }}</strong>
                <div class="sub">{{ s.title }}</div>
              </td>
              <td><span class="badge" :class="badgeClass(s.status)">{{ s.status }}</span></td>
              <td class="basis-cell">
                <div class="mono">{{ s.approval_no }}</div>
                <div class="sub">{{ s.approval_date }} · {{ s.approver }}</div>
                <button class="link" type="button" @click="showBasis(s)">查看批准依据</button>
              </td>
              <td>
                <span v-for="a in s.required_attachments" :key="a.code ?? a.name" class="tag" :class="{ 'tag-new': Boolean(a.added_in) }">
                  {{ a.name }}<em v-if="a.added_in" class="new-mark">（{{ a.added_in }}新增）</em>
                </span>
              </td>
              <td>
                <button v-if="s.enablement_receipt_no" class="link" type="button" @click="openReceipt(s.enablement_receipt_no ?? '')">
                  {{ s.enablement_receipt_no }}
                </button>
                <span v-else class="muted">未启用</span>
              </td>
              <td>第 {{ s.effective_from_handling ?? '—' }} 笔起</td>
              <td>
                <button class="btn small primary" type="button" :data-testid="`switch-${s.version}`" @click="doSwitch(s.version, false)">
                  提交{{ s.version }}切换
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="two-col">
      <!-- 换版切换请求 -->
      <section class="panel" data-testid="ss-switch-panel">
        <h3>换版切换 / 启用请求（同请求只留一笔回执）</h3>
        <p class="hint">
          V3、V4 是两个不同的获批版本，各自另需一种新附件。请求键固定，重复提交或「抢到回执后丢失响应」再重提，
          都只会命中同一笔有效回执。
        </p>
        <div v-for="v in ['V3', 'V4']" :key="v" class="switch-card" :data-switch="v">
          <div class="switch-head">
            <strong>{{ v }} 启用请求</strong>
            <code class="key-code">{{ requestKeyFor(v) }}</code>
          </div>
          <div class="page-actions">
            <button class="btn primary" type="button" :disabled="busySwitch === v" :data-testid="`do-switch-${v}`" @click="doSwitch(v, false)">
              {{ busySwitch === v ? '提交中…' : `提交 ${v} 切换请求` }}
            </button>
            <button class="btn" type="button" :disabled="busySwitch === v" @click="doSwitch(v, true)">
              模拟丢响应后重提
            </button>
            <button class="btn ghost" type="button" @click="queryRequest(v)">查询该请求回执</button>
          </div>
          <div
            v-if="switchResults[v]"
            class="result-box"
            :class="switchResults[v]?.ok ? (switchResults[v]?.duplicate ? 'dup' : 'ok') : 'bad'"
            :data-testid="`switch-result-${v}`"
          >
            <div>{{ switchResults[v]?.message }}</div>
            <div v-if="switchResults[v]?.receipt_no" class="result-line">
              回执号：
              <button class="link" type="button" @click="openReceipt(switchResults[v]?.receipt_no ?? '')">
                {{ switchResults[v]?.receipt_no }}
              </button>
              <span v-if="switchResults[v]?.duplicate" class="badge dup-badge">重复命中 · 仅一笔生效</span>
            </div>
          </div>
        </div>
      </section>

      <!-- 回执核对 -->
      <section class="panel" data-testid="ss-verify-panel">
        <h3>回执核对：批准依据与本次采用附件</h3>
        <div class="receipt-search">
          <input v-model="receiptInput" placeholder="输入回执编号" data-testid="ss-receipt-input" />
          <button class="btn primary" type="button" data-testid="ss-verify-btn" @click="openReceipt(receiptInput)">核对</button>
        </div>
        <div class="quick-links">
          <button class="link" type="button" @click="openReceipt('QZ-P4-V2-20260901-001')">历史 V2 启用回执</button>
          <button class="link" type="button" @click="openReceipt('RCPT-DJ-P4-V2-001')">V2 完整登记回执</button>
          <button v-if="listing?.active_receipt_no" class="link" type="button" @click="openReceipt(listing.active_receipt_no ?? '')">
            当前有效回执
          </button>
        </div>

        <div v-if="verify" class="verify-box" data-testid="ss-verify-result">
          <div class="verify-title">
            <strong>{{ verify.receipt.receipt_no }}</strong>
            <span class="badge" :class="verify.verification.consistent ? 'ok-badge' : 'bad-badge'">
              {{ verify.verification.consistent ? '快照与获批版本一致' : '核对不一致' }}
            </span>
          </div>
          <dl class="kv">
            <dt>回执类型</dt>
            <dd>{{ verify.verification.receipt_type === 'enablement' ? '项目启用回执' : '登记办理回执' }}</dd>
            <dt>方案版本</dt>
            <dd>{{ verify.verification.version }}</dd>
            <dt>批准文号</dt>
            <dd class="mono">{{ verify.verification.approval_basis.approval_no ?? '—' }}</dd>
            <dt>批准日期 / 审批人</dt>
            <dd>{{ verify.verification.approval_basis.approval_date ?? '—' }} · {{ verify.verification.approval_basis.approver ?? '—' }}</dd>
            <dt>批准依据</dt>
            <dd class="basis-text">{{ verify.verification.approval_basis.approval_basis ?? '—' }}</dd>
            <dt>本次采用附件</dt>
            <dd>
              <span v-for="name in verify.verification.adopted_attachment_names" :key="name" class="tag">{{ name }}</span>
              <ul v-if="verify.verification.provided_attachments.length" class="file-list">
                <li v-for="(file, i) in verify.verification.provided_attachments" :key="i">
                  已收：{{ file.name }}<span v-if="file.file && file.file !== file.name">（{{ file.file }}）</span>
                </li>
              </ul>
            </dd>
            <dt>核对说明</dt>
            <dd class="sub">{{ verify.verification.note ?? '回执保存办理当时的快照，不随后续换版改写。' }}</dd>
          </dl>
        </div>
      </section>
    </div>

    <!-- 登记表办理 -->
    <section class="panel" data-testid="ss-reg-panel">
      <h3>登记表办理：继续填 V2 原表，或按有效版本新办</h3>
      <div class="form-mode">
        <label><input v-model="regMode" type="radio" value="claimed" /> 提交已领取的原表（按原版本判断受理资格与缺件）</label>
        <label><input v-model="regMode" type="radio" value="new" /> 新办一笔（自动采用项目当前有效版本）</label>
      </div>

      <div class="reg-controls">
        <template v-if="regMode === 'claimed'">
          <label class="select-field">
            <span>选择已领取表单</span>
            <select v-model="selectedFormNo" data-testid="ss-form-select" @change="onSelectForm">
              <option v-for="f in listing?.forms ?? []" :key="f.form_no" :value="f.form_no">
                {{ f.form_no }}（{{ f.form_version }} · {{ f.status }} · {{ f.claimed_by ?? '未登记领取人' }}）
              </option>
            </select>
          </label>
          <div class="claim-row">
            <span>领取新表：</span>
            <select v-model="claimVersion" data-testid="ss-claim-version">
              <option>V2</option>
              <option>V3</option>
              <option>V4</option>
            </select>
            <button class="btn" type="button" data-testid="ss-claim-btn" @click="claimNewForm">领取{{ claimVersion }}登记表</button>
          </div>
        </template>
        <p v-else class="hint">
          新表将绑定当前有效版本 <strong data-testid="ss-new-bound-version">{{ listing?.active_version ?? '—' }}</strong>
          （回执 {{ listing?.active_receipt_no ?? '—' }}），按该版本的附件清单核对。
        </p>
      </div>

      <div v-if="boundVersion" class="reg-grid">
        <div>
          <h4>登记内容（表式版本 {{ boundVersion }}）</h4>
          <label v-for="field in REG_FIELDS" :key="field" class="create-field">
            <span>
              {{ field }}
              <em v-if="missingFields.includes(field)" class="req-warn">（缺失）</em>
            </span>
            <input v-model="regValues[field]" :data-testid="`reg-field-${field}`" />
          </label>
        </div>
        <div>
          <h4>附件材料（{{ boundVersion }} 必备 {{ requiredAttachments.length }} 项，勾选表示已提交）</h4>
          <ul class="attach-checks">
            <li v-for="att in requiredAttachments" :key="att.code ?? att.name" class="attach-item">
              <label class="attach-check">
                <input v-model="checkedAttachments" type="checkbox" :value="att.code || att.name" :data-testid="`att-${att.code ?? att.name}`" />
                <span>{{ att.name }}<em v-if="att.added_in" class="new-mark">（{{ att.added_in }} 换版新增）</em></span>
              </label>
              <input
                v-model="attachmentFiles[att.code || att.name]"
                class="file-name-input"
                type="text"
                :placeholder="`${att.name}文件名（可选）`"
              />
            </li>
          </ul>
        </div>
      </div>

      <div class="page-actions">
        <button class="btn primary" type="button" data-testid="ss-submit-reg" :disabled="busyReg || !boundVersion" @click="submitRegistration">
          {{ busyReg ? '提交中…' : '提交登记表办理' }}
        </button>
      </div>

      <div
        v-if="regResult"
        class="result-box"
        :class="regResult.ok ? 'ok' : regResult.eligible ? 'warn' : 'bad'"
        data-testid="ss-reg-result"
      >
        <div class="result-title">
          <span v-if="regResult.ok">✅ 受理成功，已生成回执</span>
          <span v-else-if="regResult.eligible">⚠️ 原表具备受理资格，但材料不齐</span>
          <span v-else>⛔ 无受理资格</span>
        </div>
        <p>{{ regResult.message }}</p>
        <p v-if="regResult.notice" class="notice">{{ regResult.notice }}</p>
        <ul v-if="regResult.missing_fields?.length" class="missing-list">
          <li>缺少必填项：{{ regResult.missing_fields.join('、') }}</li>
        </ul>
        <ul v-if="regResult.missing_attachment_names?.length" class="missing-list" data-testid="ss-missing-attachments">
          <li>实际缺件：{{ regResult.missing_attachment_names.join('、') }}</li>
        </ul>
        <div v-if="regResult.ok && regResult.receipt_no" class="result-line">
          登记号 {{ regResult.registration_no }} ｜ 第 {{ regResult.handling_no }} 笔办理 ｜
          回执 <button class="link" type="button" @click="openReceipt(regResult.receipt_no ?? '')">{{ regResult.receipt_no }}</button>
        </div>
      </div>
    </section>

    <!-- 回执台账 -->
    <section class="panel" data-testid="ss-receipt-ledger">
      <h3>项目回执台账（历史 V2 与新办回执均可打开核对）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>回执编号</th><th>类型</th><th>版本</th><th>办理序号</th><th>状态</th><th>出具时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in [...(listing?.receipts ?? [])].reverse()" :key="r.receipt_no">
              <td class="mono">{{ r.receipt_no }}</td>
              <td>{{ r.receipt_type === 'enablement' ? '项目启用回执' : '登记办理回执' }}</td>
              <td>{{ r.version }}</td>
              <td>第 {{ r.handling_no ?? r.effective_from_handling ?? '—' }} 笔</td>
              <td>{{ r.status }}</td>
              <td>{{ r.issued_at ?? '—' }}</td>
              <td><button class="link" type="button" @click="openReceipt(r.receipt_no)">打开核对</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  schemeSwitchApi,
  type AttachmentRequirement,
  type FormDetail,
  type RegistrationResult,
  type SchemeInfo,
  type SchemeListing,
  type SwitchResult,
  type Verification,
} from '@/api/scheme-switch'

const REG_FIELDS = ['登记编号', '登记日期', '登记事项', '登记人'] as const

const listing = ref<SchemeListing | null>(null)
const loading = ref(false)
const error = ref('')

const busySwitch = ref<string | null>(null)
const switchResults = ref<Record<string, SwitchResult | null>>({ V3: null, V4: null })

const receiptInput = ref('QZ-P4-V2-20260901-001')
const verify = ref<Verification | null>(null)

const regMode = ref<'claimed' | 'new'>('claimed')
const selectedFormNo = ref('BD-P4-V2-CLAIM-01')
const claimVersion = ref('V3')
const selectedForm = ref<FormDetail | null>(null)
const regValues = ref<Record<string, string>>({
  登记编号: '',
  登记日期: '',
  登记事项: '',
  登记人: '',
})
const checkedAttachments = ref<string[]>([])
const attachmentFiles = ref<Record<string, string>>({})
const busyReg = ref(false)
const regResult = ref<RegistrationResult | null>(null)

const requestKeyFor = (version: string): string => `ui-p4-${version.toLowerCase()}-switch`

const boundVersion = computed<string | null>(() => {
  if (regMode.value === 'new') return listing.value?.active_version ?? null
  return selectedForm.value?.form_version ?? null
})

const requiredAttachments = computed<AttachmentRequirement[]>(
  () => listing.value?.schemes.find((item) => item.version === boundVersion.value)?.required_attachments ?? [],
)

const missingFields = computed<string[]>(() =>
  REG_FIELDS.filter((field) => !regValues.value[field]?.trim()),
)

function badgeClass(status: string): string {
  if (status === '当前有效') return 'badge-current'
  if (status.startsWith('历史')) return 'badge-history'
  return 'badge-pending'
}

async function loadForm(formNo: string): Promise<void> {
  const form = await schemeSwitchApi.getForm(formNo)
  selectedForm.value = form
  regValues.value = {
    登记编号: form.values?.['登记编号'] ?? '',
    登记日期: form.values?.['登记日期'] ?? '',
    登记事项: form.values?.['登记事项'] ?? '',
    登记人: form.values?.['登记人'] ?? '',
  }
  checkedAttachments.value = (form.attachments ?? []).map((a) => a.code || a.name)
  attachmentFiles.value = {}
  for (const att of form.attachments ?? []) {
    attachmentFiles.value[att.code || att.name] = att.file ?? ''
  }
}

async function reload(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    listing.value = await schemeSwitchApi.listing('P4')
    if (regMode.value === 'claimed' && selectedFormNo.value) {
      try {
        await loadForm(selectedFormNo.value)
      } catch {
        selectedForm.value = null
      }
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '方案清单读取失败'
  } finally {
    loading.value = false
  }
}

function onSelectForm(): void {
  regResult.value = null
  if (selectedFormNo.value) {
    loadForm(selectedFormNo.value).catch((err: unknown) => {
      error.value = err instanceof Error ? err.message : '登记表读取失败'
    })
  }
}

async function doSwitch(version: string, _retry: boolean): Promise<void> {
  busySwitch.value = version
  error.value = ''
  try {
    const result = await schemeSwitchApi.switchVersion({
      project_code: 'P4',
      version,
      request_key: requestKeyFor(version),
      operator: '项目负责人（工作台）',
    })
    switchResults.value[version] = result
    await reload()
    if (result.receipt_no) await openReceipt(result.receipt_no)
  } catch (err) {
    error.value = err instanceof Error ? err.message : '切换请求提交失败'
  } finally {
    busySwitch.value = null
  }
}

async function queryRequest(version: string): Promise<void> {
  try {
    const found = await schemeSwitchApi.getSwitchRequest(requestKeyFor(version))
    if (found.receipt?.receipt_no) await openReceipt(found.receipt.receipt_no)
    else error.value = `${version} 请求尚未生效，请先提交`
  } catch (err) {
    error.value = err instanceof Error ? err.message : '切换请求查询失败'
  }
}

async function openReceipt(receiptNo: string): Promise<void> {
  const no = receiptNo.trim()
  if (!no) return
  receiptInput.value = no
  try {
    verify.value = await schemeSwitchApi.verifyReceipt(no)
  } catch (err) {
    error.value = err instanceof Error ? err.message : '回执核对失败'
  }
}

function showBasis(scheme: SchemeInfo): void {
  verify.value = {
    receipt: {
      receipt_no: scheme.enablement_receipt_no ?? `${scheme.version}-APPROVAL`,
      receipt_type: 'enablement',
      project_code: 'P4',
      version: scheme.version,
      status: scheme.status,
      approval: {
        approval_no: scheme.approval_no,
        approval_date: scheme.approval_date,
        approver: scheme.approver,
        approval_basis: scheme.approval_basis,
      },
      required_attachments: scheme.required_attachments,
      provided_attachments: [],
    },
    verification: {
      receipt_no: scheme.enablement_receipt_no ?? `${scheme.version}-APPROVAL`,
      receipt_type: 'enablement',
      project_code: 'P4',
      version: scheme.version,
      consistent: true,
      approval_basis_match: true,
      attachment_snapshot_match: true,
      approval_basis: {
        approval_no: scheme.approval_no,
        approval_date: scheme.approval_date,
        approver: scheme.approver,
        approval_basis: scheme.approval_basis,
      },
      required_attachments_snapshot: scheme.required_attachments,
      provided_attachments: [],
      adopted_attachment_names: scheme.required_attachments.map((a) => a.name),
      note: scheme.enablement_receipt_no
        ? '该版本已启用，展示启用回执固化的批准依据。'
        : '该版本已获批但尚未提交启用请求，展示获批台账中的批准依据。',
    },
  }
}

async function claimNewForm(): Promise<void> {
  error.value = ''
  try {
    const result = await schemeSwitchApi.claimForm({
      project_code: 'P4',
      form_version: claimVersion.value,
      claimed_by: '项目登记员（工作台领取）',
    })
    if (!result.ok || !result.form_no) throw new Error(result.message || '领取失败')
    await reload()
    regMode.value = 'claimed'
    selectedFormNo.value = result.form_no
    await loadForm(result.form_no)
    regResult.value = null
  } catch (err) {
    error.value = err instanceof Error ? err.message : '登记表领取失败'
  }
}

async function submitRegistration(): Promise<void> {
  busyReg.value = true
  regResult.value = null
  error.value = ''
  try {
    const body: Record<string, unknown> = { project_code: 'P4' }
    if (regMode.value === 'claimed' && selectedFormNo.value) {
      body.form_no = selectedFormNo.value
    }
    body.values = { ...regValues.value }
    body.attachments = requiredAttachments.value
      .filter((att) => checkedAttachments.value.includes(att.code || att.name))
      .map((att) => ({
        code: att.code ?? null,
        name: att.name,
        file: attachmentFiles.value[att.code || att.name] || undefined,
      }))
    const result = await schemeSwitchApi.submitRegistration(body)
    regResult.value = result
    await reload()
    if (result.ok && result.receipt_no) {
      await openReceipt(result.receipt_no)
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '登记表提交失败'
  } finally {
    busyReg.value = false
  }
}

onMounted(() => {
  void reload()
})
</script>

<style scoped>
.ss-page .panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px 18px;
  margin: 16px 0;
}
.ss-page h3 {
  margin: 0 0 12px;
  font-size: 16px;
  color: #193e31;
}
.ss-page h4 {
  margin: 0 0 10px;
  font-size: 13px;
  color: #344e40;
}
.sub {
  color: var(--muted);
  font-size: 12px;
  margin-top: 2px;
}
.mono {
  font-family: 'IBM Plex Mono', ui-monospace, monospace;
  font-size: 12px;
}
.muted {
  color: var(--muted);
  font-size: 12px;
}
.error-banner {
  background: #fef3f2;
  border: 1px solid #fecdca;
  color: #b42318;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  margin: 12px 0;
}
.badge {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 12px;
  white-space: nowrap;
}
.badge-current {
  background: #dcfce7;
  color: #166534;
  border: 1px solid #86efac;
}
.badge-history {
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #cbd5e1;
}
.badge-pending {
  background: #fff7ed;
  color: #9a3412;
  border: 1px solid #fed7aa;
}
.ok-badge {
  background: #dcfce7;
  color: #166534;
}
.bad-badge {
  background: #fee2e2;
  color: #991b1b;
}
.dup-badge {
  margin-left: 8px;
  background: #e0e7ff;
  color: #3730a3;
  border: 1px solid #c7d2fe;
}
.tag {
  display: inline-block;
  background: #eef4f0;
  border: 1px solid #cfdbd5;
  color: #27483b;
  border-radius: 6px;
  padding: 1px 8px;
  font-size: 12px;
  margin: 1px 4px 1px 0;
}
.tag-new {
  background: #fff4e5;
  border-color: #f0c987;
  color: #8a5300;
}
.new-mark,
.req-warn {
  color: #b42318;
  font-style: normal;
  font-size: 11px;
}
.btn.small {
  min-height: 32px;
  padding: 4px 10px;
  font-size: 12px;
}
.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  align-items: start;
}
.hint {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.7;
  margin: 0 0 12px;
}
.switch-card {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px 14px;
  margin-bottom: 12px;
  background: #fbfdfc;
}
.switch-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}
.key-code {
  font-size: 11px;
  background: #eef2f0;
  border-radius: 4px;
  padding: 2px 6px;
  color: #50665e;
}
.result-box {
  margin-top: 10px;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.7;
  border: 1px solid;
}
.result-box.ok {
  background: #f0fdf4;
  border-color: #bbf7d0;
  color: #14532d;
}
.result-box.dup {
  background: #eef2ff;
  border-color: #c7d2fe;
  color: #312e81;
}
.result-box.warn {
  background: #fffbeb;
  border-color: #fde68a;
  color: #78350f;
}
.result-box.bad {
  background: #fef2f2;
  border-color: #fecaca;
  color: #7f1d1d;
}
.result-title {
  font-weight: 700;
  margin-bottom: 4px;
}
.result-line {
  margin-top: 6px;
}
.notice {
  background: rgba(255, 255, 255, 0.6);
  border-left: 3px solid #ab6e29;
  padding: 6px 10px;
  margin: 6px 0 0;
}
.missing-list {
  margin: 6px 0 0;
  padding-left: 18px;
}
.receipt-search {
  display: flex;
  gap: 8px;
  margin-bottom: 8px;
}
.receipt-search input {
  flex: 1;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px 10px;
  font: inherit;
  font-size: 13px;
  min-width: 0;
}
.quick-links {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 10px;
}
.verify-box {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px 14px;
  background: #fbfdfc;
}
.verify-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}
.kv {
  display: grid;
  grid-template-columns: 96px 1fr;
  gap: 6px 12px;
  margin: 0;
  font-size: 13px;
}
.kv dt {
  color: var(--muted);
  font-size: 12px;
  padding-top: 2px;
}
.kv dd {
  margin: 0;
  min-width: 0;
}
.basis-text {
  line-height: 1.7;
  white-space: normal;
}
.file-list {
  margin: 6px 0 0;
  padding-left: 18px;
  font-size: 12px;
  color: #344e40;
}
.form-mode {
  display: flex;
  gap: 20px;
  flex-wrap: wrap;
  background: #f4f7f5;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 14px;
  font-size: 13px;
}
.form-mode label {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.reg-controls {
  display: flex;
  gap: 18px;
  align-items: flex-end;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.select-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
.select-field select,
.claim-row select {
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px 10px;
  font: inherit;
  font-size: 13px;
  background: #fff;
}
.claim-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.reg-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  margin-bottom: 14px;
}
.attach-checks {
  list-style: none;
  margin: 0;
  padding: 0;
}
.attach-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
  border-bottom: 1px dashed #e3eae6;
  flex-wrap: wrap;
}
.attach-check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  min-width: 220px;
  flex: 1;
}
.file-name-input {
  flex: 1;
  min-width: 160px;
  border: 1px solid #cfdbd5;
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 12px;
}
@media (max-width: 980px) {
  .two-col,
  .reg-grid {
    grid-template-columns: 1fr;
  }
}
</style>
