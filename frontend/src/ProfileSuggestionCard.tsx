import { useState } from 'react'
import { Button, Checkbox, Input, message } from 'antd'
import { UserRoundCheck } from 'lucide-react'

export type ProfileSuggestion = { message_id: number; status: 'pending' | 'confirmed' | 'dismissed'; changes: Record<string, string> }

const labels: Record<string, string> = { target_role: '目标岗位', industry: '目标行业', experience: '工作与项目经验', skills: '技术栈与核心技能', preferences: '求职偏好' }

export default function ProfileSuggestionCard({ suggestion, api, token, onResolved }: {
  suggestion: ProfileSuggestion
  api: string
  token: string
  onResolved: (suggestion: ProfileSuggestion, profile: Record<string, string>) => void
}) {
  const [values, setValues] = useState(suggestion.changes)
  const [selected, setSelected] = useState(Object.keys(suggestion.changes))
  const [busy, setBusy] = useState(false)

  async function decide(action: 'confirm' | 'dismiss') {
    const data = Object.fromEntries(selected.map(key => [key, values[key]]))
    if (action === 'confirm' && !Object.values(data).some(value => value.trim())) { message.warning('请选择要保存的信息'); return }
    setBusy(true)
    try {
      const res = await fetch(`${api}/api/messages/${suggestion.message_id}/profile-suggestion`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ action, data }),
      })
      const result = await res.json()
      if (!res.ok) throw new Error(result.detail || '处理失败')
      onResolved(result.profile_suggestion, result.profile)
      if (action === 'confirm') message.success('求职画像已更新')
    } catch (err) { message.error(err instanceof Error ? err.message : '处理失败') }
    finally { setBusy(false) }
  }

  if (suggestion.status !== 'pending') return <div className="suggestion-status">{suggestion.status === 'confirmed' ? '画像已更新' : '已忽略画像建议'}</div>
  return <div className="profile-suggestion-card">
    <div className="suggestion-card-title"><UserRoundCheck size={16}/><strong>更新求职画像</strong></div>
    <p>从你的消息中整理出以下信息，请确认或修改后保存。</p>
    {Object.keys(suggestion.changes).map(key => <div className="suggestion-field" key={key}>
      <Checkbox checked={selected.includes(key)} onChange={e => setSelected(prev => e.target.checked ? [...prev, key] : prev.filter(item => item !== key))}>{labels[key] || key}</Checkbox>
      <Input.TextArea value={values[key]} disabled={!selected.includes(key)} autoSize={{ minRows: 1, maxRows: 4 }} onChange={e => setValues(prev => ({ ...prev, [key]: e.target.value }))}/>
    </div>)}
    <div className="suggestion-actions"><Button size="small" onClick={() => decide('dismiss')} disabled={busy}>忽略</Button><Button size="small" type="primary" onClick={() => decide('confirm')} loading={busy}>确认保存</Button></div>
  </div>
}
