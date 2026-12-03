/** 方案换版切换接口封装：换版启用请求、项目方案清单、登记表提交与回执核对。 */
import { request } from './client'

export interface AttachmentRequirement {
  code?: string | null
  name: string
  required?: boolean
  added_in?: string
}

export interface ApprovalSnapshot {
  protocol_code?: string
  title?: string
  approval_no?: string
  approval_date?: string
  approver?: string
  approval_basis?: string
}

export interface SchemeInfo {
  version: string
  protocol_code?: string
  title?: string
  status: string
  approved: boolean
  approval_no?: string
  approval_date?: string
  approver?: string
  approval_basis?: string
  required_attachments: AttachmentRequirement[]
  new_attachment?: { code: string; name: string; since: string; note?: string } | null
  enablement_receipt_no?: string | null
  enabled_at?: string | null
  effective_from_handling?: number | null
  registration_nos: string[]
  claimed_form_nos: string[]
}

export interface ReceiptSummary {
  receipt_no: string
  receipt_type: string
  version: string
  handling_no?: number
  effective_from_handling?: number
  status: string
  issued_at?: string
  operator?: string
}

export interface FormSummary {
  form_no: string
  form_version: string
  status: string
  claimed_by?: string
  claimed_at?: string
  last_check?: {
    eligible?: boolean
    missing_fields?: string[]
    missing_attachment_names?: string[]
  } | null
}

export interface RegistrationSummary {
  registration_no: string
  receipt_no: string
  version: string
  handling_no?: number
  registrar?: string
  status: string
  accepted_at?: string
}

export interface SwitchRequestSummary {
  request_key: string
  request_no?: string
  from_version?: string | null
  to_version?: string
  status: string
  receipt_no?: string
  created_at?: string
  operator?: string
}

export interface SchemeListing {
  project: {
    project_code: string
    project_name: string
    leader?: string
    department?: string
    start_date?: string
    objective?: string
    registrar?: string
  }
  active_version: string | null
  active_receipt_no: string | null
  next_handling_no: number
  schemes: SchemeInfo[]
  receipts: ReceiptSummary[]
  switch_requests: SwitchRequestSummary[]
  forms: FormSummary[]
  registrations: RegistrationSummary[]
}

export interface Receipt {
  receipt_no: string
  receipt_type: string
  project_code: string
  version: string
  status: string
  issued_at?: string
  operator?: string
  handling_no?: number
  effective_from_handling?: number
  approval?: ApprovalSnapshot
  required_attachments?: AttachmentRequirement[]
  provided_attachments?: Array<{ code?: string | null; name: string; file?: string }>
  message?: string
  [key: string]: unknown
}

export interface Verification {
  receipt: Receipt
  verification: {
    receipt_no: string
    receipt_type: string
    project_code: string
    version: string
    consistent: boolean
    approval_basis_match: boolean
    attachment_snapshot_match: boolean
    approval_basis: ApprovalSnapshot
    required_attachments_snapshot: AttachmentRequirement[]
    provided_attachments: Array<{ code?: string | null; name: string; file?: string }>
    adopted_attachment_names: string[]
    missing_attachments_in_receipt?: string[]
    note?: string
  }
}

export interface SwitchResult {
  ok: boolean
  duplicate?: boolean
  message: string
  request_key?: string
  receipt_no?: string
  version?: string
  from_version?: string | null
  effective_from_handling?: number
  receipt?: Receipt
  switch?: Record<string, unknown>
}

export interface RegistrationResult {
  ok: boolean
  accepted?: boolean
  eligible?: boolean
  legacy_claim?: boolean
  rebind_blocked?: boolean
  duplicate?: boolean
  message: string
  project_code?: string
  form_no?: string | null
  version?: string
  active_version?: string | null
  handling_no?: number
  registration_no?: string
  receipt_no?: string
  notice?: string | null
  missing_fields?: string[]
  missing_attachment_names?: string[]
  missing_attachments?: AttachmentRequirement[]
  required_attachments?: AttachmentRequirement[]
  values?: Record<string, string>
  receipt?: Receipt
}

export interface FormDetail {
  form_no: string
  form_version: string
  status: string
  claimed_by?: string
  claimed_at?: string
  values: Record<string, string>
  attachments: Array<{ code?: string | null; name: string; file?: string }>
  last_check?: unknown
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    let detail = `接口返回 ${response.status}`
    try {
      const body = await response.json() as { detail?: string }
      if (body.detail) detail = body.detail
    } catch {
      // 忽略非 JSON 错误体
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  const data = (await response.json()) as T & { detail?: string }
  if (!response.ok) {
    throw new Error(data.detail ?? `接口返回 ${response.status}`)
  }
  return data
}

export const schemeSwitchApi = {
  listing(projectCode = 'P4'): Promise<SchemeListing> {
    return getJson<SchemeListing>(`/api/scheme-switch/projects/${encodeURIComponent(projectCode)}/schemes`)
  },
  switchVersion(body: {
    project_code?: string
    version: string
    request_key?: string
    operator?: string
    remark?: string
  }): Promise<SwitchResult> {
    return postJson<SwitchResult>('/api/scheme-switch/switch', body as Record<string, unknown>)
  },
  claimForm(body: { project_code?: string; form_version: string; claimed_by?: string; form_no?: string }):
    Promise<{ ok: boolean; message: string; form_no?: string; data?: { form: FormDetail; required_attachments: AttachmentRequirement[] } }> {
    return postJson('/api/scheme-switch/forms/claim', body as Record<string, unknown>)
  },
  submitRegistration(body: Record<string, unknown>): Promise<RegistrationResult> {
    return postJson<RegistrationResult>('/api/scheme-switch/registrations', body)
  },
  getForm(formRef: string): Promise<FormDetail> {
    return getJson<FormDetail>(`/api/scheme-switch/forms/${encodeURIComponent(formRef)}`)
  },
  verifyReceipt(receiptNo: string): Promise<Verification> {
    return getJson<Verification>(`/api/scheme-switch/receipts/${encodeURIComponent(receiptNo)}/verify`)
  },
  getSwitchRequest(requestKey: string): Promise<{ switch: Record<string, unknown>; receipt: Receipt | null }> {
    return getJson(`/api/scheme-switch/switch-requests/${encodeURIComponent(requestKey)}`)
  },
}
